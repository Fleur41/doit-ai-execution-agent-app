package com.fleur41.doit.voice

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import com.fleur41.doit.MainActivity
import com.fleur41.doit.R
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.data.toJson
import com.fleur41.doit.work.Jobs
import com.squareup.moshi.Json
import com.squareup.moshi.JsonClass
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.File
import java.io.InputStream
import java.time.Duration
import java.time.Instant
import java.util.UUID

private const val MAX_MINUTES = 115 // Sarvam accepts up to two hours in one file
private const val CHANNEL = "recording"
private const val STOP = "stop"
private const val TITLE = "title"

/** A meeting recorded on this phone. It stays here until the server has it, also if the app is closed meanwhile. */
@JsonClass(generateAdapter = true)
data class MeetingFile(val id: String, val title: String, @Json(name = "started_at") val startedAt: Instant, val seconds: Int = 0, val mime: String = "audio/aac")

/** `silenced`: Android gives the microphone to another app, such as a call, and this recording gets nothing.
 * `soundless`: nothing at all has come from the microphone since the start. */
data class MeetingState(val file: MeetingFile, val silenced: Boolean = false, val soundless: Boolean = false)

/** Records a meeting while the phone is locked or another app is open. The notification shows that it is running. */
class MeetingService : Service() {
    private var recorder: MediaRecorder? = null
    private var silence: AudioTrack? = null
    private var heard = false
    private val handler = Handler(Looper.getMainLooper())

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) stopSelf() else if (recorder == null) begin(intent?.getStringExtra(TITLE).orEmpty())
        return START_NOT_STICKY
    }

    private fun begin(title: String) {
        val meeting = MeetingFile(UUID.randomUUID().toString(), title, Instant.now())
        @Suppress("DEPRECATION")
        val next = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(this) else MediaRecorder()
        try {
            val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
            if (Build.VERSION.SDK_INT >= 29) startForeground(1, notification(title), type) else startForeground(1, notification(title))
            next.setAudioSource(MediaRecorder.AudioSource.MIC)
            // This format stays readable when the phone switches off in the middle of a meeting.
            next.setOutputFormat(MediaRecorder.OutputFormat.AAC_ADTS)
            next.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            next.setAudioSamplingRate(44_100)
            next.setAudioEncodingBitRate(64_000)
            next.setMaxDuration(MAX_MINUTES * 60_000)
            next.setOnInfoListener { _, what, _ -> if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_DURATION_REACHED) stopSelf() }
            next.setOutputFile(audio(this, meeting.id).path)
            next.prepare()
            next.start()
        } catch (_: Exception) { // a busy microphone is reported in several different ways
            next.release()
            audio(this, meeting.id).delete()
            _failed.value = true
            return stopSelf()
        }
        save(this, meeting)
        recorder = next
        if (onEmulator) silence = playSilence()
        _state.value = MeetingState(meeting)
        handler.post(watch)
    }

    private val watch = object : Runnable {
        override fun run() {
            val current = recorder ?: return
            val silenced = Build.VERSION.SDK_INT >= 29 && current.activeRecordingConfiguration?.isClientSilenced == true
            if (current.maxAmplitude >= AUDIBLE) heard = true
            _state.value = _state.value?.let { it.copy(silenced = silenced, soundless = !heard && it.file.startedAt.isBefore(Instant.now().minusSeconds(5))) }
            handler.postDelayed(this, 1000)
        }
    }

    override fun onDestroy() {
        handler.removeCallbacks(watch)
        val meeting = _state.value?.file
        recorder?.let {
            runCatching { it.stop() } // fails when nothing was recorded yet
            it.release()
        }
        recorder = null
        silence?.release()
        if (meeting != null) {
            save(this, meeting.copy(seconds = Duration.between(meeting.startedAt, Instant.now()).seconds.toInt().coerceAtLeast(1)))
            _state.value = null
            Jobs.sendRecordings(this)
        }
    }

    private fun notification(title: String): Notification {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CHANNEL, "Meeting recording", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, MeetingService::class.java).setAction(STOP), PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_notification).setContentTitle("Recording ${title.ifEmpty { "the meeting" }}")
            .setContentText("DOIT writes the minutes when you stop.").setContentIntent(open).setOngoing(true).setUsesChronometer(true)
            .addAction(Notification.Action.Builder(null, "Stop", stop).build()).build()
    }

    companion object {
        private val _state = MutableStateFlow<MeetingState?>(null)
        val state: StateFlow<MeetingState?> = _state.asStateFlow()
        private val _failed = MutableStateFlow(false)

        /** True once after the microphone could not be opened. */
        fun takeFailure() = _failed.compareAndSet(expect = true, update = false)
        val failed: StateFlow<Boolean> = _failed.asStateFlow()

        /** Needs the microphone permission, and the app on screen. */
        fun start(context: Context, title: String) {
            context.startForegroundService(Intent(context, MeetingService::class.java).putExtra(TITLE, title.trim().take(200)))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, MeetingService::class.java))
        }

        private fun folder(context: Context) = File(context.filesDir, "meetings").apply { mkdirs() }

        fun audio(context: Context, id: String) = File(folder(context), "$id.aac")

        private fun about(context: Context, id: String) = File(folder(context), "$id.json")

        private fun save(context: Context, meeting: MeetingFile) = about(context, meeting.id).writeText(meeting.toJson())

        /** The description comes last: without it, a half copied file is never sent. */
        fun add(context: Context, meeting: MeetingFile, sound: InputStream) {
            audio(context, meeting.id).outputStream().use(sound::copyTo)
            save(context, meeting)
        }

        /** Finished recordings that the server does not have yet. */
        fun waiting(context: Context): List<MeetingFile> = folder(context).listFiles { f -> f.extension == "json" }.orEmpty()
            .mapNotNull { f -> fromJson<MeetingFile>(f.readText()) }
            .filter { it.id != _state.value?.file?.id }
            .map { m ->
                // The phone switched off while recording: the length comes from the last write.
                if (m.seconds > 0) m else m.copy(seconds = ((audio(context, m.id).lastModified() - m.startedAt.toEpochMilli()) / 1000).toInt().coerceAtLeast(1))
            }.sortedBy { it.startedAt }

        fun forget(context: Context, id: String) {
            audio(context, id).delete()
            about(context, id).delete()
        }
    }
}
