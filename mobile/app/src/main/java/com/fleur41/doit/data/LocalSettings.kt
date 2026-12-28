package com.fleur41.doit.data

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.SharedPreferencesMigration
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.fleur41.doit.BuildConfig
import com.fleur41.doit.ui.Theme
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import java.time.Instant

/** The three files that earlier versions used are moved in here once, so nobody is signed out by the update. */
val Context.localSettings: DataStore<Preferences> by preferencesDataStore("doit", produceMigrations = { context ->
    listOf("doit", "settings", "finished-actions").map { SharedPreferencesMigration(context, it) }
})

data class SavedCookie(val cookie: String, val url: String)

/** Small things this phone remembers. What belongs to the user's account is on the server. */
class LocalSettings(private val store: DataStore<Preferences>) {
    private fun <T> read(value: (Preferences) -> T): Flow<T> = store.data.map(value).distinctUntilChanged()

    private suspend fun <T> set(key: Preferences.Key<T>, value: T?) {
        store.edit { if (value == null) it.remove(key) else it[key] = value }
    }

    val theme = read { saved -> Theme.entries.find { it.name == saved[THEME] } ?: Theme.Dark }
    suspend fun setTheme(theme: Theme) = set(THEME, theme.name)

    val server = read { it[SERVER] ?: BuildConfig.SERVER_URL }
    suspend fun setServer(address: String) {
        val url = address.trim().trimEnd('/')
        set(SERVER, if (url.isEmpty()) null else if ("://" in url) url else "http://$url")
    }

    val cookie = read { saved -> saved[COOKIE]?.let { SavedCookie(it, saved[COOKIE_URL].orEmpty()) } }
    suspend fun setCookie(cookie: SavedCookie?) {
        store.edit {
            if (cookie == null) it.minusAssign(COOKIE) else it[COOKIE] = cookie.cookie
            if (cookie == null) it.minusAssign(COOKIE_URL) else it[COOKIE_URL] = cookie.url
        }
    }

    /** Saved while the browser is open, because Android may close DOIT behind it. Each ticket works once. */
    suspend fun setGoogleTicket(ticket: String) = set(GOOGLE_TICKET, ticket)
    suspend fun takeGoogleTicket(): String? = store.data.first()[GOOGLE_TICKET]?.also { set(GOOGLE_TICKET, null) }

    /** Reminders up to this moment have been shown as notifications. Kept exact: rounded down, the last one would show again. */
    suspend fun announcedUntil(): Instant? = store.data.first()[ANNOUNCED]?.let(Instant::parse)
    suspend fun setAnnouncedUntil(at: Instant) = set(ANNOUNCED, at.toString())

    /** When this phone itself reminded of a task, so that the server's copy of that reminder is not shown as well. */
    suspend fun reminded(): Map<String, Instant> = store.data.first()[REMINDED]?.let { fromJson<Map<String, Instant>>(it) }.orEmpty()
    suspend fun setReminded(task: String, at: Instant) {
        val recent = reminded().filterValues { it > at.minusSeconds(86_400) }
        set(REMINDED, (recent + (task to at)).toJson())
    }

    /** True the first time only. */
    suspend fun firstTimeAskingForNotifications(): Boolean {
        val first = store.data.first()[ASKED] != true
        if (first) set(ASKED, true)
        return first
    }

    /** Whether focus sessions turn on Do Not Disturb. */
    val quietFocus = read { it[QUIET_FOCUS] == true }
    suspend fun setQuietFocus(on: Boolean) = set(QUIET_FOCUS, on)

    /** True while it was DOIT that turned on Do Not Disturb. What the user turned on is never turned off. */
    suspend fun isQuieted() = store.data.first()[QUIETED] == true
    suspend fun setQuieted(on: Boolean) = set(QUIETED, on)

    /** Actions that ran, even if telling the server failed. A second tap must not send a text twice. */
    suspend fun hasFinished(action: String) = store.data.first()[booleanPreferencesKey(action)] == true
    suspend fun setFinished(action: String) = set(booleanPreferencesKey(action), true)

    /** Changes that the server has not seen. Not in the database, which starts empty after some updates of the app. */
    val unsent = read { saved -> saved[UNSENT]?.let { fromJson<List<Change>>(it) }.orEmpty() }
    suspend fun unsentNow(): List<Change> = unsent.first()
    suspend fun changeUnsent(change: (List<Change>) -> List<Change>) {
        store.edit { it[UNSENT] = change(it[UNSENT]?.let { text -> fromJson<List<Change>>(text) }.orEmpty()).toJson() }
    }

    private companion object {
        val UNSENT = stringPreferencesKey("unsent")
        val THEME = stringPreferencesKey("theme")
        val SERVER = stringPreferencesKey("server")
        val COOKIE = stringPreferencesKey("cookie")
        val COOKIE_URL = stringPreferencesKey("cookie_url")
        val GOOGLE_TICKET = stringPreferencesKey("google_ticket")
        val ANNOUNCED = stringPreferencesKey("announced_until")
        val REMINDED = stringPreferencesKey("reminded")
        val QUIET_FOCUS = booleanPreferencesKey("quiet_focus")
        val QUIETED = booleanPreferencesKey("quieted")
        val ASKED = booleanPreferencesKey("asked_for_notifications")
    }
}
