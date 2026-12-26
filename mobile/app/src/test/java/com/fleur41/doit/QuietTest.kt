package com.fleur41.doit

import android.app.Application
import android.app.NotificationManager
import android.app.NotificationManager.INTERRUPTION_FILTER_ALL
import android.app.NotificationManager.INTERRUPTION_FILTER_NONE
import android.app.NotificationManager.INTERRUPTION_FILTER_PRIORITY
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.alerts.Quiet
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.LocalSettings
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.time.Instant

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class)
class QuietTest {
    @get:Rule val folder = TemporaryFolder()
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val manager = context.getSystemService(NotificationManager::class.java)
    private val now = Instant.parse("2026-12-26T11:00:00Z")
    private lateinit var settings: LocalSettings
    private lateinit var quiet: Quiet

    private fun session(paused: Instant? = null) = FocusSession("s", null, null, 25, 5, now.minusSeconds(600), paused, 0.0, emptyList(), "active", 0)
    private val filter get() = manager.currentInterruptionFilter

    @Before
    fun start() = runBlocking {
        settings = LocalSettings(PreferenceDataStoreFactory.create { folder.root.resolve("test.preferences_pb") })
        quiet = Quiet(context, settings)
        shadowOf(manager).setNotificationPolicyAccessGranted(true)
        manager.setInterruptionFilter(INTERRUPTION_FILTER_ALL)
        settings.setQuietFocus(true)
    }

    @Test
    fun thePhoneIsQuietOnlyWhileTheTimerRuns() = runBlocking {
        quiet.follow(session(), now)
        assertEquals(INTERRUPTION_FILTER_PRIORITY, filter)
        quiet.follow(session(paused = now), now)
        assertEquals(INTERRUPTION_FILTER_ALL, filter)
        quiet.follow(session(), now)
        assertEquals(INTERRUPTION_FILTER_PRIORITY, filter)
        Quiet(context, settings).follow(session(), now.plusSeconds(900)) // time is up, after DOIT was closed
        assertEquals(INTERRUPTION_FILTER_ALL, filter)
    }

    @Test
    fun whatTheUserTurnedOnStaysOn() = runBlocking {
        manager.setInterruptionFilter(INTERRUPTION_FILTER_NONE)
        quiet.follow(session(), now)
        quiet.follow(null, now)
        assertEquals(INTERRUPTION_FILTER_NONE, filter)
    }

    @Test
    fun nothingHappensUnlessItIsWantedAndAllowed() = runBlocking {
        settings.setQuietFocus(false)
        quiet.follow(session(), now)
        assertEquals(INTERRUPTION_FILTER_ALL, filter)
        settings.setQuietFocus(true)
        shadowOf(manager).setNotificationPolicyAccessGranted(false)
        quiet.follow(session(), now)
        assertEquals(INTERRUPTION_FILTER_ALL, filter)
    }
}
