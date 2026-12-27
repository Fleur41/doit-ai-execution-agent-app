package com.fleur41.doit

import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Message
import com.fleur41.doit.data.pieces
import com.fleur41.doit.data.sentenceWith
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

    @Test
    fun earlierMessagesGoInFront() {
        fun page(numbers: IntRange) = numbers.map { Message("$it", "c", "user", "$it", null, emptyList()) }
        val latest = ChatState("c", page(150..249), more = true, loadingEarlier = true)
        val both = latest.withEarlier("150", page(50..149))
        assertEquals((50..249).map { "$it" }, both.messages.map { it.id })
        assertTrue(both.more && !both.loadingEarlier)
        assertTrue(!both.withEarlier("50", page(0..49)).more)
        assertEquals(both, both.withEarlier("150", page(50..149))) // asked before something else was opened
        val old = latest.withEarlier("150", page(150..249)) // a server that knows no pages
        assertEquals(latest.messages to false, old.messages to old.more)
    }

    @Test
    fun theSentenceWithMostWordsIsMarked() {
        fun marked(text: String, vararg words: String) = sentenceWith(text, words.toList())?.let(text::substring)
        val text = "Book the hall. The florist is Zawadi, at 9.30 sharp!\nCall the florist"
        assertEquals("The florist is Zawadi, at 9.30 sharp!", marked(text, "FLORIST"))
        assertEquals("Call the florist", marked(text, "florist", "call"))
        assertEquals("यह दूसरा है।", marked("पहला। यह दूसरा है। तीसरा", "दूसरा"))
        assertEquals(null, marked(text, "zebra"))
    }

    @Test
    fun aLongTranscriptIsCutIntoPieces() {
        assertEquals(listOf("Ann: Hi.", "Bo: Hello."), pieces("Ann: Hi.\n\nBo: Hello.\n"))
        assertEquals(listOf("One two.", "Three four."), pieces("One two. Three four.", 12))
        assertEquals(listOf("one two", "three"), pieces("one two three", 10))
        assertEquals(listOf("abcd", "ef"), pieces("abcdef", 4))
        val long = "Nobody stops talking here. ".repeat(9000)
        val parts = pieces(long)
        assertTrue(parts.all { it.length <= 1000 })
        assertEquals(long.trim(), parts.joinToString(" "))
    }
}
