package com.fleur41.doit

import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.HourPoint
import com.fleur41.doit.data.Plan
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.deadlines
import com.fleur41.doit.data.suggest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

class SuggestionTest {
    private val nairobi = ZoneId.of("Africa/Nairobi")
    private val now = Instant.parse("2026-12-24T11:00:00Z") // 2 PM in Nairobi
    private val today = LocalDate.parse("2026-12-24")

    private fun block(title: String, from: Long, minutes: Long, kind: String = "task", status: BlockStatus = BlockStatus.Scheduled) =
        Block(title, title, kind, status, title, now.plusSeconds(from * 60), now.plusSeconds((from + minutes) * 60))

    private fun plan(vararg blocks: Block) = Plan("p", today, 60, "", emptyList(), blocks.toList())
    private fun day(active: Plan? = null, proposal: Plan? = null, missed: List<Block> = emptyList()) = PlanDay(today, active, proposal, missed)
    private fun task(deadline: String? = null, priority: Priority = Priority.Medium) =
        Task("t", "Report", "pending", priority, 90, deadline?.let(Instant::parse), emptyList())

    private fun suggested(day: PlanDay?, next: Task? = task(), hours: List<HourPoint> = emptyList()) = suggest(day, next, hours, 25, now, nairobi)

    @Test
    fun thePlanComesBeforeTheList() {
        val current = suggested(day(plan(block("Slides", -10, 30), block("Call", 25, 20))))!!
        assertEquals("Slides" to 25, current.title to current.minutes)
        assertTrue(current.why.startsWith("In your plan until"))
        val finished = block("Slides", -40, 60, status = BlockStatus.Completed)
        val later = suggested(day(plan(finished, block("Break", -5, 10, kind = "break"), block("Call", 5, 20))))!!
        assertEquals("Call" to 20, later.title to later.minutes)
        assertTrue(later.why.startsWith("Next in your plan"))
        assertEquals("Report" to 25, suggested(day(plan(finished)))!!.run { title to minutes })
    }

    @Test
    fun nothingIsSuggestedBeforeADecision() {
        assertNull(suggested(null))
        assertNull(suggested(day(proposal = plan(block("Slides", 5, 30)))))
        assertNull(suggested(day(missed = listOf(block("Slides", -60, 30, status = BlockStatus.Missed)))))
        assertNull(suggested(day(), next = null))
    }

    @Test
    fun theReasonIsTrue() {
        fun why(task: Task) = suggested(day(), task)!!.why
        assertEquals("The deadline has passed, so it comes first.", why(task("2026-12-24T10:00:00Z")))
        assertTrue(why(task("2026-12-24T14:00:00Z")).startsWith("Due today at"))
        assertEquals("Due tomorrow.", why(task("2026-12-24T21:30:00Z"))) // still the 24th in UTC
        assertEquals("Urgent priority.", why(task(priority = Priority.Urgent)))
        assertEquals("First on your list.", why(task()))
    }

    @Test
    fun deadlinesAreCountedUnlessTheSuggestionCoversThem() {
        fun due(id: String, at: String?) = task(at).copy(id = id, title = id)
        fun shown(suggested: String?, vararg tasks: Task) = deadlines(tasks.toList(), suggested, now, nairobi)
        val late = due("Rent", "2026-12-24T10:00:00Z")
        val soon = due("Call", "2026-12-24T14:00:00Z")
        val both = shown(null, due("Someday", null), soon, late, due("Tomorrow", "2026-12-24T21:30:00Z"))!!
        assertEquals(Triple("1 overdue, 1 due today", "Rent, Call", true), Triple(both.title, both.names, both.late))
        assertEquals("1 due today" to false, shown(null, soon)!!.run { title to this.late })
        assertEquals("Rent, Call and 1 more", shown("Rent", late, soon, due("Post", "2026-12-24T15:00:00Z"))!!.names)
        assertNull(shown("Rent", late))
        assertNull(shown(null, due("Someday", null)))
    }

    @Test
    fun aGoodHourIsMentionedOnlyDuringIt() {
        fun why(vararg hours: Pair<Int, Double>) = suggested(day(), hours = hours.map { HourPoint(it.first, it.second) })!!.why
        assertTrue(why(9 to 10.0, 14 to 50.0).endsWith("You usually focus best around now."))
        assertEquals("First on your list.", why(9 to 50.0, 14 to 10.0))
        assertEquals("First on your list.", why(14 to 0.0))
    }
}
