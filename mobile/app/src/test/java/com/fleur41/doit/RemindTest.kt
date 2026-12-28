package com.fleur41.doit

import android.app.AlarmManager
import android.app.Application
import android.app.Notification
import android.app.NotificationManager
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.alerts.Alerts
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.Reminder
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.TaskFilter
import com.fleur41.doit.data.TaskKind
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.data.joinLink
import com.fleur41.doit.data.kind
import com.fleur41.doit.data.startOfWeek
import com.fleur41.doit.ui.detail
import com.fleur41.doit.work.toAnnounce
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

/** Reminders at a chosen time, meetings that can be moved, and the week. */
@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class RemindTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val now = Instant.parse("2026-12-24T11:00:00Z")
    private val alarms get() = shadowOf(context.getSystemService(AlarmManager::class.java)).scheduledAlarms
    private val shown get() = shadowOf(context.getSystemService(NotificationManager::class.java)).allNotifications

    @Before
    fun allow() = shadowOf(context).grantPermissions(android.Manifest.permission.POST_NOTIFICATIONS)

    private fun task(id: String, remindAt: Instant? = null, status: String = "pending", title: String = "Task $id") =
        Task(id, title, status, Priority.Medium, 30, null, emptyList(), remindAt = remindAt)

    @Test
    fun eachOpenTaskRingsOnceAtItsMoment() {
        val alerts = Alerts(context)
        val later = now.plusSeconds(600)
        alerts.remindOf(listOf(task("a", later), task("b", now.minusSeconds(1)), task("c", later, "completed"), task("d")), now)
        assertEquals(listOf(later.toEpochMilli()), alarms.map { it.triggerAtMs })
        alerts.remindOf(listOf(task("a", later.plusSeconds(60))), now)
        assertEquals("a moved reminder replaces the old one", listOf(later.plusSeconds(60).toEpochMilli()), alarms.map { it.triggerAtMs })
        alerts.snooze("a", "Task a", later)
        assertEquals("a snoozed one has its own alarm", 2, alarms.size)
    }

    @Test
    fun aReminderOffersDoneAndLater() {
        val alerts = Alerts(context)
        alerts.asked("a", "Call Mum")
        alerts.reminders(listOf(Reminder("r", "Call Mum", "You asked to be reminded at 11:00.", now, null, "asked", "a")))
        assertEquals("the server's copy takes the same place", 1, shown.size)
        assertEquals(listOf("Done", "In 10 min", "In 1 hour"), shown.single().actions.map { "${it.title}" })
        assertEquals("Call Mum", "${shown.single().extras.getCharSequence(Notification.EXTRA_TITLE)}")
    }

    @Test
    fun whatThisPhoneRemindedOfIsNotAnnouncedAgain() {
        fun reminder(id: String, kind: String, task: String) = Reminder(id, id, "", now, null, kind, task)
        val all = listOf(reminder("rang", "asked", "a"), reminder("other", "asked", "b"), reminder("snoozed", "deadline", "a"), reminder("due", "deadline", "c"))
        val reminded = mapOf("a" to now.plusSeconds(20), "c" to now.minusSeconds(3600))
        assertEquals(listOf("other", "due"), toAnnounce(all, now.minusSeconds(60), now, null, reminded).map { it.id })
    }

    @Test
    fun callsAreFoundInAnEvent() {
        assertEquals("https://meet.google.com/abc-defg-hij", joinLink("Room 4 https://meet.google.com/abc-defg-hij <br>"))
        assertEquals("https://us02web.zoom.us/j/123?pwd=x&a=b", joinLink("Zoom: https://us02web.zoom.us/j/123?pwd=x&amp;a=b"))
        assertEquals("", joinLink("https://zoom.us.example.com/j/1 and https://example.com"))
        assertEquals("", joinLink("null null"))
    }

    private fun preview(json: String) = fromJson<Execution>(
        """{"id":"e","tool":"t","arguments":{},"status":"proposed","destructive":false,"summary":"s","preview":$json,"result":null,"error":null,"group":"change"}""",
    )!!.also { assertEquals("change", it.group) }.preview!!

    @Test
    fun changesToMeetingsAreReadAndSummedUp() {
        val times = """"starts_at":"2026-12-26T10:00:00Z","ends_at":"2026-12-26T10:30:00Z""""
        val moved = preview("""{"type":"meeting_move","title":"Budget",$times,"before":{"starts_at":"2026-12-25T10:00:00Z","ends_at":"2026-12-25T10:30:00Z"},"guests":2,"conflicts":["Lunch"]}""")
        assertTrue((moved as Preview.MeetingMove).guests == 2 && " → " in detail(moved, ZoneOffset.UTC))
        val cancelled = preview("""{"type":"meeting_cancel","title":"Budget",$times,"all_day":true,"mine":true,"guests":1}""")
        assertEquals("All day, guests are told", detail(cancelled, ZoneOffset.UTC))
        val old = fromJson<CalendarEvent>("""{"title":"x",$times,"place":"","all_day":false}""")!!
        assertEquals("an older server sends no id", "", old.id + old.link)
    }

    @Test
    fun aBreakFollowsOnlyAFinishedSession() {
        fun session(status: String, rest: Int = 5, end: Instant? = now) = FocusSession("s", null, null, 25, rest, now, null, 0.0, emptyList(), status, 0, end)
        assertEquals(now.plusSeconds(300), session("completed").breakEnd)
        for (none in listOf(session("abandoned"), session("completed", rest = 0), session("active", end = null))) assertNull(none.breakEnd)
    }

    @Test
    fun aTaskGetsItsPictureFromTheFirstKnownWord() {
        fun kind(title: String, category: String = "General", link: String? = null) = task("a", title = title).copy(category = category, link = link).kind
        assertEquals(TaskKind.Call, kind("Call the bank"))
        assertEquals(TaskKind.Learn, kind("Chapter 4", "Study"))
        assertEquals("to book is not to read", TaskKind.Travel, kind("Book flights"))
        assertEquals(TaskKind.Link, kind("Something", link = "https://example.com"))
        assertEquals("only whole words count", TaskKind.Other, kind("Recall the runway"))
    }

    @Test
    fun aWeekStartsOnItsFirstDayAndStarsAreAFilter() {
        val thursday = LocalDate.parse("2026-12-24")
        assertEquals(LocalDate.parse("2026-12-21"), startOfWeek(thursday, DayOfWeek.MONDAY))
        assertEquals(LocalDate.parse("2026-12-20"), startOfWeek(thursday, DayOfWeek.SUNDAY))
        assertEquals(thursday, startOfWeek(thursday, DayOfWeek.THURSDAY))
        assertTrue(TaskFilter(false, starred = true).active)
        assertFalse(TaskFilter(false).active)
    }
}
