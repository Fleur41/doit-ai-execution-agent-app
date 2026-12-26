package com.fleur41.doit.ui

import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.graphics.Color
import kotlinx.coroutines.delay
import com.fleur41.doit.data.TaskFilter
import androidx.paging.compose.LazyPagingItems
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.draw.clip
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.IconButton
import androidx.compose.material3.Icon
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Close
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.border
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
import androidx.compose.ui.semantics.heading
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
import com.fleur41.doit.data.dueGroup
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import java.time.Instant
import java.time.ZoneId

/** What the list shows. Started tasks are also among the open ones. */
private enum class Show { Open, Started, Done }

@Composable
fun Tasks(app: AppModel, user: User, busy: Boolean, open: (String) -> Unit) = Backdrop {
    var show by rememberSaveable { mutableStateOf(Show.Open) }
    val done = show == Show.Done
    val started = show == Show.Started
    var typed by rememberSaveable { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    var priority by rememberSaveable { mutableStateOf<Priority?>(null) }
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var categories by remember { mutableStateOf(emptyList<String>()) }
    val work by app.work.collectAsState()
    LaunchedEffect(show, work.savedAt) { categories = app.tasks.categories(done, started) }
    LaunchedEffect(typed) {
        if (typed.isNotBlank()) delay(300) // asks once someone stops typing, not after every letter
        query = typed.trim()
    }
    val filter = TaskFilter(done, query, priority, category, started)
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(start = 20.dp, end = 20.dp, top = 12.dp), Arrangement.spacedBy(14.dp)) {
        TopBar("Tasks", null) { IconBtn(Icons.Rounded.Add, "New task") { open("task") } }
        SearchBox(typed) { typed = it }
        Choice(listOf(Show.Open to "To do", Show.Started to "In progress", Show.Done to "Done"), show) { show = it }
        Chips(Priority.entries.reversed(), priority, { it.name }, { it.color }) { priority = it }
        val shown = (categories + listOfNotNull(category)).distinct() // the chosen one stays, so it can be switched off
        if (shown.size > 1 || category != null) Chips(shown, category, { it.replaceFirstChar(Char::uppercase) }) { category = it }
        val unfinished = app.openTasks.collectAsLazyPagingItems()
        val finished = app.doneTasks.collectAsLazyPagingItems()
        val places = listOf(rememberLazyListState(), rememberLazyListState()) // each list keeps its own place
        val card: @Composable (Task) -> Unit = { TaskCard(app, it, app.zone(user), busy, open) }
        val now = rememberNow(60_000)
        val group: ((Task) -> String)? = if (done) null else ({ dueGroup(it.deadline, now, app.zone(user)) })
        if (filter.active) {
            val found = remember(filter) { app.tasks.matching(filter) }.collectAsLazyPagingItems()
            val more = found.loadState.append
            val first = found.loadState.refresh
            TaskList(
                found, remember(filter) { LazyListState() }, if (filter == TaskFilter(false, started = true)) "Nothing in progress. Start a focus session on a task and it appears here." else "No tasks match.", ((if (found.itemCount == 0) first else more) as? LoadState.Error)?.error?.message,
                more is LoadState.Loading || (first is LoadState.Loading && found.itemCount == 0), group, card,
            )
        } else {
            val tasks = if (done) finished else unfinished
            val older = tasks.loadState.mediator?.append
            TaskList(
                tasks, places[if (done) 1 else 0], if (done) "Finished tasks will show up here." else "Nothing to do. Add a task, or tell DOIT what's on your mind.",
                (older as? LoadState.Error)?.error?.message, older?.endOfPaginationReached != true, group, card,
            )
        }
    }
}

/** `group` gives the heading of a task, which is shown above the first one that has it. */
@Composable
private fun ColumnScope.TaskList(
    tasks: LazyPagingItems<Task>, place: LazyListState, none: String, error: String?, loading: Boolean, group: ((Task) -> String)?, card: @Composable (Task) -> Unit,
) =
    LazyColumn(Modifier.weight(1f), place, PaddingValues(top = 4.dp, bottom = 116.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
        items(tasks.itemCount, tasks.itemKey { it.id }) { i ->
            tasks[i]?.let { task ->
                val heading = group?.invoke(task)
                val above = if (i == 0) null else tasks.peek(i - 1)?.let { group?.invoke(it) }
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (heading != null && heading != above) Txt(
                        heading, Modifier.padding(top = if (i == 0) 0.dp else 6.dp).semantics { heading() }, 15, FontWeight.Bold,
                        if (heading == "Overdue") Palette.Red else Palette.Lilac,
                    )
                    card(task)
                }
            }
        }
        when {
            // Without keys: the list would stay at the spinner, and so open at its end, when the tasks appear above it.
            error != null -> item { LoadingOr(error, tasks::retry) }
            loading -> item { Loading() }
            tasks.itemCount == 0 -> item { Panel { Txt(none, color = Palette.Muted) } }
        }
    }

@Composable
private fun SearchBox(text: String, onChange: (String) -> Unit) {
    val focus = LocalFocusManager.current
    OutlinedTextField(
        text, { onChange(it.take(100)) }, Modifier.fillMaxWidth().semantics { contentDescription = "Search tasks" },
        textStyle = TextStyle(fontFamily = Jakarta, fontSize = 16.sp, color = Palette.Text),
        placeholder = { Txt("Search tasks", color = Palette.Muted) }, singleLine = true, shape = CircleShape,
        leadingIcon = { Icon(Icons.Rounded.Search, null, tint = Palette.Pink) },
        trailingIcon = if (text.isEmpty()) null else ({ IconButton({ onChange("") }) { Icon(Icons.Rounded.Close, "Clear the search", tint = Palette.Muted) } }),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions { focus.clearFocus() },
        colors = OutlinedTextFieldDefaults.colors(
            unfocusedContainerColor = Palette.Card, focusedContainerColor = Palette.Card,
            unfocusedBorderColor = Palette.Line, focusedBorderColor = Palette.Violet, cursorColor = Palette.Pink,
        ),
    )
}

/** Filters, of which one can be on. Tapping it again shows everything. */
@Composable
private fun <T : Any> Chips(options: List<T>, chosen: T?, label: (T) -> String, dot: ((T) -> Color)? = null, onChange: (T?) -> Unit) =
    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
        for (option in options) {
            val on = option == chosen
            val color = dot?.invoke(option) ?: Palette.Violet
            Row(
                Modifier.clip(CircleShape).background(if (on) color.copy(alpha = 0.18f) else Palette.Card).border(1.dp, if (on) color else Palette.Line, CircleShape)
                    .toggleable(on, role = Role.Checkbox) { onChange(if (on) null else option) }.heightIn(min = 44.dp).padding(horizontal = 14.dp),
                Arrangement.spacedBy(7.dp), Alignment.CenterVertically,
            ) {
                if (dot != null) Box(Modifier.size(7.dp).background(color, CircleShape))
                Txt(label(option), size = 13, weight = FontWeight.SemiBold, color = if (on) Palette.Text else Palette.Muted)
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
            if (t.steps.isNotEmpty() && !t.done) StepsBar(t.steps.count { it.isDone } / t.steps.size.toFloat())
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

/** How far along a task is. The screen also says it in words, so a screen reader does not need the bar. */
@Composable
fun StepsBar(done: Float) {
    val width by animateFloatAsState(done, label = "steps")
    Box(Modifier.padding(top = 2.dp).fillMaxWidth().height(6.dp).clip(CircleShape).background(Palette.Raised)) {
        Box(Modifier.fillMaxWidth(width).fillMaxHeight().background(Palette.Accent, CircleShape))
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
        var category by rememberSaveable { mutableStateOf(task?.category ?: "General") }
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
        Field("Category", category, { category = it.take(40) }, hint = "Such as Work, Home or Study.", keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Labelled("Deadline") {
            Choice(dueDates, deadline) { deadline = it }
            deadline?.let { Txt("Due ${dueLabel(it, zone)}", size = 13, color = Palette.Muted) }
        }
        Field("Steps", steps, { steps = it }, hint = "One per line. Optional.", lines = 4, keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Btn(if (task == null) "Add task" else "Save changes", {
            val fields = body(
                "title" to title.trim(), "estimated_minutes" to minutes, "priority" to priority.name.lowercase(), "deadline" to deadline,
                "category" to category.trim().ifEmpty { "General" },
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
