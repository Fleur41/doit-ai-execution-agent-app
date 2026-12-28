package com.fleur41.doit.alerts

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.net.toUri
import com.fleur41.doit.MainActivity
import com.fleur41.doit.R
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.Reminder
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.minutes
import com.fleur41.doit.data.remaining
import com.fleur41.doit.data.timer
import java.time.Duration
import java.time.Instant
import java.time.ZoneId

private const val FOCUS = "focus"
private const val TIME_UP = "time-up"
private const val REMINDERS = "reminders"
private const val ASKED = "asked"
private const val FOCUS_ID = 2
private const val TIME_UP_ID = 3
private const val REMINDER_ID = 4 // reminders differ by their tag
private const val SUMMARY_ID = 5
private const val VIOLET = 0xFF8436F5.toInt()

/** The screen a notification opens. MainActivity ignores any other name, because other apps can start it too. */
const val SCREEN = "screen"
val SCREENS = setOf("home", "tasks", "planner", "progress", "focus", "meetings", "review")

/** The running focus timer, its end, and reminders. Does nothing without the notification permission. */
class Alerts(private val context: Context) {
    private val manager = NotificationManagerCompat.from(context)

    init {
        fun channel(id: String, name: String, importance: Int) = NotificationChannelCompat.Builder(id, importance).setName(name).build()
        manager.createNotificationChannelsCompat(
            listOf(
                channel(FOCUS, "Running focus timer", NotificationManagerCompat.IMPORTANCE_LOW),
                channel(TIME_UP, "Focus session over", NotificationManagerCompat.IMPORTANCE_HIGH),
                channel(ASKED, "Reminders you asked for", NotificationManagerCompat.IMPORTANCE_HIGH),
                channel(REMINDERS, "Reminders", NotificationManagerCompat.IMPORTANCE_DEFAULT),
            ),
        )
    }

    private fun builder(channel: String, title: String, text: String, screen: String) = NotificationCompat.Builder(context, channel)
        .setSmallIcon(R.drawable.ic_notification).setColor(VIOLET).setContentTitle(title).setContentText(text)
        .setContentIntent(opens(screen)).setAutoCancel(true)

    fun opens(screen: String): PendingIntent = PendingIntent.getActivity(
        context, screen.hashCode(),
        Intent(context, MainActivity::class.java).putExtra(SCREEN, screen).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** The data makes each one different, so that a button never acts on an older session or task. */
    private fun does(action: String, id: String, tag: String? = null, title: String? = null): PendingIntent = PendingIntent.getBroadcast(
        context, 0, Intent(context, AlertReceiver::class.java).setAction(action).setData("doit-alert:$id".toUri()).putExtra(TAG, tag).putExtra(TITLE, title),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** For the tick on the widget. */
    fun completes(task: String) = does(COMPLETE_TASK, task)

    private fun show(id: Int, notification: NotificationCompat.Builder, tag: String? = null) {
        val allowed = Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        if (allowed) manager.notify(tag, id, notification.build())
    }

    /** Shows the timer counting down, or removes it when no session runs. */
    fun focus(session: FocusSession?, now: Instant = Instant.now()) {
        val alarms = context.getSystemService(AlarmManager::class.java)
        val left = session?.remaining(now) ?: 0.0
        if (session == null || left <= 0) {
            manager.cancel(FOCUS_ID)
            if (session == null) manager.cancel(TIME_UP_ID)
            focusEnd(PendingIntent.FLAG_NO_CREATE)?.let(alarms::cancel)
            return
        }
        manager.cancel(TIME_UP_ID)
        val title = session.taskTitle ?: "Focus session"
        val end = now.plusMillis((left * 1000).toLong())
        val paused = session.pausedAt != null
        val shown = builder(FOCUS, title, if (paused) "Paused, ${timer(left)} left" else "Focusing for ${duration(session.plannedMinutes)}", "focus")
            .setOngoing(true).setAutoCancel(false).setOnlyAlertOnce(true).setCategory(NotificationCompat.CATEGORY_STOPWATCH)
            .addAction(0, if (paused) "Resume" else "Pause", does(if (paused) RESUME else PAUSE, session.id))
        if (session.taskId != null) shown.addAction(0, "Task finished", does(FINISH_TASK, session.id))
        if (paused) focusEnd(PendingIntent.FLAG_NO_CREATE)?.let(alarms::cancel)
        else {
            shown.setWhen(end.toEpochMilli()).setShowWhen(true).setUsesChronometer(true).setChronometerCountDown(true).setTimeoutAfter((left * 1000).toLong())
            // This kind of alarm also rings while the phone is asleep, within a few minutes, and needs no special permission.
            alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, end.toEpochMilli(), focusEnd(PendingIntent.FLAG_UPDATE_CURRENT, session)!!)
        }
        show(FOCUS_ID, shown)
    }

    /** There is one alarm at most: a new session replaces the alarm of the last one. */
    private fun focusEnd(flag: Int, session: FocusSession? = null): PendingIntent? = PendingIntent.getBroadcast(
        context, 0, Intent(context, AlertReceiver::class.java).setAction(FOCUS_ENDED).putExtra(SESSION, session?.id).putExtra(TITLE, session?.taskTitle),
        PendingIntent.FLAG_IMMUTABLE or flag,
    )

    fun timeUp(session: String, task: String?) {
        manager.cancel(FOCUS_ID)
        val shown = builder(TIME_UP, "Time's up", if (task != null) "Did you finish “$task”?" else "Well done. Take a break.", "focus")
            .setCategory(NotificationCompat.CATEGORY_ALARM)
        if (task != null) shown.addAction(0, "Finished", does(FINISH_TASK, session)).addAction(0, "Not yet", does(FINISH, session))
        else shown.addAction(0, "End session", does(FINISH, session))
        show(TIME_UP_ID, shown)
    }

    /** An alarm for each reminder still to come. Whether it still holds is checked when it rings, so old ones do no harm. */
    fun remindOf(tasks: List<Task>, now: Instant = Instant.now()) {
        for (t in tasks) if (!t.done && t.remindAt != null && t.remindAt > now) ring(REMIND, t.id, t.title, t.remindAt)
    }

    /** Reminds of a task again, on this phone only. */
    fun snooze(task: String, title: String, until: Instant) = ring(REMIND_AGAIN, task, title, until)

    private fun ring(action: String, task: String, title: String, at: Instant) {
        val alarms = context.getSystemService(AlarmManager::class.java)
        val intent = Intent(context, AlertReceiver::class.java).setAction(action).setData("doit-alert:$task".toUri()).putExtra(TITLE, title).putExtra(AT, at.toEpochMilli())
        val rings = PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val exact = Build.VERSION.SDK_INT < 31 || alarms.canScheduleExactAlarms()
        if (exact) alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at.toEpochMilli(), rings)
        else alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at.toEpochMilli(), rings) // within a few minutes
    }

    /** A reminder that the user asked for. The server's copy has the same tag, so there is never more than one. */
    fun asked(task: String, title: String, text: String = "You asked to be reminded now.") {
        val tag = askedTag(task)
        show(
            REMINDER_ID,
            builder(ASKED, title, text, "tasks").setCategory(NotificationCompat.CATEGORY_REMINDER)
                .addAction(0, "Done", does(COMPLETE_TASK, task, tag)).addAction(0, "In 10 min", does(SNOOZE_SHORT, task, tag, title))
                .addAction(0, "In 1 hour", does(SNOOZE_LONG, task, tag, title)),
            tag,
        )
    }

    fun upNext(block: Block, zone: ZoneId, now: Instant = Instant.now()) {
        val shown = builder(REMINDERS, "Up next: ${block.title}", "Starts at ${clockTime(block.startsAt, zone)}, for ${duration(block.minutes())}.", "planner")
            .setTimeoutAfter(Duration.between(now, block.endsAt).toMillis().coerceAtLeast(1))
        val tag = "block:${block.id}"
        block.taskId?.let { shown.addAction(0, "Start now", does(START_TASK, it, tag)) }
        show(REMINDER_ID, shown.setGroup(REMINDERS), tag)
    }

    fun reminders(new: List<Reminder>) {
        for (r in new) {
            if (r.kind == "asked" && r.taskId != null) {
                asked(r.taskId, r.title, r.body)
                continue
            }
            val shown = builder(REMINDERS, r.title, r.body, screenFor(r.kind)).setStyle(NotificationCompat.BigTextStyle().bigText(r.body))
                .setWhen(r.createdAt.toEpochMilli()).setShowWhen(true).setGroup(REMINDERS)
            if (r.taskId != null && r.kind in setOf("deadline", "upcoming")) shown
                .addAction(0, "Start now", does(START_TASK, r.taskId, r.id)).addAction(0, "Done", does(COMPLETE_TASK, r.taskId, r.id))
            show(REMINDER_ID, shown, r.id)
        }
        if (new.size > 1) show(SUMMARY_ID, builder(REMINDERS, "DOIT", "${new.size} reminders", "home").setGroup(REMINDERS).setGroupSummary(true).setSilent(true))
    }

    /** After a button that could not reach the server. */
    fun failed(message: String) = show(TIME_UP_ID, builder(REMINDERS, "That didn't work", message, "home"))

    fun dismiss(reminder: Reminder) {
        dismiss(reminder.id)
        reminder.taskId?.let { dismiss(askedTag(it)) }
    }

    fun dismiss(tag: String) = manager.cancel(tag, REMINDER_ID)

    /** The user has read them in the app. */
    fun clearReminders() {
        val shown = context.getSystemService(NotificationManager::class.java).activeNotifications
        for (n in shown) if (n.id == REMINDER_ID || n.id == SUMMARY_ID) manager.cancel(n.tag, n.id)
    }

    fun clear() {
        focus(null)
        clearReminders()
    }
}

private fun askedTag(task: String) = "asked:$task"

private fun screenFor(kind: String) = when (kind) {
    "deadline", "asked" -> "tasks"
    "upcoming", "recovery" -> "planner"
    "focus" -> "focus"
    "weekly" -> "review"
    "minutes" -> "meetings"
    else -> "home"
}
