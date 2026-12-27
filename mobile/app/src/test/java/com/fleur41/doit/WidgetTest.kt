package com.fleur41.doit

import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.Plan
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.User
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.widget.glance
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.Instant
import java.time.ZoneId

class WidgetTest {
    private val user = fromJson<User>(USER)!!
    private val now = Instant.parse("2026-12-24T11:00:00Z")
    private val today = now.atZone(ZoneId.of(user.preferences.timezone)).toLocalDate()
    private val block = Block("b", "t", "task", BlockStatus.Scheduled, "Write report", now.minusSeconds(60), now.plusSeconds(1800))
    private val plan = Plan("p", today, 60, "", emptyList(), listOf(block))

    @Test
    fun showsTheNextTaskFromThePlan() {
        val shown = glance(user, PlanDay(today, plan, null, emptyList()), null, now)
        assertEquals("Write report" to "t", shown.title to shown.taskId)
    }

    @Test
    fun aTaskCanOnlyBeTickedWhenItIsCertain() {
        val others = mapOf(
            "Welcome to DOIT" to glance(null, null, null, now),
            "Your day" to glance(user, PlanDay(today.minusDays(1), plan, null, emptyList()), null, now), // yesterday's plan
            "Your plan is ready" to glance(user, PlanDay(today, null, plan, emptyList()), null, now),
            "Some tasks slipped" to glance(user, PlanDay(today, null, null, listOf(block)), null, now),
            "Nothing left for now" to glance(user, PlanDay(today, null, null, emptyList()), null, now),
        )
        for ((title, shown) in others) {
            assertEquals(title, shown.title)
            assertNull(shown.taskId)
        }
    }
}
