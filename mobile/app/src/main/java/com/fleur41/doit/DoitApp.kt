package com.fleur41.doit

import android.app.Application
import android.content.Context
import androidx.room.Room
import com.fleur41.doit.alerts.Alerts
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.DoitDatabase
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.TaskStore
import com.fleur41.doit.data.localSettings
import com.fleur41.doit.work.Jobs
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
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
    val alerts by lazy { Alerts(this) }

    /** Something changed outside the screens, for example through a notification button. */
    val changed = MutableSharedFlow<Unit>(extraBufferCapacity = 1, onBufferOverflow = BufferOverflow.DROP_OLDEST)

    /** Leaves nothing of the last account on the phone, except recordings that were never sent. */
    suspend fun forgetAccount() {
        Jobs.stop(this)
        alerts.clear()
        tasks.forget()
        withContext(Dispatchers.IO) { database.clearAllTables() }
    }
}

val Context.doit get() = applicationContext as DoitApp
