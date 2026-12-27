package com.fleur41.doit.data

import com.fleur41.doit.work.SAVED_NEXT
import com.fleur41.doit.work.SAVED_TODAY
import com.fleur41.doit.work.SAVED_USER
import com.squareup.moshi.JsonClass
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.ZoneId
import java.util.UUID

/** Something the user did to a task: added, edited or deleted it, finished or reopened it, or ticked one of its `step`s. */
@JsonClass(generateAdapter = true)
data class Change(val kind: String, val task: String, val fields: Fields, val step: String? = null, val user: String = "") {
    companion object {
        /** The phone chooses the id, so that the server recognises a task that is sent twice. */
        fun add(fields: Fields) = UUID.randomUUID().toString().let { Change(ADD, it, fields + ("id" to it)) }
        /** Only the fields that are different now, so that it leaves alone what changed elsewhere in the meantime. */
        fun edit(task: String, fields: Fields) = Change(EDIT, task, fields)
        fun delete(task: String) = Change(DELETE, task, body())
        fun finish(task: String, done: Boolean = true) = Change(STATUS, task, body("status" to if (done) "completed" else "pending"))
        fun tick(task: String, step: String, done: Boolean) = Change(STEP, task, body("is_done" to done), step)
    }
}

private const val ADD = "add"
private const val EDIT = "edit"
private const val DELETE = "delete"
private const val STATUS = "status"
private const val STEP = "step"

/**
 * Changes on their way to the server. Each one is written down before it is sent, and only crossed out once the server has
 * answered. They go in order, because someone may finish a task that they added a moment ago.
 */
class Outbox(private val api: Api, private val settings: LocalSettings, private val tasks: TaskDao, private val saved: SnapshotDao, private val refused: (String) -> Unit) {
    private val lock = Mutex()
    val waiting: Flow<List<Change>> = settings.unsent

    /** False when there is no connection. It then shows on this phone, and goes to the server later. */
    suspend fun send(change: Change): Boolean = lock.withLock {
        val own = change.copy(user = saved.load<User>(SAVED_USER)?.id.orEmpty())
        settings.changeUnsent { it + own }
        try {
            deliver(own)
            true
        } catch (e: ApiException) {
            if (!e.mayWork) throw e
            show(own)
            false
        } catch (e: CancellationException) { // a notification button has only a few seconds
            withContext(NonCancellable) { show(own) }
            throw e
        }
    }

    /** Sends what is waiting. True when there was something. Throws when the server still cannot be reached. */
    suspend fun flush(): Boolean = lock.withLock { deliver(null) }

    /** Somebody else's changes never reach this account. The same person's wait until they sign in again. */
    suspend fun keepOnly(user: String) = lock.withLock { settings.changeUnsent { all -> all.filter { it.user == user } } }

    private suspend fun deliver(own: Change?): Boolean {
        val all = settings.unsentNow()
        for ((i, change) in all.withIndex()) {
            try {
                api.call {
                    when (change.kind) {
                        ADD -> addTask(change.fields.wholeNumbers())
                        STEP -> changeStep(change.task, change.step.orEmpty(), change.fields)
                        DELETE -> deleteTask(change.task)
                        else -> changeTask(change.task, change.fields.wholeNumbers())
                    }
                }
            } catch (e: ApiException) {
                if (e.mayWork) throw e
                settings.changeUnsent { it - change } // trying again would not help
                if (change.kind == DELETE && e.status == 404) continue // it is gone already
                if (own != null && i == all.lastIndex) throw e // the user is looking at this one
                val title = change.fields["title"] as? String ?: tasks.find(change.task)?.task?.title
                refused(if (title != null) "“$title” could not be saved: ${e.message}" else e.message.orEmpty())
                continue
            }
            settings.changeUnsent { it - change }
        }
        return all.isNotEmpty()
    }

    /** Shows a change that the server does not know yet, in the lists, in today's plan and on the widget. */
    private suspend fun show(change: Change) {
        val (open, done) = apply(change, tasks.all(done = false).map { it.toTask() }, tasks.all(done = true).map { it.toTask() })
        tasks.replaceAll(open, done)
        if (change.kind == STEP) return
        val now = Instant.now()
        saved.load<PlanDay>(SAVED_TODAY)?.let { day ->
            when (change.kind) {
                STATUS -> day.with(change.task, change.isDone, now)
                DELETE -> day.without(change.task)
                EDIT -> (change.fields["title"] as? String)?.let { day.renamed(change.task, it) }
                else -> null
            }
        }?.let { saved.save(SAVED_TODAY, it) }
        val zone = ZoneId.of(saved.load<User>(SAVED_USER)?.preferences?.timezone ?: return)
        saved.save(SAVED_NEXT, open.firstOrNull { it.repeat == null || dueGroup(it.deadline, now, zone) in setOf("Overdue", "Today") })
    }
}

/** A sign-in that ran out is not the change's fault either. */
private val ApiException.mayWork get() = status in setOf(0, 401, 429, 502, 503, 504)

private val Change.isDone get() = fields["status"] == "completed"

/** Saved as JSON, 30 comes back as 30.0. */
internal fun Fields.wholeNumbers(): Fields = mapValues { (_, value) -> if (value is Double && value % 1.0 == 0.0) value.toLong() else value }

/** The open and the finished tasks after a change, in the server's order: by deadline, and those without one last. */
internal fun apply(change: Change, open: List<Task>, done: List<Task>): Pair<List<Task>, List<Task>> {
    fun List<Task>.placed(task: Task): List<Task> {
        val at = indexOfFirst { it.deadline == null || (task.deadline != null && it.deadline > task.deadline) }.takeIf { it >= 0 } ?: size
        return if (task.deadline == null) this + task else take(at) + task + drop(at)
    }
    val known = (open + done).find { it.id == change.task }
    return when {
        change.kind == ADD -> {
            val task = changed(mapOf("status" to "pending", "output" to "", "steps" to emptyList<Any>()), change.fields, emptyList())
            (if (task == null || known != null) open else open.placed(task)) to done
        }
        known == null -> open to done
        change.kind == DELETE -> open.filter { it.id != known.id } to done.filter { it.id != known.id }
        change.kind == EDIT -> {
            val task = fromJson<Fields>(known.toJson())?.let { changed(it, change.fields, known.steps) } ?: known
            if (known.done) open to done.map { if (it.id == known.id) task else it } else open.filter { it.id != known.id }.placed(task) to done
        }
        change.kind == STEP -> {
            fun List<Task>.ticked() = map { t -> if (t.id != known.id) t else t.copy(steps = t.steps.map { if (it.id == change.step) it.copy(isDone = change.fields["is_done"] == true) else it }) }
            open.ticked() to done.ticked()
        }
        else -> {
            val task = known.copy(status = change.fields["status"] as String)
            val others = open.filter { it.id != known.id } to done.filter { it.id != known.id }
            if (change.isDone) others.first to listOf(task) + others.second else others.first.placed(task) to others.second
        }
    }
}

private const val NEW = "new:"

/** The server has not seen this step yet, so it cannot be ticked. */
val Step.isNew get() = id.startsWith(NEW)

/** A task with some fields changed. Steps arrive as titles: one that was there stays as it is, a new one gets an id of its own for now. */
private fun changed(task: Fields, fields: Fields, steps: List<Step>): Task? {
    val known = steps.toMutableList()
    val titles = (fields["steps"] as? List<*>)?.filterIsInstance<String>()
    val after = titles?.map { title -> known.find { it.title == title }?.also(known::remove) ?: Step(NEW + UUID.randomUUID(), title, false) }
    val all = (task + fields).wholeNumbers()
    return fromJson((if (after == null) all else all + ("steps" to after)).toJson())
}

/** A task as it is after the changes that still wait for a connection. Null when one of them deletes it. */
fun Task.after(changes: List<Change>): Task? = changes.filter { it.task == id }.fold(this as Task?) { task, change ->
    val (open, done) = apply(change, listOfNotNull(task?.takeIf { !it.done }), listOfNotNull(task?.takeIf { it.done }))
    if (task == null) null else (open + done).singleOrNull()
}

/** The plan without a task that was deleted. */
internal fun PlanDay.without(task: String): PlanDay {
    fun Plan.less() = copy(blocks = blocks.filter { it.taskId != task })
    return copy(active = active?.less(), proposal = proposal?.less(), missed = missed.filter { it.taskId != task })
}

internal fun PlanDay.renamed(task: String, title: String): PlanDay {
    fun List<Block>.named() = map { if (it.taskId == task) it.copy(title = title) else it }
    return copy(active = active?.let { it.copy(blocks = it.blocks.named()) }, proposal = proposal?.let { it.copy(blocks = it.blocks.named()) }, missed = missed.named())
}

/** Today's plan with every part of one task finished, or to do again. */
internal fun PlanDay.with(task: String, done: Boolean, now: Instant): PlanDay {
    fun Block.changed() = if (taskId != task) this else copy(status = if (done) BlockStatus.Completed else if (endsAt > now) BlockStatus.Scheduled else BlockStatus.Missed)
    return copy(active = active?.copy(blocks = active.blocks.map(Block::changed)), missed = if (done) missed.filter { it.taskId != task } else missed)
}
