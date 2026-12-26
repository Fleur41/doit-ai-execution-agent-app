package com.fleur41.doit.voice

import android.content.ContentResolver
import android.content.Context
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException
import java.time.Instant
import java.util.UUID

private const val MAX_BYTES = 120L * 1024 * 1024
private const val MAX_SECONDS = 2 * 3600

/** A recording made elsewhere, such as a voice note or a file from a voice recorder. Nothing is copied or sent yet. */
data class Existing(val uri: Uri, val file: MeetingFile)

/** The message is for the user. */
class Unusable(message: String) : Exception(message)

/** Finds out what was chosen in the file picker or shared from another app. Throws [Unusable]. */
suspend fun inspect(context: Context, uri: Uri): Existing = withContext(Dispatchers.IO) {
    // Another app must not make DOIT read DOIT's own files.
    if (uri.scheme != ContentResolver.SCHEME_CONTENT || uri.authority.orEmpty().startsWith(context.packageName)) throw Unusable("DOIT can't open that file.")
    var name = ""
    var size = 0L
    var written = 0L
    var type: String? = null
    var millis = 0L
    try {
        context.contentResolver.query(uri, null, null, null, null)?.use {
            if (it.moveToFirst()) {
                val number = { column: String -> it.getColumnIndex(column).let { i -> if (i < 0 || it.isNull(i)) 0 else it.getLong(i) } }
                name = it.getColumnIndex(OpenableColumns.DISPLAY_NAME).let { i -> if (i < 0) null else it.getString(i) }.orEmpty()
                size = number(OpenableColumns.SIZE)
                written = number(DocumentsContract.Document.COLUMN_LAST_MODIFIED)
            }
        }
        val reader = MediaMetadataRetriever()
        try {
            reader.setDataSource(context, uri)
            type = reader.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE)
            millis = reader.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0
        } finally {
            reader.release()
        }
    } catch (_: Exception) { // other apps fail in their own ways
        throw Unusable("DOIT can't read that file. Choose an audio recording.")
    }
    describe(name, type, size, millis, written, Instant.now()).let { Existing(uri, it) }
}

/** The file was last written when the recording ended. Words like "tomorrow" count from that day. */
fun describe(name: String, type: String?, size: Long, millis: Long, written: Long, now: Instant): MeetingFile {
    val mime = if (type == "application/ogg") "audio/ogg" else type.orEmpty()
    if (!mime.startsWith("audio/") || millis <= 0) throw Unusable("That is not an audio recording.")
    val seconds = (millis / 1000).toInt().coerceAtLeast(1)
    if (seconds > MAX_SECONDS) throw Unusable("That recording is too long. The limit is two hours.")
    if (size > MAX_BYTES) throw Unusable("That file is too large. The limit is 120 MB.")
    val ended = if (written > 0) minOf(Instant.ofEpochMilli(written), now) else now
    return MeetingFile(UUID.randomUUID().toString(), name.substringBeforeLast('.').take(200), ended.minusSeconds(seconds.toLong()), seconds, mime)
}

/** Copies it into DOIT, from where it is sent like DOIT's own recordings. */
suspend fun Existing.keep(context: Context, title: String) = withContext(Dispatchers.IO) {
    try {
        val audio = context.contentResolver.openInputStream(uri) ?: throw IOException("gone")
        audio.use { MeetingService.add(context, file.copy(title = title.trim().take(200)), it) }
    } catch (_: Exception) {
        MeetingService.forget(context, file.id)
        throw Unusable("DOIT could not copy that file. Check that the phone has space, and try again.")
    }
}
