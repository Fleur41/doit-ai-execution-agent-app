package com.fleur41.doit

import android.app.Application
import android.content.Context
import androidx.room.Room
import com.fleur41.doit.alerts.Alerts
import com.fleur41.doit.alerts.Quiet
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.DoitDatabase
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.Outbox
import com.fleur41.doit.data.TaskStore
import com.fleur41.doit.data.localSettings
import com.fleur41.doit.widget.NextWidget
import com.fleur41.doit.work.Jobs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.withContext

/** What the screens, the background jobs and the notification buttons share. Each part is made when it is first needed. */
class DoitApp : Application() {
    val settings by lazy { LocalSettings(localSettings) }
    val api by lazy { Api(settings) }
    val database by lazy {
        // Everything in it can be loaded again, so a new version of the app may simply start with an empty one.
        Room.databaseBuilder(this, DoitDatabase::class.java, "doit.db").fallbackToDestructiveMigration(dropAllTables = true).build()
    }
    val tasks by lazy { TaskStore(api, database.tasks()) }
    val outbox by lazy { Outbox(api, settings, database.tasks(), database.snapshots(), alerts::failed) }
    val alerts by lazy { Alerts(this) }
    val quiet by lazy { Quiet(this, settings) }

    /** Whatever changes the focus session ends up here, so that the notification and Do Not Disturb follow it. */
    suspend fun focusChanged(session: FocusSession?) {
        alerts.focus(session)
        quiet.follow(session)
    }

    suspend fun timeUp(session: String, task: String?) {
        quiet.follow(null) // first, or this notification would be silenced too
        alerts.timeUp(session, task)
    }

    /** The widget's microphone was tapped. True until the assistant listens. */
    val talk = MutableStateFlow(false)

    /** Something changed outside the screens, for example through a notification button. */
    val changed = MutableSharedFlow<Unit>(extraBufferCapacity = 1, onBufferOverflow = BufferOverflow.DROP_OLDEST)

    /** Leaves nothing of the last account on the phone, except recordings that were never sent. */
    suspend fun forgetAccount() {
        Jobs.stop(this)
        alerts.clear()
        quiet.follow(null)
        tasks.forget()
        withContext(Dispatchers.IO) { database.clearAllTables() }
        talk.value = false
        NextWidget.draw(this)
    }
}

val Context.doit get() = applicationContext as DoitApp
