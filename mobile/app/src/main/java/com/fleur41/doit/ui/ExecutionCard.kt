package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.Event
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Fields
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.TaskDraft
import com.fleur41.doit.data.at
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.draftDue
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.repeatLabel
import com.fleur41.doit.data.show
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZoneOffset

private val TOOLS = mapOf(
    "list_tasks" to "Looked through your tasks",
    "prioritize_tasks" to "Ranked your open tasks",
    "start_focus_session" to "Started a focus session",
    "do_work" to "Wrote this for you",
    "complete_task" to "Marked a task as done",
    "find_free_time" to "Looked for free time",
    "send_text" to "Prepared a text",
    "send_email" to "Prepared an email",
    "send_in_app" to "Prepared a message",
    "open_app" to "Opened an app",
    "record_meeting" to "Offered to record the meeting",
    "read_minutes" to "Read the minutes",
    "plan_meeting" to "Planned a meeting",
    "move_meeting" to "Moved a meeting",
    "cancel_meeting" to "Cancelled a meeting",
    "update_task" to "Changed a task",
    "research" to "Looked it up",
    "read_document" to "Looked in your document",
    "get_productivity_summary" to "Checked your progress",
)

@Composable
private fun Receipt(status: ExecutionStatus, text: String, link: String? = null, onLink: () -> Unit = {}) =
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        val (icon, tint) = when (status) {
            ExecutionStatus.Executed -> Icons.Rounded.Check to Palette.Green
            ExecutionStatus.Rejected -> Icons.Rounded.Close to Palette.Muted
            else -> Icons.Rounded.ErrorOutline to Palette.Orange
        }
        Icon(icon, null, Modifier.size(20.dp), tint)
        Txt(text, Modifier.weight(1f), size = 14, color = Palette.Muted)
        if (link != null) Btn(link, onLink, kind = Kind.Ghost, small = true)
    }

/** One thing the agent did, or wants to do. Anything that changes data waits here for approval. */
@Composable
fun ExecutionCard(e: Execution, app: AppModel, zone: ZoneId, workEnd: String, busy: Boolean, open: (String) -> Unit) {
    val chat = app.chat
    var editing by remember(e.id) { mutableStateOf(false) }
    val preview = e.preview
    val written = e.result?.get("text") as? String
    if (e.tool in setOf("do_work", "research") && e.status == ExecutionStatus.Executed && written != null) return Panel {
        WorkText(app, e.summary, written)
        Sources(app, e.result)
    }
    if (e.result?.containsKey("questions") == true) return // the reply asks them
    if (preview == null) {
        val label = TOOLS[e.tool] ?: e.tool.replace('_', ' ')
        val timer = e.tool == "start_focus_session" && e.status == ExecutionStatus.Executed
        return Receipt(e.status, if (e.status == ExecutionStatus.Failed) "Couldn't do this: ${label.lowercase()}" else label, if (timer) "Open timer" else null) { open("focus") }
    }
    if (e.status == ExecutionStatus.Rejected) return Receipt(e.status, "Declined: ${e.summary}")
    val onPhone = preview is Preview.AppMessage || preview is Preview.OpenApp || preview is Preview.Record || preview is Preview.Text || preview is Preview.Email || preview is Preview.Meeting
    if (onPhone && e.status == ExecutionStatus.Executed) {
        val sentTo = e.result?.get("to") as? String
        return Receipt(e.status, if (sentTo != null) "Sent to $sentTo: ${e.summary}" else if (preview is Preview.AppMessage) "Opened in ${preview.app}: ${e.summary}" else if (preview is Preview.Email) "Opened in your email app: ${e.summary}" else "Done: ${e.summary}")
    }
    if (onPhone) return DeviceAction(app, e, zone, workEnd, busy) { open("meetings") }
    if (e.status == ExecutionStatus.Executed) {
        val day = (e.result?.get("plan") as? Map<*, *>)?.get("plan_date") as? String
        val planned = day != null
        if (preview is Preview.MeetingMove || preview is Preview.MeetingCancel) return Receipt(e.status, "Done: ${e.summary}")
        return Receipt(e.status, "Done: ${e.summary}", if (planned) "Open planner" else "Open tasks") {
            if (day != null) app.openDay(LocalDate.parse(day).takeIf { it != LocalDate.now(zone) })
            open(if (planned) "planner" else "tasks")
        }
    }
    Panel(line = if (e.destructive) Palette.Red else Palette.Violet) {
        Title(e.summary, size = 17)
        if (editing && preview is Preview.Drafts) {
            DraftEditor(preview, zone, workEnd, busy, { editing = false }) { tasks, minutes, project -> chat.edit(e, tasks, minutes, project) { editing = false } }
            return@Panel
        }
        PreviewBody(app, preview, zone)
        if (e.status == ExecutionStatus.Failed) Txt(e.error.orEmpty(), color = Palette.Red)
        val approve = if (e.status == ExecutionStatus.Failed) "Try again" else confirmLabel(preview, e.destructive)
        Btn(approve, { chat.decide(e, true) }, Modifier.fillMaxWidth(), if (e.destructive) Kind.Danger else Kind.Primary, enabled = !busy)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (preview is Preview.Drafts) Btn("Edit", { editing = true }, Modifier.weight(1f), Kind.Soft, enabled = !busy, small = true)
            Btn(if (e.destructive) "Keep it" else "No thanks", { chat.decide(e, false) }, Modifier.weight(1f), Kind.Ghost, enabled = !busy, small = true)
        }
    }
}

private fun confirmLabel(preview: Preview, destructive: Boolean) = when {
    preview is Preview.MeetingCancel -> if (preview.mine) "Cancel the meeting" else "Remove it"
    preview is Preview.MeetingMove -> if (preview.guests > 0) "Move and tell the guests" else "Move it"
    else -> if (destructive) "Delete" else "Approve"
}

/** Where the answer of a search comes from. */
@Composable
private fun Sources(app: AppModel, result: Fields) {
    val sources = (result["sources"] as? List<*>).orEmpty().filterIsInstance<Map<*, *>>().filter { "${it["url"]}".startsWith("http") }
    if (sources.isEmpty()) return
    Txt("Sources", size = 14, weight = FontWeight.Bold)
    for (s in sources) Column {
        Txt("${(s["number"] as? Number)?.toInt() ?: ""} ${s["title"]}".trim(), size = 13, color = Palette.Muted)
        PageLink(app, "${s["url"]}")
    }
}

@Composable
private fun GuestsHear(guests: Int, what: String) {
    if (guests > 0) Txt("Google will tell the ${if (guests == 1) "guest" else "$guests guests"} $what.", size = 13, color = Palette.Muted)
}

@Composable
private fun PreviewBody(app: AppModel, preview: Preview, zone: ZoneId) {
    when (preview) {
        is Preview.Drafts -> {
            IntoProject(preview.project)
            for (t in preview.tasks) DraftRow(t, zone)
            Timeline(preview.blocks, zone)
            Warnings(preview.warnings)
        }
        is Preview.DayPlan -> {
            Timeline(preview.plan.blocks, zone)
            Warnings(preview.plan.warnings)
        }
        is Preview.Days -> {
            Timeline(preview.blocks, zone)
            Warnings(preview.warnings)
        }
        is Preview.NewTask -> {
            IntoProject(preview.project)
            DraftRow(preview.task.draft, zone)
            preview.task.repeat?.let { RepeatLine(it) }
            preview.task.remindAt?.let { RemindLine(it, zone) }
            preview.task.link?.let { PageLink(app, it) }
        }
        is Preview.Changes -> for ((key, value) in preview.after) {
            Txt("${if (key == "remind_at") "reminder" else key.replace('_', ' ')}: ${show(key, value, zone)}", color = Palette.Muted)
        }
        is Preview.AppMessage, is Preview.OpenApp, is Preview.Record, is Preview.Text, is Preview.Email, is Preview.Meeting -> Unit // shown by DeviceAction
        is Preview.MeetingMove -> {
            Txt("${dueLabel(preview.before.startsAt, zone)} to ${clockTime(preview.before.endsAt, zone)}", size = 14, color = Palette.Muted, style = Struck)
            Txt("${dueLabel(preview.startsAt, zone)} to ${clockTime(preview.endsAt, zone)}", weight = FontWeight.SemiBold)
            GuestsHear(preview.guests, "about the new time")
            if (preview.conflicts.isNotEmpty()) Txt("Overlaps with ${preview.conflicts.joinToString()}", size = 13, color = Palette.Orange)
        }
        is Preview.MeetingCancel -> {
            Txt(if (preview.allDay) "All day" else "${dueLabel(preview.startsAt, zone)} to ${clockTime(preview.endsAt, zone)}", weight = FontWeight.SemiBold)
            if (preview.mine) GuestsHear(preview.guests, "that it is cancelled") else Txt("Someone else planned it, so it only leaves your calendar.", size = 13, color = Palette.Muted)
        }
        is Preview.Delete -> Txt("This can't be undone.", color = Palette.Muted)
    }
}

@Composable
private fun IntoProject(name: String) {
    if (name.isNotEmpty()) Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Rounded.Folder, null, Modifier.size(18.dp), Palette.Lilac)
        Txt("Project: $name", size = 14, weight = FontWeight.SemiBold)
    }
}

private val QUOTE = Regex("^From the (meeting|photo|document): ")

@Composable
private fun DraftRow(t: TaskDraft, zone: ZoneId) = Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
    Box(Modifier.padding(top = 7.dp).size(8.dp).background(t.priority.color, CircleShape))
    Column(Modifier.weight(1f)) {
        Txt(t.title, weight = FontWeight.SemiBold)
        Txt("${duration(t.estimatedMinutes)} · ${t.priority.name.lowercase()} priority", size = 13, color = Palette.Lilac)
        // A task from a meeting, a photo or a document shows the words it rests on.
        if (QUOTE.containsMatchIn(t.description)) Txt(t.description.replace(QUOTE, ""), size = 14, color = Palette.Lilac)
        for (step in t.steps) Txt("• $step", size = 13, color = Palette.Muted)
        draftDue(t.deadline, t.dueWords, zone)?.let { Txt(it, size = 13, color = Palette.Orange) }
    }
}

internal fun show(key: String, value: Any?, zone: ZoneId): String = when {
    value == null -> "none"
    value is List<*> -> value.joinToString { show("", it, zone) }
    value is String && key == "repeat" -> repeatLabel(value)
    value is String && (key == "deadline" || key == "remind_at") -> dueLabel(OffsetDateTime.parse(value).toInstant(), zone)
    value is Double && value % 1 == 0.0 -> "${value.toLong()}" // Moshi reads every number as a Double
    else -> value.toString().replace('_', ' ')
}

@Composable
private fun DraftEditor(preview: Preview.Drafts, zone: ZoneId, workEnd: String, busy: Boolean, onCancel: () -> Unit, onSave: (List<TaskDraft>, Int, String) -> Unit) {
    var tasks by remember { mutableStateOf(preview.tasks) }
    var available by remember { mutableIntStateOf(preview.availableMinutes) }
    var project by remember { mutableStateOf(preview.project) }
    fun change(ref: String, edit: TaskDraft.() -> TaskDraft) {
        tasks = tasks.map { if (it.ref == ref) it.edit() else it }
    }
    fun passed(t: TaskDraft) = hasPassed(t.deadline, preview.tasks.find { it.ref == t.ref }?.deadline)
    for (t in tasks) Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Field("Task", t.title, { title -> change(t.ref) { copy(title = title.take(200)) } }, Modifier.weight(1f))
            IconBtn(Icons.Rounded.Delete, "Remove ${t.title}", tint = Palette.Red) { tasks = tasks.filter { it.ref != t.ref } }
        }
        Stepper("Time", t.estimatedMinutes, 5..480, 5, ::duration) { change(t.ref) { copy(estimatedMinutes = it) } }
        DueEditor(t.title, t.deadline, t.dueWords, passed(t), zone, workEnd) { change(t.ref) { copy(deadline = it) } }
    }
    Field("Project", project, { project = it.take(80) }, hint = "Leave empty for no project.")
    Stepper(if (preview.days > 1) "Time I have each day" else "Time I have", available, 15..960, 15, ::duration) { available = it }
    Btn("Update plan", { onSave(tasks, available, project.trim()) }, Modifier.fillMaxWidth(), enabled = !busy && tasks.isNotEmpty() && tasks.all { it.title.isNotBlank() && !passed(it) })
    Btn("Cancel", onCancel, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
}

/** A deadline the user chose that is already over. */
internal fun hasPassed(deadline: Instant?, before: Instant?) = deadline != null && deadline <= Instant.now() && deadline != before

/** The day from a calendar, the time in steps. A new deadline starts at the end of the working day. */
@Composable
internal fun DueEditor(title: String, deadline: Instant?, words: String, passed: Boolean, zone: ZoneId, workEnd: String, onChange: (Instant?) -> Unit) {
    var picking by remember { mutableStateOf(false) }
    val due = deadline?.atZone(zone)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        val label = if (due == null) "Add a deadline" else "Due ${due.toLocalDate().show("EEE d MMM")}"
        Btn(label, { picking = true }, Modifier.weight(1f), Kind.Soft, Icons.Rounded.Event, small = true)
        if (due != null) IconBtn(Icons.Rounded.Close, "No deadline for $title") { onChange(null) }
    }
    if (due != null) Stepper("Due at", due.hour * 60 + due.minute, 0..1410, 30, { clockTime(due.toInstant(), zone) }) {
        onChange(due.toLocalDate().atTime(it / 60, it % 60).atZone(zone).toInstant())
    }
    if (words.isNotEmpty()) Txt("Said: “$words”", size = 13, color = Palette.Muted)
    if (passed) Txt("This has already passed.", size = 13, color = Palette.Red)
    if (picking) DayPicker(due?.toLocalDate(), LocalDate.now(zone), { picking = false }) { day ->
        onChange(if (due == null) day.at(workEnd, zone) else day.atTime(due.toLocalTime()).atZone(zone).toInstant())
        picking = false
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun DayPicker(day: LocalDate?, today: LocalDate, onClose: () -> Unit, onPick: (LocalDate) -> Unit) {
    // The calendar counts every day from midnight UTC.
    val state = rememberDatePickerState(
        initialSelectedDateMillis = day?.atStartOfDay(ZoneOffset.UTC)?.toInstant()?.toEpochMilli(),
        selectableDates = object : SelectableDates {
            override fun isSelectableDate(utcTimeMillis: Long) = utcTimeMillis >= today.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()
            override fun isSelectableYear(year: Int) = year >= today.year
        },
    )
    val chosen = state.selectedDateMillis
    DatePickerDialog(
        onClose,
        { Btn("Choose", { if (chosen != null) onPick(Instant.ofEpochMilli(chosen).atZone(ZoneOffset.UTC).toLocalDate()) }, enabled = chosen != null, small = true) },
        dismissButton = { Btn("Cancel", onClose, kind = Kind.Ghost, small = true) },
    ) { DatePicker(state) }
}
