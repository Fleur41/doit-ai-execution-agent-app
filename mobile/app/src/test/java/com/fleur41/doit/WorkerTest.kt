package com.fleur41.doit

import android.Manifest
import android.app.Notification
import android.app.NotificationManager
import androidx.test.core.app.ApplicationProvider
import androidx.work.CoroutineWorker
import androidx.work.ListenableWorker.Result
import androidx.work.testing.TestListenableWorkerBuilder
import androidx.work.testing.WorkManagerTestInitHelper
import com.fleur41.doit.data.User
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.data.save
import com.fleur41.doit.data.toJson
import com.fleur41.doit.voice.MeetingFile
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.work.CheckWorker
import com.fleur41.doit.work.SAVED_USER
import com.fleur41.doit.work.SendRecordingsWorker
import kotlinx.coroutines.runBlocking
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import java.io.File
import java.time.Instant

@RunWith(RobolectricTestRunner::class)
class WorkerTest {
    private val app = ApplicationProvider.getApplicationContext<DoitApp>()
    private val server = MockWebServer()
    private val start = Instant.now().minusSeconds(3600)
    private var reminders = ""
    private var upload = answer("", 503)

    private suspend fun signedIn() {
        WorkManagerTestInitHelper.initializeTestWorkManager(app)
        shadowOf(app).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = when (request.url.encodedPath.removePrefix("/api/v1/")) {
                "reminders" -> answer("""{"items":[$reminders],"unread":1}""")
                "planner/day" -> answer("""{"day":"2026-12-24","active":null,"proposal":null,"missed":[]}""")
                "tasks/prioritized" -> answer("[]")
                "recordings" -> upload
                else -> answer("", 404)
            }
        }
        server.start()
        app.settings.setServer(server.url("/").toString())
        app.database.snapshots().save(SAVED_USER, fromJson<User>(USER)!!)
    }

    @After
    fun stop() {
        app.database.close()
        server.close()
    }

    private inline fun <reified T : CoroutineWorker> run(): Result = runBlocking { TestListenableWorkerBuilder<T>(app).build().doWork() }

    /** One test, because the settings file is shared by everything that runs in this process. */
    @Test
    fun jobsShowRemindersOnceAndSendRecordingsUntilTheyArrive() = runBlocking {
        assertEquals(Result.success(), run<CheckWorker>()) // nobody is signed in: asks nothing
        signedIn()
        val titles = { shadowOf(app.getSystemService(NotificationManager::class.java)).allNotifications.map { "${it.extras.getCharSequence(Notification.EXTRA_TITLE)}" } }
        app.settings.setAnnouncedUntil(start)
        reminders = """{"id":"r1","kind":"recovery","title":"2 tasks slipped","body":"","task_id":null,"created_at":"${start.plusSeconds(60)}","read_at":null}"""
        assertEquals(Result.success(), run<CheckWorker>())
        assertEquals(listOf("2 tasks slipped"), titles())
        app.alerts.clearReminders()
        run<CheckWorker>()
        assertTrue(titles().isEmpty())

        val meeting = MeetingFile("m1", "Budget", start, 60)
        val audio = MeetingService.audio(app, meeting.id).apply { writeText("sound") }
        File(audio.parentFile, "m1.json").writeText(meeting.toJson())
        assertEquals(Result.retry(), run<SendRecordingsWorker>()) // the server is busy
        upload = answer("""{"error":{"message":"Too short."}}""", 422)
        assertEquals("Too short.", (run<SendRecordingsWorker>() as Result.Failure).outputData.getString("error"))
        assertTrue(audio.exists())
        upload = answer("""{"id":"r","title":"Budget","started_at":"$start","seconds":60,"status":"processing","minutes":"","error":null}""", 201)
        assertEquals(Result.success(), run<SendRecordingsWorker>())
        assertTrue(!audio.exists() && MeetingService.waiting(app).isEmpty())
    }
}
