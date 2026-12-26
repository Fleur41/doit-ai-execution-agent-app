package com.fleur41.doit

import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Message
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatTest {
    private fun reply(text: String = "Done.", engine: String? = "sarvam", vararg actions: Execution) = Message("m", "c", "assistant", text, engine, actions.toList())
    private fun action(status: ExecutionStatus, result: Map<String, Any?>? = null) = Execution("e", "t", "s", false, status, null, result, null)

    @Test
    fun aReplyOffersWhatPeopleAskNext() {
        assertEquals(listOf("Add this to my tasks", "Draft an email about this", "What should I do next?"), followUps(listOf(reply())))
        assertEquals("Make it shorter", followUps(listOf(reply("word ".repeat(80)))).first())
        assertTrue("Add this to my tasks" !in followUps(listOf(reply(actions = arrayOf(action(ExecutionStatus.Executed))))))
    }

    @Test
    fun nothingIsOfferedBeforeADecision() {
        assertTrue(followUps(emptyList()).isEmpty())
        assertTrue(followUps(listOf(reply(engine = "error"))).isEmpty())
        assertTrue(followUps(listOf(reply(engine = "basic"))).isEmpty())
        assertTrue(followUps(listOf(reply(actions = arrayOf(action(ExecutionStatus.Proposed))))).isEmpty())
        assertTrue(followUps(listOf(reply(actions = arrayOf(action(ExecutionStatus.Executed, mapOf("questions" to listOf("Who?"))))))).isEmpty())
        assertTrue(followUps(listOf(reply(), Message("u", "c", "user", "Hi", null, emptyList()))).isEmpty())
    }
}
