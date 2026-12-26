package com.fleur41.doit

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.data.NoPhoto
import com.fleur41.doit.data.cameraTarget
import com.fleur41.doit.data.openPhoto
import com.fleur41.doit.data.takenPhoto
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream
import java.io.File

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class PhotoTest {
    private val app = ApplicationProvider.getApplicationContext<DoitApp>()
    private val uri = Uri.parse("content://gallery/1")

    private fun picture(width: Int, height: Int, format: Bitmap.CompressFormat = Bitmap.CompressFormat.JPEG, color: Int = Color.WHITE) =
        ByteArrayOutputStream().also { Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888).apply { eraseColor(color) }.compress(format, 90, it) }.toByteArray()

    /** What a phone that is held upright writes in front of the picture: "turn this a quarter to the right". */
    private fun sideways(jpeg: ByteArray) = jpeg.copyOf(2) + byteArrayOf(
        -1, 0xE1.toByte(), 0, 34, 0x45, 0x78, 0x69, 0x66, 0, 0, 0x4D, 0x4D, 0, 0x2A, 0, 0, 0, 8, 0, 1, 1, 0x12, 0, 3, 0, 0, 0, 1, 0, 6, 0, 0, 0, 0, 0, 0,
    ) + jpeg.drop(2)

    private fun open(data: ByteArray) = runBlocking {
        shadowOf(app.contentResolver).registerInputStreamSupplier(uri) { data.inputStream() }
        openPhoto(app, uri)
    }

    @Test
    fun aLargePhotoIsMadeSmall() {
        val photo = open(picture(4000, 3000))
        val sent = BitmapFactory.decodeByteArray(photo.jpeg, 0, photo.jpeg.size)
        assertEquals(listOf(2048, 1536), listOf(sent.width, sent.height))
        assertEquals(listOf(300, 200), open(picture(300, 200)).image.let { listOf(it.width, it.height) })
    }

    @Test
    fun aPhotoIsTurnedUprightAndLosesWhatTheCameraAdded() {
        val photo = open(sideways(picture(400, 200)))
        assertEquals(listOf(200, 400), listOf(photo.image.width, photo.image.height))
        assertFalse(photo.jpeg.decodeToString().contains("Exif"))
    }

    @Test
    fun aSeeThroughPictureGetsAWhiteBackground() =
        assertEquals(Color.WHITE, open(picture(10, 10, Bitmap.CompressFormat.PNG, Color.TRANSPARENT)).image.getPixel(5, 5))

    @Test
    fun whatIsNoPhotoIsRefused() {
        assertThrows(NoPhoto::class.java) { open("hello".encodeToByteArray()) }
        for (own in listOf("file://${app.filesDir}/a.jpg", "content://${app.packageName}.photos/photos/photo.jpg"))
            assertThrows(NoPhoto::class.java) { runBlocking { openPhoto(app, Uri.parse(own)) } }
    }

    @Test
    fun theCamerasPictureIsNotKept() {
        cameraTarget(app)
        val file = File(app.cacheDir, "photos/photo.jpg").apply { writeBytes(picture(20, 10)) }
        assertEquals(20, runBlocking { takenPhoto(app) }.image.width)
        assertFalse(file.exists())
    }
}
