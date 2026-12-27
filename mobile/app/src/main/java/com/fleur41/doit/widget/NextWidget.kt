package com.fleur41.doit.widget

import android.app.Activity
import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.RemoteViews
import com.fleur41.doit.DoitApp
import com.fleur41.doit.MainActivity
import com.fleur41.doit.R
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.User
import com.fleur41.doit.data.load
import com.fleur41.doit.data.suggest
import com.fleur41.doit.doit
import com.fleur41.doit.work.SAVED_NEXT
import com.fleur41.doit.work.SAVED_TODAY
import com.fleur41.doit.work.SAVED_USER
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneId

/** What the widget says. Without a task there is nothing to tick off. */
data class Glance(val title: String, val detail: String, val taskId: String? = null, val screen: String = "home")

/** Works only with what is saved on the phone, so that it can be drawn at any time. */
fun glance(user: User?, day: PlanDay?, next: Task?, now: Instant): Glance {
    if (user == null) return Glance("Welcome to DOIT", "Tap to sign in.")
    val zone = ZoneId.of(user.preferences.timezone)
    // Yesterday's plan would mislead.
    if (day == null || day.day != now.atZone(zone).toLocalDate()) return Glance("Your day", "Tap to see what comes first.")
    suggest(day, next, emptyList(), user.preferences.focusMinutes, now, zone)?.let { return Glance(it.title, it.why, it.taskId) }
    return when {
        day.proposal != null -> Glance("Your plan is ready", "Tap to look at it.", screen = "planner")
        day.missed.isNotEmpty() -> Glance("Some tasks slipped", "Tap to find them a new time.", screen = "planner")
        else -> Glance("Nothing left for now", "Tap the microphone to add something.")
    }
}

/** The next task on the home screen, with a tick and a microphone. */
class NextWidget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        val pending = goAsync()
        CoroutineScope(Dispatchers.Default).launch {
            try {
                draw(context.doit)
            } finally {
                pending.finish()
            }
        }
    }

    companion object {
        /** Every widget on the home screen, from what is saved. */
        suspend fun draw(app: DoitApp) {
            if (ids(app).isEmpty()) return
            val saved = app.database.snapshots()
            show(app, glance(saved.load<User>(SAVED_USER), saved.load<PlanDay>(SAVED_TODAY), saved.load<Task>(SAVED_NEXT), Instant.now()))
        }

        fun show(context: Context, what: Glance) {
            val views = RemoteViews(context.packageName, R.layout.widget)
            views.setTextViewText(R.id.title, what.title)
            views.setTextViewText(R.id.detail, what.detail)
            views.setViewVisibility(R.id.tick, if (what.taskId == null) View.GONE else View.VISIBLE)
            what.taskId?.let {
                views.setContentDescription(R.id.tick, "Complete ${what.title}")
                views.setOnClickPendingIntent(R.id.tick, context.doit.alerts.completes(it))
            }
            views.setOnClickPendingIntent(R.id.words, context.doit.alerts.opens(what.screen))
            views.setOnClickPendingIntent(R.id.talk, PendingIntent.getActivity(context, 0, Intent(context, Talk::class.java), PendingIntent.FLAG_IMMUTABLE))
            for (id in ids(context)) AppWidgetManager.getInstance(context).updateAppWidget(id, views)
        }

        fun canAdd(context: Context) = AppWidgetManager.getInstance(context).isRequestPinAppWidgetSupported && ids(context).isEmpty()

        /** Android asks the user where to put it. */
        fun add(context: Context) = AppWidgetManager.getInstance(context).requestPinAppWidget(ComponentName(context, NextWidget::class.java), null, null)

        private fun ids(context: Context) = AppWidgetManager.getInstance(context).getAppWidgetIds(ComponentName(context, NextWidget::class.java))
    }
}

/** Opens the assistant with the microphone on. */
class Talk : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        doit.talk.value = true
        startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        finish()
    }
}
