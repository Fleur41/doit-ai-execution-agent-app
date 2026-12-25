package com.fleur41.doit

import android.app.AlarmManager
import android.app.Application
import android.app.Notification
import android.app.NotificationManager
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.alerts.Alerts
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.Plan
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Reminder
import com.fleur41.doit.work.toAnnounce
import com.fleur41.doit.work.upcoming
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.time.Instant
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class AlertsTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val now = Instant.parse("2026-12-24T11:00:00Z")
    private val alarms get() = shadowOf(context.getSystemService(AlarmManager::class.java)).scheduledAlarms
    private val shown get() = shadowOf(context.getSystemService(NotificationManager::class.java)).allNotifications

    @Before
    fun allow() = shadowOf(context).grantPermissions(android.Manifest.permission.POST_NOTIFICATIONS)

    private fun session(paused: Instant? = null, task: String? = "t") =
        FocusSession("s", task, "Write report", 25, 5, now.minusSeconds(600), paused, 0.0, emptyList(), "active", 0)

    private fun Notification.buttons() = actions.map { "${it.title}" }

    @Test
    fun theRunningTimerCountsDownAndRingsAtItsEnd() {
        val alerts = Alerts(context)
        alerts.focus(session(), now)
        val end = now.plusSeconds(900).toEpochMilli()
        assertEquals(end, shown.single().`when`)
        assertTrue(shown.single().extras.getBoolean(Notification.EXTRA_CHRONOMETER_COUNT_DOWN))
        assertEquals(listOf("Pause", "Task finished"), shown.single().buttons())
        assertEquals(end, alarms.single().triggerAtMs)
        alerts.focus(session(paused = now), now)
        assertEquals(listOf("Resume", "Task finished"), shown.single().buttons())
        assertTrue(alarms.isEmpty())
        alerts.focus(null)
        assertTrue(shown.isEmpty())
    }

    @Test
    fun nothingIsShownWithoutPermission() {
        shadowOf(context).denyPermissions(android.Manifest.permission.POST_NOTIFICATIONS)
        Alerts(context).focus(session(), now)
        assertTrue(shown.isEmpty())
    }

    private fun reminder(id: String, minutesAgo: Long, kind: String = "deadline", task: String? = null, read: Boolean = false) =
        Reminder(id, id, "", now.minusSeconds(minutesAgo * 60), if (read) now else null, kind, task)

    private fun block(id: String, inMinutes: Long, status: BlockStatus = BlockStatus.Scheduled, kind: String = "task") =
        Block(id, "task-$id", kind, status, id, now.plusSeconds(inMinutes * 60), now.plusSeconds(inMinutes * 60 + 1800))

    private fun day(vararg blocks: Block) =
        LocalDate.parse("2026-12-24").let { PlanDay(it, Plan("p", it, 60, "", emptyList(), blocks.toList()), null, emptyList()) }

    @Test
    fun eachReminderIsAnnouncedOnceAndOnlyWhileItHelps() {
        val all = listOf(
            reminder("new", 5), reminder("read", 5, read = true), reminder("old", 60), reminder("earlier", 20),
            reminder("planned", 3, "upcoming", "task-a"), reminder("late", 15, "upcoming", "x"), reminder("soon", 2, "upcoming", "x"),
        )
        assertEquals(listOf("earlier", "new", "soon"), toAnnounce(all, now.minusSeconds(1800), now, day(block("a", 5))).map { it.id })
        assertEquals(listOf("soon"), toAnnounce(all, now.minusSeconds(200), now, day(block("a", 5))).map { it.id })
        assertTrue(toAnnounce(emptyList(), now, now, null).isEmpty())
    }

    @Test
    fun reminderButtonsActOnTheirTask() {
        Alerts(context).reminders(listOf(reminder("due", 1, task = "t"), reminder("minutes", 1, "minutes")))
        val bySubject = shown.associateBy { "${it.extras.getCharSequence(Notification.EXTRA_TITLE)}" }
        assertEquals(listOf("Start now", "Done"), bySubject.getValue("due").buttons())
        assertNull(bySubject.getValue("minutes").actions)
        assertEquals("2 reminders", "${bySubject.getValue("DOIT").extras.getCharSequence(Notification.EXTRA_TEXT)}")
    }

    @Test
    fun onlyTasksStillToComeGetANotice() {
        val plan = day(block("now", 3), block("later", 30), block("done", 40, BlockStatus.Completed), block("rest", 50, kind = "break"))
        assertEquals(listOf("later"), upcoming(plan, now).map { it.id })
    }
}
