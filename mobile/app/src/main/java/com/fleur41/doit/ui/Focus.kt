package com.fleur41.doit.ui

import android.content.ActivityNotFoundException
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.RestartAlt
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.LifecycleResumeEffect
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.alerts.Quiet
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.ROUND
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.remaining
import com.fleur41.doit.data.sessionDots
import com.fleur41.doit.data.timer
import java.time.Duration
import java.time.Instant

private val REASONS = listOf("Phone", "Someone needed me", "Wandering mind", "Something urgent")
private val Digits = TextStyle(fontFeatureSettings = "tnum")

@Composable
fun Focus(app: AppModel, user: User, work: Work, busy: Boolean, onBack: () -> Unit) {
    val rest by app.resting.collectAsState()
    val session = work.focus
    val done = work.week?.today?.focusSessions ?: 0
    LaunchedEffect(session == null) { if (session == null) app.loadFocusHistory() } // it may have ended elsewhere, with a break
    Page(if (session != null) "Focus timer" else if (rest != null) "Break" else "Focus", onBack) {
        when {
            session != null -> Running(app, session, user.preferences.autoRounds, work.open?.find { it.id == session.taskId }, done, busy)
            rest != null -> Break(app, rest!!, user.preferences.autoRounds, done)
            work.today == null -> LoadingOr(work.error, app::reload)
            else -> Setup(app, user, work, done, busy)
        }
    }
}

@Composable
private fun Centered(content: @Composable () -> Unit) =
    Column(Modifier.fillMaxWidth().padding(top = 12.dp), Arrangement.spacedBy(22.dp), Alignment.CenterHorizontally) { content() }

@Composable
private fun Running(app: AppModel, s: FocusSession, auto: Boolean, task: Task?, done: Int, busy: Boolean) = Centered {
    val left = s.remaining(rememberNow(500))
    val paused = s.pausedAt != null
    val over = left <= 0
    val haptics = LocalHapticFeedback.current
    val view = LocalView.current
    LaunchedEffect(over) { if (over) haptics.performHapticFeedback(HapticFeedbackType.LongPress) }
    DisposableEffect(Unit) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
    fun act(action: String, vararg fields: Pair<String, Any?>) = app.change({ changeFocus(s.id, action, body(*fields)) })
    // Nothing is left to do on a finished task, so the next session is without it.
    fun finish(vararg fields: Pair<String, Any?>) = app.change({ changeFocus(s.id, "finish", body(*fields)) }) { ended ->
        app.resting.value = ended.takeIf { it.breakEnd != null }?.let { if (fields.any { f -> f.first == "complete_task" }) it.copy(taskId = null) else it }
    }
    var automatic by remember(s.id, s.startedAt) { mutableStateOf(false) }
    LaunchedEffect(over, busy, automatic) {
        if (!auto || !over || busy || automatic) return@LaunchedEffect
        automatic = true // once only: without a connection, the buttons are still there
        finish()
    }

    Title(s.taskTitle ?: "Focus session", size = 24, align = TextAlign.Center)
    Ring(280.dp, (1 - left / (s.plannedMinutes * 60)).toFloat(), 14.dp) {
        Txt(timer(left), size = 58, weight = FontWeight.Bold, style = Digits)
        Txt(if (over) "Time's up" else if (paused) "Paused" else "of ${duration(s.plannedMinutes)}", color = Palette.Lilac)
    }
    Sessions(done, "Session ${done + 1} today" + if (s.breakMinutes > 0) ", then a ${duration(s.breakMinutes)} break" else "", running = true)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (!over) Btn(if (paused) "Resume" else "Pause", { act(if (paused) "resume" else "pause") }, kind = Kind.Soft, icon = if (paused) Icons.Rounded.PlayArrow else Icons.Rounded.Pause, enabled = !busy)
        if (!over) Btn("Start over", { act("restart") }, kind = Kind.Soft, icon = Icons.Rounded.RestartAlt, enabled = !busy)
        if (s.taskId != null) Btn("Task finished", { finish("complete_task" to true) }, icon = Icons.Rounded.Check, enabled = !busy)
        if (over || s.taskId == null) Btn(if (s.taskId != null) "Not finished yet" else "End session", { finish() }, kind = if (s.taskId != null) Kind.Soft else Kind.Primary, enabled = !busy)
    }
    if (task != null && task.steps.isNotEmpty()) CurrentTask(app, task, busy)
    if (!over) {
        val count = s.interruptions.size
        Txt("Interrupted? Note it and carry on." + if (count > 0) " $count so far." else "", size = 14, color = Palette.Muted, align = TextAlign.Center)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (reason in REASONS) Btn(reason, { act("interruptions", "reason" to reason) }, kind = Kind.Soft, small = true, enabled = !busy)
        }
        Btn("Stop early", { finish("abandon" to true) }, kind = Kind.Ghost, small = true, enabled = !busy)
    }
}

/** The steps of the task being worked on, so they can be ticked off without leaving the timer. */
@Composable
private fun CurrentTask(app: AppModel, t: Task, busy: Boolean) = Panel {
    val ready = t.steps.count { it.isDone }
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        Txt("Steps", weight = FontWeight.Bold)
        Txt("$ready of ${t.steps.size} done", size = 13, color = Palette.Lilac)
    }
    StepsBar(ready / t.steps.size.toFloat())
    Column {
        for (step in t.steps) Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(step.isDone, !busy, Role.Checkbox) { app.save(Change.tick(t.id, step.id, it)) },
            Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
        ) {
            Checkbox(step.isDone, null, enabled = !busy, colors = CheckboxDefaults.colors(checkedColor = Palette.Violet, uncheckedColor = Palette.Muted, checkmarkColor = Palette.OnAccent))
            Txt(step.title, Modifier.weight(1f), 14, color = if (step.isDone) Palette.Muted else Palette.Text)
        }
    }
}

/** Android has no dialog for this permission, so the user is sent to the page where it is given. */
@Composable
private fun QuietChoice(app: AppModel) = Panel {
    val on by app.settings.quietFocus.collectAsState(false)
    var allowed by remember { mutableStateOf(app.quiet.allowed) }
    LifecycleResumeEffect(Unit) {
        allowed = app.quiet.allowed
        onPauseOrDispose {}
    }
    val context = LocalContext.current
    Toggle("Do Not Disturb while I focus", on, app::useQuietFocus)
    if (on && !allowed) {
        Txt("Android asks you to allow this once: find DOIT in the list and turn it on.", size = 13, color = Palette.Muted)
        Btn("Open the list", {
            try {
                context.startActivity(Quiet.ASK)
            } catch (_: ActivityNotFoundException) {
                app.notify("This phone doesn't let apps use Do Not Disturb.")
            }
        }, Modifier.fillMaxWidth(), Kind.Soft, small = true)
    } else if (on) Txt("It goes off again when you pause or finish.", size = 13, color = Palette.Muted)
}

private fun finished(count: Int) = if (count == 0) "No sessions finished yet today" else if (count == 1) "1 session finished today" else "$count sessions finished today"

/** One dot for each session of the day, in rounds of four. */
@Composable
private fun Sessions(done: Int, label: String, running: Boolean = false) = Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(10.dp), Alignment.CenterHorizontally) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), verticalArrangement = Arrangement.spacedBy(8.dp), maxItemsInEachRow = ROUND * 2) {
        repeat(sessionDots(done)) {
            val current = running && it == done
            Box(Modifier.size(if (current) 22.dp else 8.dp, 8.dp).background(if (it < done) Palette.Violet else if (current) Palette.Pink else Palette.Raised, CircleShape))
        }
    }
    Txt(label, size = 13, color = Palette.Muted, align = TextAlign.Center)
}

private const val AWAY = 600 // seconds after a break in which nobody came back, so no session starts by itself

@Composable
private fun Break(app: AppModel, after: FocusSession, auto: Boolean, done: Int) = Centered {
    val left = Duration.between(rememberNow(500), after.breakEnd ?: Instant.now()).toMillis() / 1000.0
    val haptics = LocalHapticFeedback.current
    LaunchedEffect(after.id, left <= 0) {
        if (left > 0) return@LaunchedEffect
        app.endBreak(leave = false)
        if (left < -AWAY) return@LaunchedEffect
        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
        if (auto) app.startFocus(after.taskId, after.plannedMinutes)
    }
    Title(if (left > 0) "Take a break" else "Break's over", size = 26)
    Txt(timer(left), size = 64, weight = FontWeight.Bold, style = Digits)
    Sessions(done, finished(done))
    Txt("Stand up, look away from the screen, drink some water.", color = Palette.Muted, align = TextAlign.Center)
    Btn(if (left > 0) "Skip break" else "Start the next one", { app.endBreak() })
}

@Composable
private fun Setup(app: AppModel, user: User, work: Work, done: Int, busy: Boolean) {
    var task by rememberSaveable { mutableStateOf<String?>(null) }
    var minutes by rememberSaveable { mutableIntStateOf(user.preferences.focusMinutes) }
    val usual = if (done % ROUND == ROUND - 1) user.preferences.longBreakMinutes else user.preferences.breakMinutes
    var chosen by rememberSaveable { mutableStateOf<Int?>(null) }
    Box(Modifier.fillMaxWidth(), Alignment.Center) {
        Ring(240.dp, 1f, 12.dp) {
            Txt(timer(minutes * 60.0), size = 50, weight = FontWeight.Bold, style = Digits)
            Txt("One task, one timer", color = Palette.Lilac)
        }
    }
    Sessions(done, finished(done))
    Labelled("Length") { Choice((listOf(15, 25, 50, 90) + user.preferences.focusMinutes).distinct().sorted().map { it to "$it min" }, minutes) { minutes = it } }
    Labelled("Break after it") {
        Choice((listOf(0, 5, 10, 15) + usual).distinct().sorted().map { it to if (it == 0) "None" else "$it min" }, chosen ?: usual) { chosen = it }
        if (done % ROUND == ROUND - 1) Txt("This completes a round of $ROUND, so the break is longer.", size = 13, color = Palette.Muted)
    }
    Labelled("Task") { Choice(listOf<Pair<String?, String>>(null to "No specific task") + work.open.orEmpty().take(8).map { it.id to it.title }, task) { task = it } }
    Panel {
        Toggle("Start breaks and the next session by themselves", user.preferences.autoRounds) { app.savePreferences(user.preferences.copy(autoRounds = it).fields()) }
        if (user.preferences.autoRounds) Txt("This works while the timer is on the screen.", size = 13, color = Palette.Muted)
    }
    QuietChoice(app)
    Btn("Start focusing", { app.startFocus(task, minutes, chosen) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.PlayArrow, working = busy)
    val history by app.focusHistory.collectAsState()
    Panel {
        Txt("This week", weight = FontWeight.Bold)
        work.week?.let {
            val sessions = if (it.focusSessions == 1) "session" else "sessions"
            val interruptions = if (it.interruptions == 1) "interruption" else "interruptions"
            Txt("${duration(it.focusMinutes)} across ${it.focusSessions} finished $sessions, ${it.interruptions} $interruptions" + if (it.breakMinutes > 0) ", ${duration(it.breakMinutes)} of breaks" else "", size = 14, color = Palette.Muted)
        }
        for (s in history.orEmpty()) Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Txt(s.taskTitle ?: "Focus session", size = 14, weight = FontWeight.SemiBold)
                Txt(dueLabel(s.startedAt, app.zone(user)) + if (s.status == "abandoned") " · stopped early" else "", size = 13, color = Palette.Muted)
            }
            Txt(duration(s.focusedSeconds / 60.0), size = 14)
        }
        if (history?.isEmpty() == true) Txt("Your sessions will be listed here.", size = 14, color = Palette.Muted)
    }
}
