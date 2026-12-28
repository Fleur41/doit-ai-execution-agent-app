package com.fleur41.doit

import com.fleur41.doit.data.repeatLabel
import com.fleur41.doit.data.WEEKDAYS
import com.fleur41.doit.data.Project
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.TaskDraft
import com.fleur41.doit.data.at
import com.fleur41.doit.data.body
import com.fleur41.doit.data.change
import com.fleur41.doit.data.dueGroup
import com.fleur41.doit.data.draftDue
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.data.toJson
import com.fleur41.doit.data.remaining
import com.fleur41.doit.data.sessionDots
import com.fleur41.doit.data.timer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale

class DataTest {
    private val nairobi = ZoneId.of("Africa/Nairobi")
    private val now = Instant.parse("2026-12-24T11:00:00Z")

    @Test
    fun durationsAndTimersReadNaturally() {
        assertEquals(listOf("45 min", "1h", "1h 30m"), listOf(45, 60, 90).map { duration(it) })
        assertEquals("25:00", timer(1500.0))
        assertEquals("00:00", timer(-3.0))
    }

    @Test
    fun dueDatesUseTheUsersTimezone() {
        fun due(at: String) = dueLabel(Instant.parse(at), nairobi, now, Locale.US).replace('\u202f', ' ')
        assertEquals("Today 5:00 PM", due("2026-12-24T14:00:00Z"))
        assertEquals("Tomorrow 12:30 AM", due("2026-12-24T21:30:00Z")) // still the 24th in UTC
        assertEquals("28 Dec, 9:00 AM", due("2026-12-28T06:00:00Z"))
        assertEquals(Instant.parse("2026-12-24T15:00:00Z"), LocalDate.parse("2026-12-24").at("18:00:00", nairobi))

        fun draft(at: String?, words: String) = draftDue(at?.let(Instant::parse), words, nairobi, now, Locale.US)?.replace('\u202f', ' ')
        assertEquals("Due Mon 28 Dec, 9:00 AM, from “before Tuesday”", draft("2026-12-28T06:00:00Z", "before Tuesday"))
        assertEquals("Due Fri 25 Dec, 12:00 PM, from “tomorrow noon”", draft("2026-12-25T09:00:00Z", "tomorrow noon"))
        assertEquals("Due Today 5:00 PM", draft("2026-12-24T14:00:00Z", ""))
        assertEquals("No deadline, from “sometime”", draft(null, "sometime"))
        assertEquals(null, draft(null, ""))
    }

    @Test
    fun projectsSayHowFarTheyAre() {
        fun project(open: Int, done: Int) = fromJson<Project>("""{"id":"p","name":"Launch","color":"green","deadline":"2026-12-24T10:00:00Z","tasks_open":$open,"tasks_done":$done,"minutes_left":80}""")!!
        assertEquals(listOf("No tasks yet", "0 of 1 task done, 1h 20m left", "3 of 5 tasks done, 1h 20m left", "All 5 tasks done"), listOf(project(0, 0), project(1, 0), project(2, 3), project(0, 5)).map { it.state })
        assertEquals(listOf(0f, 0.6f), listOf(project(0, 0).progress, project(2, 3).progress))
        assertTrue(project(1, 0).late(now) && !project(0, 1).late(now)) // finished work is not late
    }

    private fun session(paused: Instant?) =
        FocusSession("1", null, null, 25, 5, now.minusSeconds(600), paused, 60.0, emptyList(), "active", 0)

    @Test
    fun pausedTimeDoesNotCount() {
        assertEquals(960.0, session(null).remaining(now), 0.01)
        assertEquals(1260.0, session(now.minusSeconds(300)).remaining(now.plusSeconds(9000)), 0.01)
        assertEquals(0.0, session(null).remaining(now.plusSeconds(9000)), 0.01)
    }

    private fun execution(preview: String) = fromJson<Execution>(
        """{"id":"e","tool":"t","summary":"s","destructive":false,"status":"proposed","result":null,"error":null,"new_field":1,"preview":$preview}""",
    )!!.preview

    @Test
    fun everyKindOfSuggestionIsUnderstood() {
        val task = """{"ref":"T1","title":"CV","description":"","category":"General","priority":"high","estimated_minutes":45,
            "deadline":"2026-12-24T17:00:00.123456+03:00","steps":["a"],"depends_on":[]}"""
        val drafts = execution("""{"type":"drafts","tasks":[$task],"available_minutes":60,"blocks":[],"unscheduled":[],"warnings":["w"]}""") as Preview.Drafts
        assertEquals(Priority.High, drafts.tasks.single().priority)
        assertEquals("", drafts.tasks.single().dueWords) // a card from before there were any
        assertEquals(Instant.parse("2026-12-24T14:00:00.123456Z"), drafts.tasks.single().deadline)
        // Exactly what the server sends for one simple task.
        assertEquals("Call the bank", (execution("""{"type": "task", "task": {"title": "Call the bank", "description": "", "category": "General", "priority": "medium", "estimated_minutes": 30, "deadline": null, "steps": [], "depends_on": []}}""") as Preview.NewTask).task.title)
        assertTrue(execution("""{"type":"changes","title":"x","before":{},"after":{"deadline":null}}""") is Preview.Changes)
        assertTrue(execution("""{"type":"app_message","app":"WhatsApp","to":"Team","group":true,"message":"Hi"}""") is Preview.AppMessage)
        val reminder = execution("""{"type":"app_message","app":"WhatsApp","to":"Dan","group":false,"message":"Hi","editable":true,"dates":[{"what":"Paint","deadline":null,"due_words":"","by":""}]}""") as Preview.AppMessage
        assertTrue(reminder.editable && reminder.dates.single().deadline == null)
        assertTrue(execution("""{"type":"open_app","app":"YouTube"}""") is Preview.OpenApp)
        assertTrue(execution("""{"type":"record","title":""}""") is Preview.Record)
        assertTrue(execution("""{"type":"days","blocks":[],"warnings":[]}""") is Preview.Days)
        val email = """{"type":"email","to":"a@b.co","subject":"s","body":"b","blanks":[]"""
        assertFalse((execution("$email}") as Preview.Email).google) // cards made before Google was connected
        assertTrue((execution("""$email,"google":true}""") as Preview.Email).google)
        assertTrue(execution("""{"type":"delete","task":{"title":"x"}}""") is Preview.Delete)
        assertEquals(null, execution("null"))
    }

    @Test
    fun appsAreFoundByTheNamePeopleSay() {
        val apps = listOf("WhatsApp", "WhatsApp Business", "Maps", "YouTube Music", "YouTube", "Google Pay", "Phone", "X")
        assertEquals("WhatsApp", bestMatch("whats app", apps))
        assertEquals("WhatsApp", bestMatch("Whatsapp", apps))
        assertEquals("YouTube", bestMatch("youtube app", apps))
        assertEquals("Google Pay", bestMatch("pay", apps))
        assertEquals("X", bestMatch("x", apps))
        assertEquals(null, bestMatch("Telegram", apps))
        assertEquals(null, bestMatch("…", apps))
    }

    @Test
    fun editedDraftsAreSentInTheBackendsFormat() {
        val draft = TaskDraft("T1", "CV", "", "General", Priority.Urgent, 30, null, listOf("a"), emptyList())
        val sent = draft.toJson()
        assertTrue(sent, """"estimated_minutes":30""" in sent && """"priority":"urgent"""" in sent && """"deadline":null""" in sent)
        assertEquals("""{"a":null,"b":[1,"x"],"c":true}""", body("a" to null, "b" to listOf(1, "x"), "c" to true).toJson())
        val dates = body("dates" to listOf(Instant.parse("2027-01-04T09:00:00Z"), null), "message" to null)
        assertEquals("""{"dates":["2027-01-04T09:00:00Z",null],"message":null}""", dates.toJson())
    }

    @Test
    fun emailsAreSplitIntoSubjectAndMessage() {
        assertEquals("Leaking tap" to "Hello,\nit leaks.", com.fleur41.doit.ui.splitEmail("Subject: Leaking tap\n\nHello,\nit leaks."))
        assertEquals(null to "Milk\nEggs", com.fleur41.doit.ui.splitEmail("Milk\nEggs"))
    }

    @Test
    fun changedValuesReadNaturally() {
        val changes = execution("""{"type":"changes","title":"x","before":{},"after":{"estimated_minutes":45,"deadline":null,"status":"in_progress","steps":["a","b"]}}""") as Preview.Changes
        assertEquals(listOf("45", "none", "in progress", "a, b"), changes.after.map { (key, value) -> com.fleur41.doit.ui.show(key, value, nairobi) })
    }

    @Test
    fun recordingsSavedByTheLastVersionCanStillBeSent() {
        val old = """{"id":"r1","title":"Budget","started_at":"2026-12-24T11:00:00Z","seconds":90}"""
        assertEquals(com.fleur41.doit.voice.MeetingFile("r1", "Budget", now, 90), fromJson<com.fleur41.doit.voice.MeetingFile>(old))
    }

    @Test
    fun fileNamesAreAcceptedEverywhere() {
        assertEquals("Budget Q1 Q2.txt", com.fleur41.doit.data.fileName(" Budget: Q1/Q2. "))
        assertEquals("DOIT.txt", com.fleur41.doit.data.fileName("???"))
    }

    @Test
    fun aMonthIsShownInWholeWeeks() {
        val december = com.fleur41.doit.data.monthGrid(java.time.YearMonth.of(2026, 12), java.time.DayOfWeek.MONDAY)
        assertEquals(LocalDate.parse("2026-11-30") to LocalDate.parse("2027-01-03"), december.first() to december.last())
        val february = com.fleur41.doit.data.monthGrid(java.time.YearMonth.of(2027, 2), java.time.DayOfWeek.MONDAY)
        assertEquals(28, february.size) // starts on a Monday and ends on a Sunday
        assertEquals(LocalDate.parse("2027-01-31"), com.fleur41.doit.data.monthGrid(java.time.YearMonth.of(2027, 2), java.time.DayOfWeek.SUNDAY).first())
    }

    @Test
    fun theScoreIsComparedWithYesterdayWithoutScolding() {
        fun day(rate: Double?) = com.fleur41.doit.data.DayPoint(LocalDate.parse("2026-12-24"), 0, 0, rate, 0.0)
        fun compare(today: Double?, yesterday: Double?) = com.fleur41.doit.data.comparison(day(today), day(yesterday))
        assertEquals("+25 from yesterday", compare(0.75, 0.5))
        assertEquals("Same as yesterday", compare(0.667, 0.667))
        assertEquals("Yesterday: 80", compare(0.1, 0.8))
        assertEquals("Yesterday: 80", compare(null, 0.8))
        assertEquals(null, compare(0.5, null))
    }

    @Test
    fun aPeriodIsComparedWithTheOneBeforeItWithoutToday() {
        fun day(done: Int, planned: Int) = com.fleur41.doit.data.DayPoint(LocalDate.parse("2026-12-24"), done, planned, null, 0.0)
        val today = day(0, 5)
        fun change(before: Double?, vararg days: com.fleur41.doit.data.DayPoint) =
            com.fleur41.doit.data.Summary(today, 0, null, 0.0, 0, 0, 0, days.toList() + today, emptyList(), before).change()
        assertEquals(25, change(0.5, day(3, 4), day(0, 0)))
        assertEquals(-50, change(0.5, day(0, 4)))
        assertEquals(null, change(0.5, day(0, 0)))
        assertEquals(null, change(null, day(3, 4))) // also from a server that does not send it yet
    }

    @Test
    fun openTasksAreGroupedByTheUsersDays() {
        fun group(at: String?) = dueGroup(at?.let(Instant::parse), now, nairobi)
        assertEquals("Overdue", group("2026-12-24T10:59:00Z")) // earlier today
        assertEquals("Today", group("2026-12-24T20:59:00Z"))
        assertEquals("Tomorrow", group("2026-12-24T21:00:00Z")) // still the 24th in UTC
        assertEquals("Later", group("2026-12-25T21:00:00Z"))
        assertEquals("No deadline", group(null))
    }

    @Test
    fun focusSessionsAreShownInWholeRounds() {
        assertEquals(listOf(4, 4, 8, 8, 12), listOf(0, 3, 4, 7, 8).map { sessionDots(it) })
        val point = """{"day":"2026-12-24","tasks_completed":0,"tasks_planned":0,"completion_rate":null,"focus_minutes":0.0"""
        assertEquals(3, fromJson<com.fleur41.doit.data.DayPoint>("$point,\"focus_sessions\":3}")!!.focusSessions)
        assertEquals(0, fromJson<com.fleur41.doit.data.DayPoint>("$point}")!!.focusSessions) // saved by an older version
    }

    @Test
    fun repeatingInWords() {
        val names = listOf("daily", "weeks:2", "monthly:31", WEEKDAYS, "tue", "mon,thu").map { repeatLabel(it, java.util.Locale.UK) }
        assertEquals(listOf("Every day", "Every 2 weeks", "Every month", "Weekdays", "Every Tuesday", "Every Mon, Thu"), names)
    }

    @Test
    fun aWeekInWords() {
        val json = """{"start":"2026-12-31","end":"2027-01-06","finished":["A"],"completion_rate":0.6,"previous_completion_rate":0.45,"focus_minutes":125,
            "best_day":"2027-01-05","slipped":[{"id":"t","title":"Taxes","why":"due","at":"2027-01-05T06:00:00Z"}],"open":2,"already_planned":1,"days":["2027-01-07"],
            "task_ids":["t"],"blocks":[],"warnings":[]}"""
        val review = com.fleur41.doit.data.fromJson<com.fleur41.doit.data.Review>(json)!!
        fun facts(r: com.fleur41.doit.data.Review) = com.fleur41.doit.data.reviewFacts(r, java.util.Locale.UK)
        assertEquals(listOf("60% of what you planned, 15 points more than the week before", "2h 5m of focus", "Most done on Tuesday"), facts(review))
        assertEquals("60% of what you planned", facts(review.copy(previousRate = 0.9))[0])
        assertEquals(emptyList<String>(), facts(review.copy(rate = null, focusMinutes = 0, bestDay = null)))
    }
}
