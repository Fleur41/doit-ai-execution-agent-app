package com.fleur41.doit.alerts

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.fleur41.doit.DoitApp
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.load
import com.fleur41.doit.doit
import com.fleur41.doit.widget.Glance
import com.fleur41.doit.widget.NextWidget
import com.fleur41.doit.work.Jobs
import com.fleur41.doit.work.SAVED_USER
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant

internal const val PAUSE = "pause"
internal const val RESUME = "resume"
internal const val FINISH = "finish"
internal const val FINISH_TASK = "finish-task"
internal const val START_TASK = "start-task"
internal const val COMPLETE_TASK = "complete-task"
internal const val FOCUS_ENDED = "focus-ended"
internal const val REMIND = "remind"
internal const val REMIND_AGAIN = "remind-again"
internal const val SNOOZE_SHORT = "snooze-short"
internal const val SNOOZE_LONG = "snooze-long"
internal const val AT = "at"
internal const val TAG = "tag"
internal const val SESSION = "session"
internal const val TITLE = "title"

private const val LIMIT_MS = 9_000L // Android gives a receiver ten seconds

/** Carries out the notification buttons without opening the app. */
class AlertReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.doit
        val pending = goAsync()
        CoroutineScope(Dispatchers.Default).launch {
            try {
                val finished = withTimeoutOrNull(LIMIT_MS) { if (intent.action == FOCUS_ENDED) focusEnded(app, intent) else press(app, intent) }
                if (finished == null) if (intent.action == FOCUS_ENDED) app.timeUp(intent.getStringExtra(SESSION).orEmpty(), intent.getStringExtra(TITLE))
                else if (intent.action == COMPLETE_TASK) later(app, intent) // written down before it was sent
                else app.alerts.failed("DOIT took too long to answer. Open it to try again.")
            } catch (e: ApiException) {
                app.alerts.failed(e.message.orEmpty())
                NextWidget.draw(app) // the task is still there
            } finally {
                app.changed.tryEmit(Unit)
                pending.finish()
            }
        }
    }

    private suspend fun press(app: DoitApp, intent: Intent) {
        val id = intent.data?.schemeSpecificPart ?: return
        when (intent.action) {
            REMIND, REMIND_AGAIN -> remind(app, id, intent)
            SNOOZE_SHORT, SNOOZE_LONG -> {
                val minutes = if (intent.action == SNOOZE_SHORT) 10L else 60L
                app.alerts.snooze(id, intent.getStringExtra(TITLE).orEmpty(), Instant.now().plusSeconds(minutes * 60))
            }
            PAUSE, RESUME -> app.focusChanged(app.api.call { changeFocus(id, intent.action!!) })
            FINISH, FINISH_TASK -> {
                app.api.call { changeFocus(id, "finish", body("complete_task" to (intent.action == FINISH_TASK))) }
                app.focusChanged(null)
            }
            START_TASK -> app.focusChanged(app.api.call { startFocus(body("task_id" to id)) })
            COMPLETE_TASK -> {
                NextWidget.show(app, Glance("Saving…", "One moment."))
                if (!app.outbox.send(Change.finish(id))) return later(app, intent)
                NextWidget.show(app, Glance("Done", "Looking for what comes next…"))
                Jobs.checkNow(app)
            }
        }
        intent.getStringExtra(TAG)?.let(app.alerts::dismiss)
    }

    /** Only if the task is still open and its reminder was not moved. Works without a connection. */
    private suspend fun remind(app: DoitApp, id: String, intent: Intent) {
        if (app.database.snapshots().load<User>(SAVED_USER) == null) return // signed out
        val again = intent.action == REMIND_AGAIN
        val task = app.database.tasks().find(id)?.toTask()
        if (task == null && !again || task?.done == true) return
        if (!again && task?.remindAt?.toEpochMilli() != intent.getLongExtra(AT, 0)) return
        app.alerts.asked(id, task?.title ?: intent.getStringExtra(TITLE).orEmpty())
        app.settings.setReminded(id, Instant.now())
    }

    /** Without a connection, the task is finished on this phone first. */
    private suspend fun later(app: DoitApp, intent: Intent) {
        Jobs.checkNow(app)
        NextWidget.draw(app)
        intent.getStringExtra(TAG)?.let(app.alerts::dismiss)
    }

    /** The session may have been paused or finished on the web meanwhile. Without a connection, the alarm rings anyway. */
    private suspend fun focusEnded(app: DoitApp, intent: Intent) {
        val session = intent.getStringExtra(SESSION) ?: return
        try {
            val current = app.api.call { activeFocus() }.body()
            if (current?.id != session || current.pausedAt != null) return app.focusChanged(current)
        } catch (_: ApiException) {
            // rings anyway
        }
        app.timeUp(session, intent.getStringExtra(TITLE))
    }
}
