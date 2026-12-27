package com.fleur41.doit.data

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.annotation.RequiresApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.ByteArrayOutputStream
import java.io.IOException

const val TEXT_FILE = "text/plain"
const val ZIP_FILE = "application/zip"
private val FOLDER = "${Environment.DIRECTORY_DOWNLOADS}/DOIT"

/** "Budget: Q1/Q2" becomes "Budget Q1 Q2.txt", which every kind of storage accepts. */
fun fileName(title: String): String =
    title.replace(Regex("[\\\\/:*?\"<>|\\p{Cntrl}]+"), " ").replace(Regex("\\s+"), " ").trim(' ', '.').take(80).trim().ifEmpty { "DOIT" } + ".txt"

/**
 * Saves a file in Downloads/DOIT, where other apps can open it, and returns the name it got. Scoped storage lets an app add its
 * own files there without a permission. Before Android 10 the user picks the place instead, see [write].
 */
@RequiresApi(Build.VERSION_CODES.Q)
suspend fun saveToDownloads(context: Context, name: String, type: String, content: ByteArray): String = withContext(Dispatchers.IO) {
    val resolver = context.contentResolver
    val about = ContentValues().apply {
        put(MediaStore.Downloads.DISPLAY_NAME, name)
        put(MediaStore.Downloads.MIME_TYPE, type)
        put(MediaStore.Downloads.RELATIVE_PATH, FOLDER)
        put(MediaStore.Downloads.IS_PENDING, 1) // hidden until it is complete
    }
    val file = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, about) ?: throw IOException("no storage")
    try {
        write(context, file, content)
        resolver.update(file, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
    } catch (e: IOException) {
        resolver.delete(file, null, null)
        throw e
    }
    // Android adds a number when the name is taken.
    resolver.query(file, arrayOf(MediaStore.Downloads.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null } ?: name
}

suspend fun write(context: Context, file: Uri, content: ByteArray) = withContext(Dispatchers.IO) {
    (context.contentResolver.openOutputStream(file, "wt") ?: throw IOException("no storage")).use { it.write(content) }
}

private const val LARGEST_BACKUP = 60 * 1024 * 1024

/** A backup that the user chose, ready to be sent. */
suspend fun openBackup(context: Context, uri: Uri): MultipartBody.Part = withContext(Dispatchers.IO) {
    val content = (context.contentResolver.openInputStream(uri) ?: throw IOException("gone")).use { file ->
        val out = ByteArrayOutputStream()
        val part = ByteArray(64 * 1024)
        while (true) {
            val n = file.read(part)
            if (n < 0) break
            out.write(part, 0, n)
            if (out.size() > LARGEST_BACKUP) throw IOException("too large")
        }
        out.toByteArray()
    }
    MultipartBody.Part.createFormData("backup", "backup.zip", content.toRequestBody(ZIP_FILE.toMediaType()))
}
