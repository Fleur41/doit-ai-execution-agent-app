package com.fleur41.doit.ui

import androidx.paging.compose.itemKey
import androidx.paging.compose.collectAsLazyPagingItems
import androidx.paging.LoadState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.User
import com.fleur41.doit.data.at
import com.fleur41.doit.data.body
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import java.time.Instant
import java.time.ZoneId

@Composable
fun Tasks(app: AppModel, user: User, busy: Boolean, open: (String) -> Unit) = Backdrop {
    var done by rememberSaveable { mutableStateOf(false) }
    val unfinished = app.openTasks.collectAsLazyPagingItems()
    val finished = app.doneTasks.collectAsLazyPagingItems()
    val tasks = if (done) finished else unfinished
    val older = tasks.loadState.mediator?.append
    val lists = listOf(rememberLazyListState(), rememberLazyListState()) // each keeps its own place
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(start = 20.dp, end = 20.dp, top = 12.dp), Arrangement.spacedBy(18.dp)) {
        TopBar("Tasks", null) { IconBtn(Icons.Rounded.Add, "New task") { open("task") } }
        Choice(listOf(false to "To do", true to "Done"), done) { done = it }
        LazyColumn(Modifier.weight(1f), lists[if (done) 1 else 0], PaddingValues(bottom = 116.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
            items(tasks.itemCount, tasks.itemKey { it.id }) { i -> tasks[i]?.let { TaskCard(app, it, app.zone(user), busy, open) } }
            when {
                older is LoadState.Error -> item("error") { LoadingOr(older.error.message, tasks::retry) }
                older?.endOfPaginationReached != true -> item("loading") { Loading() }
                tasks.itemCount == 0 -> item("empty") {
                    Panel { Txt(if (done) "Finished tasks will show up here." else "Nothing to do. Add a task, or tell DOIT what's on your mind.", color = Palette.Muted) }
                }
            }
        }
    }
}

@Composable
private fun TaskCard(app: AppModel, t: Task, zone: ZoneId, busy: Boolean, open: (String) -> Unit) = Panel {
    var expanded by rememberSaveable { mutableStateOf(false) }
    val now = rememberNow(60_000)
    val overdue = !t.done && t.deadline != null && t.deadline < now
    val ticks = CheckboxDefaults.colors(checkedColor = Palette.Violet, uncheckedColor = Palette.Muted, checkmarkColor = Palette.OnAccent)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Checkbox(
            t.done, { app.change({ changeTask(t.id, body("status" to if (it) "completed" else "pending")) }) },
            Modifier.semantics { contentDescription = "${if (t.done) "Reopen" else "Complete"} ${t.title}" }, !busy, ticks,
        )
        Column(
            Modifier.weight(1f).clickable(onClickLabel = if (expanded) "Hide details" else "Show details") { expanded = !expanded },
            Arrangement.spacedBy(6.dp),
        ) {
            Txt(t.title, weight = FontWeight.SemiBold, color = if (t.done) Palette.Muted else Palette.Text, style = if (t.done) Struck else TextStyle.Default)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp), itemVerticalAlignment = Alignment.CenterVertically) {
                if (!t.done) Box(Modifier.background(t.priority.color.copy(alpha = 0.16f), CircleShape).padding(horizontal = 10.dp, vertical = 2.dp)) {
                    Txt(t.priority.name, size = 12, weight = FontWeight.SemiBold, color = t.priority.color)
                }
                val steps = if (t.steps.isEmpty()) "" else " · ${t.steps.count { it.isDone }}/${t.steps.size} steps"
                Txt(duration(t.estimatedMinutes) + steps + if (t.output.isEmpty()) "" else " · work ready", size = 13, color = Palette.Muted)
                if (t.deadline != null && !t.done) Txt((if (overdue) "Overdue: " else "Due ") + dueLabel(t.deadline, zone, now), size = 13, color = if (overdue) Palette.Red else Palette.Muted)
            }
        }
        if (!t.done) IconBtn(Icons.Rounded.PlayArrow, "Focus on ${t.title}", enabled = !busy) { app.startFocus(t.id) { open("focus") } }
    }
    if (expanded) {
        for (s in t.steps) Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(
                s.isDone, { app.change({ changeStep(t.id, s.id, body("is_done" to it)) }) },
                Modifier.semantics { contentDescription = s.title }, !busy, ticks,
            )
            Txt(s.title, size = 14, color = if (s.isDone) Palette.Muted else Palette.Text)
        }
        TaskWork(app, t, busy)
        Btn("Edit task", { open("task?id=${t.id}") }, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.Edit, small = true)
    }
}

@Composable
fun TaskEditor(app: AppModel, user: User, id: String?, busy: Boolean, onBack: () -> Unit) =
    Page(if (id == null) "New task" else "Edit task", onBack) {
        var looked by remember { mutableStateOf(id == null) }
        var task by remember { mutableStateOf<Task?>(null) }
        LaunchedEffect(id) {
            if (id != null) task = app.tasks.find(id)
            looked = true
        }
        if (!looked) Loading()
        else if (id != null && task == null) Txt("This task no longer exists.")
        else TaskForm(app, user, task, busy, onBack)
    }

@Composable
private fun TaskForm(app: AppModel, user: User, task: Task?, busy: Boolean, onBack: () -> Unit) =
    Column(verticalArrangement = Arrangement.spacedBy(18.dp)) {
        val zone = app.zone(user)
        var title by rememberSaveable { mutableStateOf(task?.title.orEmpty()) }
        var minutes by rememberSaveable { mutableIntStateOf(task?.estimatedMinutes ?: 30) }
        var priority by rememberSaveable { mutableStateOf(task?.priority ?: Priority.Medium) }
        var deadline by rememberSaveable { mutableStateOf(task?.deadline) }
        var steps by rememberSaveable { mutableStateOf(task?.steps.orEmpty().joinToString("\n") { it.title }) }
        var deleting by remember { mutableStateOf(false) }
        val dueDates = remember {
            val today = Instant.now().atZone(zone).toLocalDate()
            fun due(days: Long) = today.plusDays(days).at(user.preferences.workEnd, zone)
            val choices = mutableListOf<Pair<Instant?, String>>(null to "None", due(0) to "Today", due(1) to "Tomorrow", due(3) to "In 3 days", due(7) to "In a week")
            if (task?.deadline != null && choices.none { it.first == task.deadline }) choices.add(1, task.deadline to dueLabel(task.deadline, zone))
            choices
        }

        Field("What needs doing?", title, { title = it.take(200) }, keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Panel { Stepper("Time needed", minutes, 5..1440, 5, ::duration) { minutes = it } }
        Labelled("Priority") { Choice(Priority.entries.map { it to it.name }, priority) { priority = it } }
        Labelled("Deadline") {
            Choice(dueDates, deadline) { deadline = it }
            deadline?.let { Txt("Due ${dueLabel(it, zone)}", size = 13, color = Palette.Muted) }
        }
        Field("Steps", steps, { steps = it }, hint = "One per line. Optional.", lines = 4, keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Btn(if (task == null) "Add task" else "Save changes", {
            val fields = body(
                "title" to title.trim(), "estimated_minutes" to minutes, "priority" to priority.name.lowercase(), "deadline" to deadline,
                "steps" to steps.lines().map { it.trim() }.filter { it.isNotEmpty() }.take(12),
            )
            app.change({ if (task == null) addTask(fields) else changeTask(task.id, fields) }) { onBack() }
        }, Modifier.fillMaxWidth(), enabled = title.isNotBlank(), working = busy)
        if (task != null) Btn("Delete task", { deleting = true }, Modifier.fillMaxWidth(), Kind.Danger, enabled = !busy)

        if (deleting && task != null) AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Txt("Delete this task?", size = 20, weight = FontWeight.Bold) },
            text = { Txt("“${task.title}” will also disappear from your plan. This can't be undone.", color = Palette.Muted) },
            confirmButton = {
                Btn("Delete", {
                    deleting = false
                    app.change({ deleteTask(task.id) }) { onBack() }
                }, kind = Kind.Danger, small = true)
            },
            dismissButton = { Btn("Keep it", { deleting = false }, kind = Kind.Ghost, small = true) },
        )
    }
