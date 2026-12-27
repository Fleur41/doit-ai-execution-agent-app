package com.fleur41.doit.voice

import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.LiveMessage
import com.fleur41.doit.data.Transcript
import com.fleur41.doit.data.fromJson
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString.Companion.toByteString

private const val PATIENCE_MS = 7_000L

/**
 * The words while someone speaks. Nothing here is allowed to get in the way of recording: when anything goes wrong,
 * [finish] answers null and the recording is sent instead.
 */
class LiveWords(private val api: Api, private val scope: CoroutineScope) {
    private val _words = MutableStateFlow("")
    val words: StateFlow<String> = _words.asStateFlow()
    @Volatile private var talk: Talk? = null

    fun start() {
        cancel()
        val next = Talk()
        talk = next
        scope.launch {
            try {
                next.connected(api.live(next))
            } catch (_: ApiException) {
                next.result.complete(null)
            }
        }
    }

    /** Called from the recorder's own thread. */
    fun add(sound: ByteArray) {
        talk?.add(sound)
    }

    /** Everything that was said, or null when that is not certain. */
    suspend fun finish(): Transcript? {
        val current = talk ?: return null
        val heard = if (current.end()) withTimeoutOrNull(PATIENCE_MS) { current.result.await() } else null
        if (talk === current) talk = null
        current.close()
        return heard
    }

    fun cancel() {
        talk?.close()
        talk = null
        _words.value = ""
    }

    private inner class Talk : WebSocketListener() {
        val result = CompletableDeferred<Transcript?>()
        private var socket: WebSocket? = null
        private val waiting = mutableListOf<ByteArray>()
        private var closed = false

        @Synchronized
        fun connected(to: WebSocket) {
            if (closed) return to.cancel()
            socket = to
            for (sound in waiting) to.send(sound.toByteString())
            waiting.clear()
        }

        @Synchronized
        fun add(sound: ByteArray) {
            socket?.send(sound.toByteString()) ?: waiting.add(sound)
        }

        /** False when there is no connection to finish. */
        @Synchronized
        fun end(): Boolean = socket?.send("end") == true

        @Synchronized
        fun close() {
            closed = true
            socket?.close(1000, null)
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            val message = fromJson<LiveMessage>(text) ?: return
            if (talk === this) _words.value = message.text
            if (message.done) result.complete(Transcript(message.text, message.language))
        }

        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            webSocket.close(1000, null)
            result.complete(null)
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            result.complete(null)
        }
    }
}
