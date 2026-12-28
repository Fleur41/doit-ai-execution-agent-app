package com.fleur41.doit.work

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import androidx.work.workDataOf
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Reminder
import com.fleur41.doit.data.User
import com.fleur41.doit.data.load
import com.fleur41.doit.data.save
import com.fleur41.doit.doit
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.widget.NextWidget
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.util.concurrent.TimeUnit

private const val CHECK = "check"
private const val CHECK_NOW = "check-now"
private const val SEND = "send-recordings"
private const val UP_NEXT = "up-next"
private const val ERROR = "error"
private const val BLOCK = "block"
private const val STARTS = "starts"
private val AHEAD = Duration.ofMinutes(5)

/** Names of the saved answers that the screens and the jobs both use. */
const val SAVED_USER = "user"
const val SAVED_TODAY = "today"
const val SAVED_NEXT = "next"

/** What DOIT does while it is closed. Android runs these when it suits the battery, also after a restart. */
object Jobs {
    private val online = Constraints(NetworkType.CONNECTED)

    /** Looks for reminders every quarter of an hour, which is as often as Android allows. */
    fun start(context: Context) {
        val check = PeriodicWorkRequestBuilder<CheckWorker>(15, TimeUnit.MINUTES).setConstraints(online).build()
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(CHECK, ExistingPeriodicWorkPolicy.KEEP, check)
    }

    /** After a change from outside the screens, so that the widget and the notices follow it. */
    fun checkNow(context: Context) {
        val check = OneTimeWorkRequestBuilder<CheckWorker>().setConstraints(online).build()
        WorkManager.getInstance(context).enqueueUniqueWork(CHECK_NOW, ExistingWorkPolicy.REPLACE, check)
    }

    fun stop(context: Context) {
        val manager = WorkManager.getInstance(context)
        manager.cancelUniqueWork(CHECK_NOW)
        manager.cancelUniqueWork(CHECK)
        manager.cancelUniqueWork(SEND)
        manager.cancelAllWorkByTag(UP_NEXT)
    }

    /** `now` is for a person who is waiting. Otherwise it joins what is already running or waiting for a connection. */
    fun sendRecordings(context: Context, now: Boolean = false) {
        val send = OneTimeWorkRequestBuilder<SendRecordingsWorker>().setConstraints(online).setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).build()
        WorkManager.getInstance(context).enqueueUniqueWork(SEND, if (now) ExistingWorkPolicy.REPLACE else ExistingWorkPolicy.APPEND_OR_REPLACE, send)
    }

    fun sending(context: Context): Flow<Sending> = WorkManager.getInstance(context).getWorkInfosForUniqueWorkFlow(SEND).map { jobs ->
        Sending(
            running = jobs.any { it.state == WorkInfo.State.RUNNING },
            waiting = jobs.any { it.state == WorkInfo.State.ENQUEUED },
            error = jobs.firstNotNullOfOrNull { job -> job.outputData.getString(ERROR)?.takeIf { job.state == WorkInfo.State.FAILED } },
        )
    }

    /** One notice per task of today's plan, five minutes ahead. The worker checks that the plan still says so. */
    fun remindOf(context: Context, plan: PlanDay?, now: Instant = Instant.now()) {
        for (block in upcoming(plan, now)) {
            val notice = OneTimeWorkRequestBuilder<UpNextWorker>().addTag(UP_NEXT)
                .setInputData(workDataOf(BLOCK to block.id, STARTS to block.startsAt.toEpochMilli()))
                .setInitialDelay(Duration.between(now, block.startsAt.minus(AHEAD)).toMillis(), TimeUnit.MILLISECONDS).build()
            WorkManager.getInstance(context).enqueueUniqueWork("$UP_NEXT:${block.id}:${block.startsAt.toEpochMilli()}", ExistingWorkPolicy.KEEP, notice)
        }
    }
}

data class Sending(val running: Boolean = false, val waiting: Boolean = false, val error: String? = null)

/** Tasks that are still to come and whose notice is still ahead. */
internal fun upcoming(plan: PlanDay?, now: Instant): List<Block> = plan?.active?.blocks.orEmpty()
    .filter { !it.isBreak && it.id != null && it.status == BlockStatus.Scheduled && it.startsAt.minus(AHEAD) > now }

private val NEAR: Duration = Duration.ofMinutes(5)

/**
 * Reminders to show as notifications: unread, not shown before, and still of use. The phone announces tasks from the plan it
 * knows by itself and on time, so the server's version of those is left out. The same goes for what was `reminded` of here.
 */
internal fun toAnnounce(all: List<Reminder>, since: Instant, now: Instant, known: PlanDay?, reminded: Map<String, Instant> = emptyMap()): List<Reminder> {
    val planned = known?.active?.blocks.orEmpty().mapNotNull { it.taskId }.toSet()
    return all.filter { r ->
        val stale = r.kind == "upcoming" && (r.taskId in planned || r.createdAt < now.minus(Duration.ofMinutes(10)))
        // One that was snoozed keeps its kind, but comes back at about the moment when this phone rang.
        val rang = reminded[r.taskId]?.let { it > r.createdAt.minus(NEAR) && (r.kind == "asked" || it < r.createdAt.plus(NEAR)) } == true
        r.readAt == null && r.createdAt > since && !stale && !rang
    }.sortedBy { it.createdAt }
}

class CheckWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val app = applicationContext.doit
        val saved = app.database.snapshots()
        if (saved.load<User>(SAVED_USER) == null) return Result.success() // signed out
        return try {
            if (app.outbox.flush()) app.changed.tryEmit(Unit)
            val known = saved.load<PlanDay>(SAVED_TODAY)
            val reminders = app.api.call { reminders() }.items
            val now = Instant.now()
            app.alerts.reminders(toAnnounce(reminders, app.settings.announcedUntil() ?: now, now, known, app.settings.reminded()))
            app.settings.setAnnouncedUntil(reminders.maxOfOrNull { it.createdAt } ?: now)
            val today = app.api.call { planDay() }
            saved.save(SAVED_TODAY, today)
            saved.save(SAVED_NEXT, app.api.call { prioritized() }.firstOrNull())
            NextWidget.draw(app)
            app.alerts.remindOf(app.tasks.refresh()) // Android forgets alarms when the phone restarts
            Jobs.remindOf(applicationContext, today)
            Result.success()
        } catch (e: ApiException) {
            if (e.temporary) Result.retry() else Result.success()
        }
    }
}

class UpNextWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val app = applicationContext.doit
        val saved = app.database.snapshots()
        val user = saved.load<User>(SAVED_USER) ?: return Result.success()
        val block = saved.load<PlanDay>(SAVED_TODAY)?.active?.blocks?.find { it.id == inputData.getString(BLOCK) }
        val current = block != null && block.status == BlockStatus.Scheduled && block.startsAt.toEpochMilli() == inputData.getLong(STARTS, 0) && block.endsAt > Instant.now()
        NextWidget.draw(app)
        if (current && user.preferences.remindersEnabled) app.alerts.upNext(block, ZoneId.of(user.preferences.timezone))
        return Result.success()
    }
}

/** Hands finished recordings to the server. Each one stays on the phone until that has worked. */
class SendRecordingsWorker(context: Context, parameters: WorkerParameters) : CoroutineWorker(context, parameters) {
    override suspend fun doWork(): Result {
        val app = applicationContext.doit
        if (app.database.snapshots().load<User>(SAVED_USER) == null) return Result.success() // sent after the next sign-in
        var problem: ApiException? = null
        for (meeting in MeetingService.waiting(applicationContext)) {
            try {
                app.api.sendMeeting(meeting, MeetingService.audio(applicationContext, meeting.id))
                MeetingService.forget(applicationContext, meeting.id)
                app.changed.tryEmit(Unit)
            } catch (e: ApiException) {
                problem = e
                if (e.temporary) return Result.retry()
            }
        }
        return if (problem == null) Result.success() else Result.failure(workDataOf(ERROR to problem.message))
    }
}
