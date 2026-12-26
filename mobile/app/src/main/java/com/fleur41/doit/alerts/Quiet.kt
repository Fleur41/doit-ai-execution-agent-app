package com.fleur41.doit.alerts

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.provider.Settings
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.remaining
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.time.Instant

/** Turns on the phone's Do Not Disturb while a focus session runs, if the user asked for that, and off again afterwards. */
class Quiet(context: Context, private val settings: LocalSettings) {
    private val manager = context.getSystemService(NotificationManager::class.java)
    private val lock = Mutex() // the screens and a notification button can both get here

    /** Android lets the user allow this on a page of its settings, not in a dialog. */
    val allowed get() = manager.isNotificationPolicyAccessGranted

    suspend fun follow(session: FocusSession?, now: Instant = Instant.now()) = lock.withLock {
        val ours = settings.isQuieted()
        if (!allowed) {
            if (ours) settings.setQuieted(false) // Android switched it off together with the permission
            return@withLock
        }
        val running = session != null && session.pausedAt == null && session.remaining(now) > 0
        val wanted = running && settings.quietFocus.first()
        if (wanted && !ours && manager.currentInterruptionFilter == NotificationManager.INTERRUPTION_FILTER_ALL) {
            // Saved first: if DOIT is closed in between, it still knows that it has to switch this off.
            settings.setQuieted(true)
            manager.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_PRIORITY)
        } else if (!wanted && ours) {
            manager.setInterruptionFilter(NotificationManager.INTERRUPTION_FILTER_ALL)
            settings.setQuieted(false)
        }
    }

    companion object {
        val ASK = Intent(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)
    }
}
