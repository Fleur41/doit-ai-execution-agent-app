package com.fleur41.doit.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Build
import com.fleur41.doit.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.io.File
import kotlin.math.sqrt

private const val MAX_SECONDS = 28 // Saaras accepts up to 30 seconds per request
private const val TICK_MS = 80L

/** Records the microphone. `level` follows the voice from 0 to 1 and is null when not recording. */
class Recorder(
    private val context: Context,
    private val scope: CoroutineScope,
    private val onAudio: (File) -> Unit,
    private val onNothing: (String) -> Unit,
) {
    private val file = File(context.cacheDir, "speech.m4a")
    private var recorder: MediaRecorder? = null
    private var meter: Job? = null
    private var peak = 0
    private var silence: AudioTrack? = null
    private val _level = MutableStateFlow<Float?>(null)
    val level: StateFlow<Float?> = _level.asStateFlow()

    /** Needs the microphone permission. Returns false when the microphone is not available. */
    fun start(): Boolean {
        if (recorder != null) return true
        @Suppress("DEPRECATION")
        val next = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(context) else MediaRecorder()
        try {
            next.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            next.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            next.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            next.setAudioSamplingRate(44_100)
            next.setAudioEncodingBitRate(96_000)
            next.setOutputFile(file.path)
            next.prepare()
            next.start()
        } catch (_: Exception) { // MediaRecorder reports a busy microphone in several different ways
            next.release()
            return false
        }
        recorder = next
        if (onEmulator) silence = playSilence()
        peak = 0
        _level.value = 0f
        meter = scope.launch {
            repeat((MAX_SECONDS * 1000 / TICK_MS).toInt()) {
                delay(TICK_MS)
                val amplitude = next.maxAmplitude
                peak = maxOf(peak, amplitude)
                val loudness = sqrt(amplitude / 32_767f)
                _level.value = (_level.value ?: 0f) * 0.5f + loudness * 0.5f
            }
            stop()
        }
        return true
    }

    fun stop(discard: Boolean = false) {
        val current = recorder ?: return
        recorder = null
        _level.value = null
        val usable = runCatching { current.stop() }.isSuccess // fails when nothing was recorded yet
        current.release()
        silence?.release()
        silence = null
        if (usable && !discard && peak >= AUDIBLE) onAudio(file) else {
            file.delete()
            if (!discard) onNothing(if (usable) NO_SOUND else "That was too short to hear. Please try again.")
        }
        meter?.cancel()
    }
}

/** Even a quiet room is louder than this. Below it, the microphone is switched off or not connected. */
internal const val AUDIBLE = 10

internal val NO_SOUND get() = "No sound came from the microphone. " +
    if (onEmulator) "Turn it on for the emulator: run \"make mic\"." else "Check that nothing is blocking it or switching it off."

internal val onEmulator = BuildConfig.DEBUG && Build.HARDWARE == "ranchu"

/** The Android emulator stops its microphone when its speaker goes idle after 3 seconds, so keep the speaker busy. */
internal fun playSilence(): AudioTrack? = runCatching {
    val rate = 44_100
    AudioTrack.Builder()
        .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build())
        .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
        .setTransferMode(AudioTrack.MODE_STATIC)
        .setBufferSizeInBytes(rate * 2)
        .build()
        .apply {
            write(ByteArray(rate * 2), 0, rate * 2)
            setLoopPoints(0, rate, -1)
            play()
        }
}.getOrNull()
