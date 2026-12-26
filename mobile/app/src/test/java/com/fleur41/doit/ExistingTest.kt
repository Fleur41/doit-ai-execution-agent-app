package com.fleur41.doit

import android.net.Uri
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.voice.Existing
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.voice.Unusable
import com.fleur41.doit.voice.describe
import com.fleur41.doit.voice.inspect
import com.fleur41.doit.voice.keep
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import java.time.Instant

@RunWith(RobolectricTestRunner::class)
class ExistingTest {
    private val app = ApplicationProvider.getApplicationContext<DoitApp>()
    private val now = Instant.parse("2026-12-26T12:00:00Z")
    private fun about(type: String? = "audio/mpeg", size: Long = 1000, millis: Long = 90_500, written: Long = 0) =
        describe("Team call 3.1.mp3", type, size, millis, written, now)

    @Test
    fun theDayComesFromTheFile() {
        val yesterday = now.minusSeconds(86_400)
        val file = about(written = yesterday.toEpochMilli())
        assertEquals(listOf("Team call 3.1", 90, yesterday.minusSeconds(90), "audio/mpeg"), listOf(file.title, file.seconds, file.startedAt, file.mime))
        assertEquals(now.minusSeconds(90), about().startedAt)
        assertEquals(now.minusSeconds(90), about(written = now.plusSeconds(999).toEpochMilli()).startedAt)
        assertEquals("audio/ogg", about(type = "application/ogg").mime)
    }

    @Test
    fun whatCannotBeUsedIsRefused() {
        val hours = 3 * 3600 * 1000L
        for (bad in listOf<() -> Unit>({ about(type = "video/mp4") }, { about(type = null) }, { about(millis = 0) }, { about(millis = hours) }, { about(size = 200L shl 20) }))
            assertThrows(Unusable::class.java) { bad() }
    }

    @Test
    fun anotherAppCannotPointAtDoitsOwnFiles() {
        for (uri in listOf("file://${app.filesDir}/meetings/a.json", "content://${app.packageName}.files/a"))
            assertThrows(Unusable::class.java) { runBlocking { inspect(app, Uri.parse(uri)) } }
    }

    @Test
    fun aKeptRecordingWaitsToBeSent() = runBlocking {
        val uri = Uri.parse("content://notes/1")
        shadowOf(app.contentResolver).registerInputStream(uri, "sound".byteInputStream())
        val file = about()
        Existing(uri, file).keep(app, " Budget ")
        assertEquals(listOf(file.copy(title = "Budget")), MeetingService.waiting(app))
        assertEquals("sound", MeetingService.audio(app, file.id).readText())
        MeetingService.forget(app, file.id)
        assertTrue(MeetingService.waiting(app).isEmpty())
    }
}
