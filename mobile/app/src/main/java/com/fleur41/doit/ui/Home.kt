package com.fleur41.doit.ui

import com.fleur41.doit.data.Reminder
import com.fleur41.doit.data.at
import com.fleur41.doit.data.body
import com.fleur41.doit.data.Commitment
import java.time.ZoneId
import java.time.Instant
import java.time.LocalDate
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.VolumeOff
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.EventBusy
import androidx.compose.material.icons.rounded.LocalFireDepartment
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.Notifications
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Timer
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.data.Deadlines
import com.fleur41.doit.data.Suggestion
import com.fleur41.doit.data.deadlines
import com.fleur41.doit.data.User
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.remaining
import com.fleur41.doit.data.show
import com.fleur41.doit.data.suggest
import com.fleur41.doit.data.timer

@Composable
fun Home(app: AppModel, user: User, work: Work, busy: Boolean, open: (String) -> Unit) = Page(tabs = true) {
    val zone = app.zone(user)
    val now = rememberNow(1000)
    val local = now.atZone(zone)
    var reminders by remember { mutableStateOf(false) }
    var capturing by remember { mutableStateOf(false) }
    val speaking by app.speaker.speaking.collectAsState()
    val briefing by app.briefing.collectAsState()

    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(
            Modifier.size(48.dp).clip(CircleShape).background(Palette.Accent).clickable(role = Role.Button) { open("settings") }
                .semantics { contentDescription = "Settings" },
            Alignment.Center,
        ) { Txt(user.fullName.trim().take(1).uppercase(), weight = FontWeight.Bold, size = 18, color = Palette.OnAccent) }
        Column(Modifier.weight(1f)) {
            val greeting = when (local.hour) { in 0..4 -> "Still up"; in 5..11 -> "Good morning"; in 12..17 -> "Good afternoon"; else -> "Good evening" }
            Txt(greeting, size = 13, color = Palette.Muted)
            Txt(user.fullName, size = 16, weight = FontWeight.Bold)
        }
        IconBtn(Icons.Rounded.Search, "Search") { open("search") }
        val unread = work.reminders?.unread ?: 0
        Box {
            IconBtn(Icons.Rounded.Notifications, if (unread > 0) "Reminders, $unread unread" else "Reminders") { reminders = true }
            if (unread > 0) Box(Modifier.align(Alignment.TopEnd).padding(4.dp).size(9.dp).background(Palette.Red, CircleShape))
        }
    }

    if (work.error != null && work.savedAt != null) Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Palette.Orange.copy(alpha = 0.13f)).padding(start = 16.dp, end = 6.dp, top = 6.dp, bottom = 6.dp),
        Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
    ) {
        Icon(Icons.Rounded.CloudOff, null, Modifier.size(20.dp), Palette.Orange)
        Txt("DOIT can't be reached. Saved ${dueLabel(work.savedAt, zone, now)}.", Modifier.weight(1f), size = 13)
        Btn("Try again", app::reload, kind = Kind.Ghost, small = true)
    }
    Unsent(app)

    androidx.compose.material3.Text(
        buildAnnotatedString {
            append("What do you ")
            withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append("need help with today?") }
        },
        Modifier.semantics { heading() }, fontFamily = Jakarta, fontSize = 30.sp, lineHeight = 38.sp,
    )
    Row(
        Modifier.fillMaxWidth().clip(CircleShape).background(Palette.Card).border(1.dp, Palette.Line, CircleShape)
            .clickable(role = Role.Button) { open("assistant") }.heightIn(min = 56.dp).padding(horizontal = 18.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Icon(Icons.Rounded.Mic, null, tint = Palette.Pink)
        Txt("Say or type your goals…", color = Palette.Muted)
    }

    val today = work.week?.today
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(Brush.linearGradient(Palette.Hero)).padding(20.dp),
        Arrangement.spacedBy(20.dp), Alignment.CenterVertically,
    ) {
        Ring(116.dp, (today?.completionRate ?: 0.0).toFloat()) {
            val count = if (today == null) "–" else "${today.tasksCompleted}/${today.tasksPlanned}"
            Txt(count, size = if (count.length > 5) 19 else 26, weight = FontWeight.Bold)
        }
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Txt(local.toLocalDate().show("EEE, d MMM"), size = 13, color = Palette.Lilac)
            Txt("Done today", size = 20, weight = FontWeight.Bold)
            Txt(
                if (today == null || today.tasksPlanned == 0) "Nothing planned yet." else "${(today.tasksPlanned - today.tasksCompleted).coerceAtLeast(0)} left in the plan.",
                size = 13, color = Palette.Muted,
            )
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Stat(Icons.Rounded.CheckCircle, Palette.Green, "${work.week?.tasksCompleted ?: "–"}", "Done this week")
        Stat(Icons.Rounded.Timer, Palette.Blue, duration(work.week?.focusMinutes ?: 0.0), "Focused")
        Stat(Icons.Rounded.LocalFireDepartment, Palette.Orange, "${work.week?.streakDays ?: "–"}", "Day streak")
    }
    work.focus?.let { session ->
        Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(Palette.Accent).clickable(role = Role.Button) { open("focus") }.padding(16.dp),
            Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
        ) {
            Icon(Icons.Rounded.Timer, null, tint = Palette.OnAccent)
            Txt(session.taskTitle ?: "Focus session", Modifier.weight(1f), weight = FontWeight.SemiBold, color = Palette.OnAccent)
            Txt(timer(session.remaining(now)), size = 20, weight = FontWeight.Bold, color = Palette.OnAccent)
        }
    }
    val suggestion = if (work.focus != null || work.error != null) null else suggest(work.today, work.next, work.week?.hours.orEmpty(), user.preferences.focusMinutes, now, zone)
    suggestion?.let { SuggestionCard(app, it, busy) { open("focus") } }
    deadlines(work.open.orEmpty(), suggestion?.taskId, now, zone)?.let { DeadlineAlert(it) { open("tasks") } }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Quick(Icons.Rounded.Timer, Palette.Lilac, "Focus") { open("focus") }
        Quick(Icons.Rounded.CalendarMonth, Palette.Blue, "Plan") { open("planner") }
        if (speaking) Quick(Icons.AutoMirrored.Rounded.VolumeOff, Palette.Orange, "Stop", app.speaker::stop)
        else Quick(Icons.AutoMirrored.Rounded.VolumeUp, Palette.Orange, "Update", app::tellMeHowIAmDoing)
        Quick(Icons.Rounded.Add, Palette.Green, "Capture") { capturing = true }
    }
    briefing?.let { Txt(it.text, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = Palette.Muted) }

    Meetings(app, zone, now)
    RecordEntry { open("meetings") }
    val plan = work.today
    if (plan != null && plan.proposal == null) RecoveryCard(app, plan.missed, busy) { app.openDay(it); open("planner") }
    Title("Today's plan", size = 20)
    when {
        plan == null -> LoadingOr(work.error, app::reload)
        plan.active == null && plan.proposal == null -> Panel {
            val count = work.open?.size ?: 0
            Txt("Your day is open", weight = FontWeight.SemiBold)
            Txt(if (count > 0) "You have $count open ${if (count == 1) "task" else "tasks"} to fit in." else "Tell DOIT what's on your mind and it will build a plan.", color = Palette.Muted)
            Btn(if (count > 0) "Plan my tasks" else "Talk to DOIT", { open(if (count > 0) "planner" else "assistant") }, Modifier.fillMaxWidth())
        }
        else -> {
            plan.proposal?.let { ProposalCard(app, it, zone, busy) }
            plan.active?.let { LivePlan(app, it, zone) { open("focus") } }
        }
    }

    ProjectStrip(work.projects, open)

    if (work.owed.isNotEmpty()) {
        Title("Waiting for others", size = 20)
        for (c in work.owed) WaitingFor(app, c, zone, now, busy) { open("assistant") }
    }

    if (capturing) Capture(app, { capturing = false }, open)
    if (reminders) Sheet("Reminders", {
        reminders = false
        app.readReminders()
    }) {
        val items = work.reminders?.items.orEmpty()
        if (items.isEmpty()) Txt("Nothing yet. Reminders about your plan appear here.", color = Palette.Muted)
        LazyColumn(verticalArrangement = Arrangement.spacedBy(16.dp)) {
            items(items, { it.id }) { r ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.padding(top = 7.dp).size(8.dp).background(if (r.readAt == null) Palette.Pink else Palette.Line, CircleShape))
                    Column(Modifier.weight(1f)) {
                        Txt(r.title, weight = FontWeight.SemiBold)
                        Txt(r.body, size = 14, color = Palette.Muted)
                        Txt(dueLabel(r.createdAt, zone, now), size = 12, color = Palette.Muted)
                        ReminderActions(app, r, zone, busy)
                    }
                }
            }
        }
    }
}

/** Hides a reminder until later, or for good. */
@Composable
private fun ReminderActions(app: AppModel, r: Reminder, zone: ZoneId, busy: Boolean) = FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), itemVerticalAlignment = Alignment.CenterVertically) {
    val later = listOf<Pair<String, () -> Instant>>(
        "10 min" to { Instant.now().plusSeconds(600) }, "1 hour" to { Instant.now().plusSeconds(3600) },
        "Tomorrow" to { LocalDate.now(zone).plusDays(1).at("09:00", zone) },
    )
    for ((label, until) in later) Btn(label, { app.snooze(r, until()) }, Modifier.semantics { contentDescription = "Remind me again: $label, ${r.title}" }, Kind.Soft, enabled = !busy, small = true)
    Btn("Remove", { app.remove(r) }, Modifier.semantics { contentDescription = "Remove ${r.title}" }, Kind.Ghost, enabled = !busy, small = true)
}

@Composable
private fun SuggestionCard(app: AppModel, s: Suggestion, busy: Boolean, openFocus: () -> Unit) = Panel(line = Palette.Violet) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Rounded.AutoAwesome, null, Modifier.size(18.dp), Palette.Lilac)
        Txt("DOIT suggests", size = 13, weight = FontWeight.SemiBold, color = Palette.Lilac)
    }
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Txt(s.title, size = 18, weight = FontWeight.Bold)
        Txt(s.why, size = 13, color = Palette.Muted)
    }
    Btn("Focus for ${duration(s.minutes)}", { app.startFocus(s.taskId, s.minutes, then = openFocus) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.PlayArrow, enabled = !busy)
}

@Composable
private fun DeadlineAlert(d: Deadlines, onClick: () -> Unit) {
    val tint = if (d.late) Palette.Red else Palette.Orange
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(tint.copy(alpha = 0.12f)).clickable(onClickLabel = "Open tasks", role = Role.Button, onClick = onClick).padding(16.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Icon(Icons.Rounded.EventBusy, null, tint = tint)
        Column(Modifier.weight(1f)) {
            Txt(d.title, weight = FontWeight.Bold)
            Txt(d.names, size = 13, color = Palette.Muted)
        }
        Icon(Icons.Rounded.ChevronRight, null, tint = Palette.Muted)
    }
}

/** What someone else promised: tick it off, or let DOIT write them a reminder. */
@Composable
private fun WaitingFor(app: AppModel, c: Commitment, zone: ZoneId, now: Instant, busy: Boolean, openChat: () -> Unit) = Panel {
    val late = c.dueAt != null && c.dueAt < now
    Txt("${c.person}: ${c.what}", weight = FontWeight.SemiBold)
    Txt(
        c.dueAt?.let { "${if (late) "Was due" else "Due"} ${dueLabel(it, zone, now)}" } ?: "No date was said",
        size = 13, color = if (late) Palette.Red else Palette.Muted,
    )
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Remind ${c.person}", {
            app.change({ nudge(c.id) }) {
                app.chat.open(it.conversationId)
                openChat()
            }
        }, Modifier.weight(1f), Kind.Soft, enabled = !busy, small = true)
        Btn("Done", { app.change({ changeCommitment(c.id, body("done" to true)) }) }, Modifier.weight(1f), Kind.Ghost, Icons.Rounded.CheckCircle, enabled = !busy, small = true)
    }
}

@Composable
private fun RowScope.Stat(icon: ImageVector, tint: Color, value: String, label: String) = Column(
    Modifier.weight(1f).clip(RoundedCornerShape(20.dp)).background(Palette.Card).border(1.dp, Palette.Line, RoundedCornerShape(20.dp)).padding(vertical = 16.dp, horizontal = 4.dp),
    Arrangement.spacedBy(4.dp), Alignment.CenterHorizontally,
) {
    Icon(icon, null, tint = tint)
    Txt(value, size = 19, weight = FontWeight.Bold)
    Txt(label, size = 12, color = Palette.Muted)
}

@Composable
private fun RowScope.Quick(icon: ImageVector, tint: Color, label: String, onClick: () -> Unit) = Column(
    Modifier.weight(1f).clip(RoundedCornerShape(18.dp)).background(tint.copy(alpha = 0.13f)).clickable(role = Role.Button, onClick = onClick).padding(vertical = 14.dp),
    Arrangement.spacedBy(6.dp), Alignment.CenterHorizontally,
) {
    Icon(icon, null, tint = tint)
    Txt(label, size = 12, weight = FontWeight.SemiBold, color = tint)
}
