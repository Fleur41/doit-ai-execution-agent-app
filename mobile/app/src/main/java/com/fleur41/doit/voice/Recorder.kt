package com.fleur41.doit.voice

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Build
import com.fleur41.doit.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.sqrt

private const val MAX_SECONDS = 28 // Saaras accepts up to 30 seconds per request
private const val RATE = 16_000 // samples of two bytes in a second, which is what speech recognition uses
private const val PIECE = 2_560 // 80 milliseconds

/** Records the microphone. `level` follows the voice from 0 to 1 and is null when not recording. */
class Recorder(
    private val context: Context,
    private val scope: CoroutineScope,
    private val live: LiveWords,
    private val onAudio: (File) -> Unit,
    private val onNothing: (String) -> Unit,
) {
    private class Take(val microphone: AudioRecord, @Volatile var discarded: Boolean = false)

    @Volatile private var current: Take? = null
    private val _level = MutableStateFlow<Float?>(null)
    val level: StateFlow<Float?> = _level.asStateFlow()

    /** Needs the microphone permission. Returns false when the microphone is not available. */
    @SuppressLint("MissingPermission")
    fun start(): Boolean {
        if (current != null) return true
        val room = maxOf(AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), RATE)
        val next = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, room)
        val started = next.state == AudioRecord.STATE_INITIALIZED && runCatching { next.startRecording() }.isSuccess
        if (!started || next.recordingState != AudioRecord.RECORDSTATE_RECORDING) { // another app has the microphone
            next.release()
            return false
        }
        val take = Take(next)
        current = take
        _level.value = 0f
        live.start()
        val silence = if (onEmulator) playSilence() else null
        scope.launch {
            val sound = ByteArrayOutputStream()
            var peak = 0
            withContext(Dispatchers.IO) {
                val piece = ByteArray(PIECE)
                while (current === take && sound.size() < MAX_SECONDS * RATE * 2) {
                    val read = next.read(piece, 0, piece.size)
                    if (read <= 0) break // the microphone was taken away
                    sound.write(piece, 0, read)
                    live.add(piece.copyOf(read))
                    val loudest = loudest(piece, read)
                    peak = maxOf(peak, loudest)
                    _level.update { it?.let { level -> level * 0.5f + sqrt(loudest / 32_768f) * 0.5f } }
                }
                next.release()
                silence?.release()
            }
            if (current === take) stop() // it was not the user who stopped it
            if (!take.discarded) finish(sound.toByteArray(), peak)
        }
        return true
    }

    fun stop(discard: Boolean = false) {
        val take = current ?: return
        take.discarded = discard
        current = null
        _level.value = null
        if (discard) live.cancel()
    }

    private suspend fun finish(sound: ByteArray, peak: Int) {
        if (sound.size < RATE / 2 || peak < AUDIBLE) { // a quarter of a second
            live.cancel()
            return onNothing(if (peak < AUDIBLE && sound.size >= RATE / 2) NO_SOUND else "That was too short to hear. Please try again.")
        }
        val file = File(context.cacheDir, "speech.wav")
        withContext(Dispatchers.IO) { file.writeBytes(wav(sound)) }
        onAudio(file)
    }
}

/** Between 0 and 32768. */
internal fun loudest(sound: ByteArray, size: Int): Int {
    val samples = ByteBuffer.wrap(sound, 0, size).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
    var most = 0
    while (samples.hasRemaining()) most = maxOf(most, abs(samples.get().toInt()))
    return most
}

/** The same sound with the header that makes it a file. */
internal fun wav(sound: ByteArray): ByteArray = ByteBuffer.allocate(44 + sound.size).order(ByteOrder.LITTLE_ENDIAN)
    .put("RIFF".toByteArray()).putInt(36 + sound.size).put("WAVEfmt ".toByteArray())
    .putInt(16).putShort(1).putShort(1).putInt(RATE).putInt(RATE * 2).putShort(2).putShort(16)
    .put("data".toByteArray()).putInt(sound.size).put(sound).array()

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
