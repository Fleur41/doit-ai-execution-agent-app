package com.fleur41.doit

import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.ui.nowAbove
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.Instant

class TimelineTest {
    private val start = Instant.parse("2026-12-26T09:00:00Z")
    private fun at(minutes: Long) = start.plusSeconds(minutes * 60)
    private fun block(from: Long, to: Long) = Block("$from", null, "task", BlockStatus.Scheduled, "x", at(from), at(to))

    @Test
    fun theLineIsOnlyShownBetweenBlocks() {
        val day = listOf(block(0, 30), block(30, 60), block(90, 120))
        assertEquals(2, nowAbove(day, at(60))) // the moment the second one ends
        assertEquals(2, nowAbove(day, at(75)))
        assertNull(nowAbove(day, at(45))) // filled in as the current block instead
        assertNull(nowAbove(day, at(-5))) // not begun
        assertNull(nowAbove(day, at(120))) // over
        assertNull(nowAbove(emptyList(), at(0)))
    }
}
