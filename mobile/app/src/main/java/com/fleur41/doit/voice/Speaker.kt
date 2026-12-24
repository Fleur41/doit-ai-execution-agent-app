package com.fleur41.doit.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException

/** Reads text aloud with Bulbul. The text itself is always on screen, so a failure is only a notice. */
class Speaker(context: Context, private val scope: CoroutineScope, private val api: Api, private val onError: (String) -> Unit) {
    private val file = File(context.cacheDir, "reply.mp3")
    private var player: MediaPlayer? = null
    private var job: Job? = null
    private val _speaking = MutableStateFlow(false)
    val speaking: StateFlow<Boolean> = _speaking.asStateFlow()

    fun speak(text: String, language: String) {
        stop()
        _speaking.value = true
        job = scope.launch {
            try {
                val audio = api.speech(text, language)
                withContext(Dispatchers.IO) { file.writeBytes(audio) }
                player = MediaPlayer().apply {
                    setAudioAttributes(
                        AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
                    )
                    setDataSource(file.path)
                    setOnCompletionListener { stop() }
                    prepare()
                    start()
                }
            } catch (e: ApiException) {
                stop()
                onError(e.message ?: "Voice isn't available right now.")
            } catch (_: IOException) {
                stop()
                onError("This phone couldn't play the reply.")
            }
        }
    }

    fun stop() {
        _speaking.value = false
        player?.release()
        player = null
        job?.cancel()
    }
}
