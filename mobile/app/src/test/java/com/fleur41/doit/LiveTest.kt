package com.fleur41.doit

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.Transcript
import com.fleur41.doit.voice.LiveWords
import com.fleur41.doit.voice.loudest
import com.fleur41.doit.voice.wav
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.CopyOnWriteArrayList

@RunWith(RobolectricTestRunner::class)
class LiveTest {
    @get:Rule val folder = TemporaryFolder()
    private val server = MockWebServer()
    private val scope = CoroutineScope(Dispatchers.Default)
    private val got = CopyOnWriteArrayList<String>()
    private lateinit var live: LiveWords
    private var atTheEnd: (WebSocket) -> Unit = {}
    private var refuse = false

    private val doit = object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) = Unit

        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            got += "sound ${bytes.size}"
            webSocket.send("""{"text":"Call mum","language":null,"done":false}""")
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            got += text
            if (text == "end") atTheEnd(webSocket)
        }
    }

    @Before
    fun start() = runBlocking {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest) = when {
                request.url.encodedPath.endsWith("/auth/refresh") -> answer("""{"access_token":"fresh","user":$USER}""")
                refuse -> answer("{}", 403)
                else -> MockResponse.Builder().webSocketUpgrade(doit).build()
            }
        }
        server.start()
        val settings = LocalSettings(PreferenceDataStoreFactory.create { folder.root.resolve("live.preferences_pb") })
        settings.setServer(server.url("/").toString())
        live = LiveWords(Api(settings), scope)
    }

    @After
    fun stop() {
        scope.cancel()
        server.close()
    }

    @Test
    fun wordsAppearAndTheLastOnesCount() = runBlocking {
        atTheEnd = { it.send("""{"text":"Call mum today.","language":"en-IN","done":true}"""); it.close(1000, null) }
        live.start()
        live.add(ByteArray(100)) // before there is a connection
        withTimeout(5_000) { live.words.first { it == "Call mum" } }
        live.add(ByteArray(50))
        assertEquals(Transcript("Call mum today.", "en-IN"), live.finish())
        assertEquals(listOf("fresh", "sound 100", "sound 50", "end"), got.toList())
    }

    @Test
    fun withoutAFinalAnswerTheRecordingIsUsed() = runBlocking {
        atTheEnd = { it.close(1011, null) }
        live.start()
        live.add(ByteArray(100))
        withTimeout(5_000) { live.words.first { it.isNotEmpty() } }
        assertNull(live.finish())
        refuse = true // a server that does not know live words
        live.start()
        assertEquals("", live.words.value)
        assertNull(live.finish())
        live.cancel()
        assertNull(live.finish())
    }

    @Test
    fun theRecordingIsAProperSoundFile() {
        val sound = ByteBuffer.allocate(6).order(ByteOrder.LITTLE_ENDIAN).putShort(5).putShort(-32768).putShort(100).array()
        assertEquals(32768, loudest(sound, 6))
        assertEquals(5, loudest(sound, 2))
        val file = ByteBuffer.wrap(wav(sound)).order(ByteOrder.LITTLE_ENDIAN)
        assertEquals(50, file.capacity())
        assertEquals(listOf(42, 16_000, 32_000, 6), listOf(4, 24, 28, 40).map(file::getInt))
        assertArrayEquals(sound, file.array().copyOfRange(44, 50))
    }
}
