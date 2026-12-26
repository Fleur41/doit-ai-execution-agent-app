package com.fleur41.doit.data

import android.content.ContentResolver
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream

private const val LONGEST_SIDE = 2048 // enough for handwriting, and quick to send

/** A small JPEG without what a camera adds, such as the place, and the same picture to show. */
class Photo(val jpeg: ByteArray, val image: Bitmap)

/** The message is for the user. */
class NoPhoto(message: String) : Exception(message)

/** Where the camera app puts its picture. There is only ever one. */
private fun taken(context: Context) = File(context.cacheDir, "photos/photo.jpg")

fun cameraTarget(context: Context): Uri {
    val file = taken(context).apply { parentFile?.mkdirs() }
    return FileProvider.getUriForFile(context, "${context.packageName}.photos", file)
}

/** The camera's picture is deleted as soon as it was read. */
suspend fun takenPhoto(context: Context): Photo = withContext(Dispatchers.IO) {
    val file = taken(context)
    try {
        read { file.inputStream() }
    } finally {
        file.delete()
    }
}

/** From the photo picker or another app. Throws [NoPhoto]. */
suspend fun openPhoto(context: Context, uri: Uri): Photo = withContext(Dispatchers.IO) {
    // Another app must not make DOIT read DOIT's own files.
    if (uri.scheme != ContentResolver.SCHEME_CONTENT || uri.authority.orEmpty().startsWith(context.packageName)) throw NoPhoto("DOIT can't open that file.")
    read { context.contentResolver.openInputStream(uri) ?: throw IOException("gone") }
}

private fun read(open: () -> InputStream): Photo = try {
    val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    open().use { BitmapFactory.decodeStream(it, null, size) }
    val longest = maxOf(size.outWidth, size.outHeight)
    if (longest <= 0) throw NoPhoto("That is not a photo.")
    val rough = BitmapFactory.Options().apply { inSampleSize = Integer.highestOneBit((longest / LONGEST_SIDE).coerceAtLeast(1)) }
    val picture = open().use { BitmapFactory.decodeStream(it, null, rough) } ?: throw NoPhoto("That is not a photo.")
    val turn = runCatching { open().use { ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, 0) } }.getOrDefault(0)
    val upright = upright(picture, turn)
    Photo(ByteArrayOutputStream().also { upright.compress(Bitmap.CompressFormat.JPEG, 85, it) }.toByteArray(), upright)
} catch (e: NoPhoto) {
    throw e
} catch (_: Exception) { // other apps fail in their own ways
    throw NoPhoto("DOIT can't read that photo. Try another one.")
} catch (_: OutOfMemoryError) {
    throw NoPhoto("That photo is too large for this phone.")
}

/** The right way up, at most [LONGEST_SIDE] long, and on white where it was see-through. */
private fun upright(picture: Bitmap, orientation: Int): Bitmap {
    val move = Matrix()
    if (orientation in listOf(2, 5, 7)) move.postScale(-1f, 1f)
    if (orientation == 4) move.postScale(1f, -1f)
    move.postRotate(when (orientation) { 3 -> 180f; 5, 8 -> 270f; 6, 7 -> 90f; else -> 0f })
    val scale = (LONGEST_SIDE / maxOf(picture.width, picture.height).toFloat()).coerceAtMost(1f)
    move.postScale(scale, scale)
    val turned = Bitmap.createBitmap(picture, 0, 0, picture.width, picture.height, move, true)
    if (!turned.hasAlpha()) return turned
    return Bitmap.createBitmap(turned.width, turned.height, Bitmap.Config.ARGB_8888).also {
        Canvas(it).apply { drawColor(Color.WHITE) }.drawBitmap(turned, 0f, 0f, null)
    }
}
