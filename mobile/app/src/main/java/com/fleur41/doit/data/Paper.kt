package com.fleur41.doit.data

import android.content.ContentResolver
import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.IOException

private const val LARGEST = 20 * 1024 * 1024

/** What DOIT can read, for the phone's file picker. */
val PAPERS = arrayOf(
    "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "text/plain", "text/markdown",
)

/** A document that the user chose or shared. */
class Paper(val name: String, val content: ByteArray)

/** The message is for the user. */
class NoPaper(message: String) : Exception(message)

/** From the file picker or another app. Throws [NoPaper]. */
suspend fun openPaper(context: Context, uri: Uri): Paper = withContext(Dispatchers.IO) {
    // Another app must not make DOIT read DOIT's own files.
    if (uri.scheme != ContentResolver.SCHEME_CONTENT || uri.authority.orEmpty().startsWith(context.packageName)) throw NoPaper("DOIT can't open that file.")
    try {
        val content = (context.contentResolver.openInputStream(uri) ?: throw IOException("gone")).use { file ->
            val start = ByteArray(LARGEST + 1)
            var size = 0
            while (size < start.size) {
                val n = file.read(start, size, start.size - size)
                if (n < 0) break
                size += n
            }
            if (size > LARGEST) throw NoPaper("That document is too large. The limit is 20 MB.")
            start.copyOf(size)
        }
        val name = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
        Paper(name.orEmpty().filterNot(Char::isISOControl).trim().take(200).ifEmpty { "Document" }, content)
    } catch (e: NoPaper) {
        throw e
    } catch (_: Exception) { // other apps fail in their own ways
        throw NoPaper("DOIT can't open that file.")
    } catch (_: OutOfMemoryError) {
        throw NoPaper("That document is too large for this phone.")
    }
}
