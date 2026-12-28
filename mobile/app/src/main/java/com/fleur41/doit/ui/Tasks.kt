package com.fleur41.doit.ui

import android.text.format.DateFormat
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.graphics.Brush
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
import androidx.compose.material.icons.rounded.Repeat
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
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.StarBorder
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.TimePicker
import androidx.compose.material3.rememberTimePickerState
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.Project
import com.fleur41.doit.data.WEEKDAYS
import com.fleur41.doit.data.code
import com.fleur41.doit.data.repeatLabel
import com.fleur41.doit.data.pageIn
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.TaskCounts
import com.fleur41.doit.data.kind
import com.fleur41.doit.data.User
import com.fleur41.doit.data.at
import com.fleur41.doit.data.after
import com.fleur41.doit.data.body
import com.fleur41.doit.data.isNew
import com.fleur41.doit.data.dueGroup
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.Locale

/** What the list shows. Started tasks are also among the open ones. */
private enum class Show { Open, Started, Starred, Done }

/** All tasks, or with `projectId` those of one project. */
@Composable
fun Tasks(app: AppModel, user: User, busy: Boolean, projectId: String? = null, onBack: (() -> Unit)? = null, open: (String) -> Unit) = Backdrop {
    var show by rememberSaveable { mutableStateOf(Show.Open) }
    val done = show == Show.Done
    val started = show == Show.Started
    var typed by rememberSaveable { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    var priority by rememberSaveable { mutableStateOf<Priority?>(null) }
    var category by rememberSaveable { mutableStateOf<String?>(null) }
    var categories by remember { mutableStateOf(emptyList<String>()) }
    val work by app.work.collectAsState()
    var counts by remember { mutableStateOf<TaskCounts?>(null) }
    LaunchedEffect(work.savedAt) { app.taskCounts(projectId)?.let { counts = it } }
    LaunchedEffect(show, work.savedAt) { categories = app.tasks.categories(done, started) }
    LaunchedEffect(typed) {
        if (typed.isNotBlank()) delay(300) // asks once someone stops typing, not after every letter
        query = typed.trim()
    }
    val filter = TaskFilter(done, query, priority, category, started, projectId, show == Show.Starred)
    val project = work.projects.find { it.id == projectId }
    var editing by rememberSaveable { mutableStateOf(false) }
    if (editing && project != null) ProjectSheet(app, user, project, busy, { editing = false }, { onBack?.invoke() })
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(start = 20.dp, end = 20.dp, top = 12.dp), Arrangement.spacedBy(14.dp)) {
        TopBar(if (projectId == null) "Tasks" else project?.name ?: "Project", onBack) {
            if (projectId == null) IconBtn(Icons.Rounded.Folder, "Projects") { open("projects") }
            else if (project != null) IconBtn(Icons.Rounded.Edit, "Edit project") { editing = true }
            IconBtn(Icons.Rounded.Add, "New task") { open(if (projectId == null) "task" else "task?project=$projectId") }
        }
        Unsent(app)
        if (project != null) ProjectProgress(project, app.zone(user), rememberNow(60_000))
        SearchBox("Search tasks", typed) { typed = it }
        fun named(name: String, count: Int?) = if (count == null) name else "$name $count"
        Choice(
            listOf(Show.Open to named("To do", counts?.open), Show.Started to named("In progress", counts?.started), Show.Starred to "Starred", Show.Done to named("Done", counts?.completed)), show,
        ) { show = it }
        Chips(Priority.entries.reversed(), priority, { it.name }, { it.color }) { priority = it }
        val shown = (categories + listOfNotNull(category)).distinct() // the chosen one stays, so it can be switched off
        if (shown.size > 1 || category != null) Chips(shown, category, { it.replaceFirstChar(Char::uppercase) }) { category = it }
        val unfinished = app.openTasks.collectAsLazyPagingItems()
        val finished = app.doneTasks.collectAsLazyPagingItems()
        val places = listOf(rememberLazyListState(), rememberLazyListState()) // each list keeps its own place
        val card: @Composable (Task) -> Unit = { t -> TaskCard(app, t, if (projectId == null) work.projects.find { it.id == t.projectId } else null, app.zone(user), busy, open) }
        val now = rememberNow(60_000)
        val group: ((Task) -> String)? = if (done) null else ({ dueGroup(it.deadline, now, app.zone(user)) })
        if (filter.active) {
            val found = remember(filter) { app.tasks.matching(filter) }.collectAsLazyPagingItems()
            val more = found.loadState.append
            val first = found.loadState.refresh
            TaskList(
                found, remember(filter) { LazyListState() }, when (filter) {
                    TaskFilter(false, started = true) -> "Nothing in progress. Start a focus session on a task and it appears here."
                    TaskFilter(false, starred = true) -> "No starred tasks. Open a task's details to give it a star."
                    TaskFilter(false, project = projectId) -> "No open tasks in this project."
                    else -> "No tasks match."
                }, ((if (found.itemCount == 0) first else more) as? LoadState.Error)?.error?.message,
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
fun SearchBox(label: String, text: String, modifier: Modifier = Modifier, onChange: (String) -> Unit) {
    val focus = LocalFocusManager.current
    OutlinedTextField(
        text, { onChange(it.take(100)) }, modifier.fillMaxWidth().semantics { contentDescription = label },
        textStyle = TextStyle(fontFamily = Jakarta, fontSize = 16.sp, color = Palette.Text),
        placeholder = { Txt(label, color = Palette.Muted) }, singleLine = true, shape = CircleShape,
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

/** `found` is where the words of a search are, if they are not in the title. */
@Composable
fun TaskCard(app: AppModel, t: Task, project: Project?, zone: ZoneId, busy: Boolean, open: (String) -> Unit, found: String? = null) = Panel {
    var expanded by rememberSaveable { mutableStateOf(false) }
    val now = rememberNow(60_000)
    val overdue = !t.done && t.deadline != null && t.deadline < now
    val ticks = CheckboxDefaults.colors(checkedColor = Palette.Violet, uncheckedColor = Palette.Muted, checkmarkColor = Palette.OnAccent)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Checkbox(
            t.done, { app.save(Change.finish(t.id, it)) },
            Modifier.semantics { contentDescription = "${if (t.done) "Reopen" else "Complete"} ${t.title}" }, !busy, ticks,
        )
        Column(
            Modifier.weight(1f).clickable(onClickLabel = if (expanded) "Hide details" else "Show details") { expanded = !expanded },
            Arrangement.spacedBy(6.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(t.kind.icon, null, Modifier.padding(top = 2.dp).size(18.dp), Palette.Lilac)
                Txt(t.title, Modifier.weight(1f, fill = false), weight = FontWeight.SemiBold, color = if (t.done) Palette.Muted else Palette.Text, style = if (t.done) Struck else TextStyle.Default)
                if (t.starred) Icon(Icons.Rounded.Star, "Starred", Modifier.padding(top = 2.dp).size(18.dp), Palette.Orange)
            }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalArrangement = Arrangement.spacedBy(4.dp), itemVerticalAlignment = Alignment.CenterVertically) {
                if (!t.done) Box(Modifier.background(t.priority.color.copy(alpha = 0.16f), CircleShape).padding(horizontal = 10.dp, vertical = 2.dp)) {
                    Txt(t.priority.name, size = 12, weight = FontWeight.SemiBold, color = t.priority.color)
                }
                val steps = if (t.steps.isEmpty()) "" else " · ${t.steps.count { it.isDone }}/${t.steps.size} steps"
                Txt(duration(t.estimatedMinutes) + steps + if (t.output.isEmpty()) "" else " · work ready", size = 13, color = Palette.Muted)
                if (t.deadline != null && !t.done) Txt((if (overdue) "Overdue: " else "Due ") + dueLabel(t.deadline, zone, now), size = 13, color = if (overdue) Palette.Red else Palette.Muted)
            }
            if (project != null) Row(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(8.dp).background(project.color.tint, CircleShape))
                Txt(project.name, size = 13, color = Palette.Muted)
            }
            found?.let { Txt(it, size = 13, color = Palette.Muted) }
            if (t.remindAt != null && !t.done && t.remindAt > now) RemindLine(t.remindAt, zone)
            t.repeat?.let { RepeatLine(it) }
            if (!t.done) LastDays(t, now.atZone(zone).toLocalDate())
            t.link?.let { PageLink(app, it) }
            if (t.steps.isNotEmpty() && !t.done) StepsBar(t.steps.count { it.isDone } / t.steps.size.toFloat())
        }
        if (!t.done) IconBtn(Icons.Rounded.PlayArrow, "Focus on ${t.title}", enabled = !busy) { app.startFocus(t.id) { open("focus") } }
    }
    if (expanded) {
        if (t.description.isNotBlank()) Txt(t.description, size = 14, color = Palette.Muted)
        for (s in t.steps) Row(verticalAlignment = Alignment.CenterVertically) {
            Checkbox(
                s.isDone, { app.save(Change.tick(t.id, s.id, it)) },
                Modifier.semantics { contentDescription = s.title }, !busy && !s.isNew, ticks,
            )
            Txt(s.title, size = 14, color = if (s.isDone) Palette.Muted else Palette.Text)
        }
        TaskWork(app, t, busy)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Btn("Edit task", { open("task?id=${t.id}") }, Modifier.weight(1f), Kind.Soft, Icons.Rounded.Edit, small = true)
            Btn(
                if (t.starred) "Remove star" else "Star", { app.save(Change.edit(t.id, body("starred" to !t.starred))) }, Modifier.weight(1f), Kind.Soft,
                if (t.starred) Icons.Rounded.StarBorder else Icons.Rounded.Star, enabled = !busy, small = true,
            )
        }
        if (t.repeat != null && !t.done) Btn("Skip this time", { app.change({ skipTask(t.id) }) }, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !busy, small = true)
    }
}

/** Says how much still has to reach the server. */
@Composable
fun Unsent(app: AppModel) {
    val waiting by app.waiting.collectAsState()
    if (waiting > 0) Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Rounded.CloudOff, null, Modifier.size(16.dp), Palette.Orange)
        Txt(if (waiting == 1) "1 change waits for a connection." else "$waiting changes wait for a connection.", size = 13, color = Palette.Muted)
    }
}

/** How often a task comes back. */
@Composable
fun RepeatLine(rule: String) = Row(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalAlignment = Alignment.CenterVertically) {
    Icon(Icons.Rounded.Repeat, null, Modifier.size(15.dp), Palette.Muted)
    Txt(repeatLabel(rule), size = 13, color = Palette.Muted)
}

/** When the user asked to be reminded. */
@Composable
fun RemindLine(at: Instant, zone: ZoneId) = Row(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalAlignment = Alignment.CenterVertically) {
    Icon(Icons.Rounded.NotificationsActive, "Reminder", Modifier.size(15.dp), Palette.Muted)
    Txt(dueLabel(at, zone), size = 13, color = Palette.Muted)
}

/** A circle for each of the last seven days, filled when the task was done. Only if it comes back at least weekly. */
@Composable
private fun LastDays(t: Task, today: LocalDate) {
    if (t.repeat == null || t.doneDays.isEmpty() || t.repeat.startsWith("weeks") || t.repeat.startsWith("monthly")) return
    val days = (6L downTo 0L).map(today::minusDays)
    val count = days.count { it in t.doneDays }
    Row(Modifier.padding(top = 2.dp).clearAndSetSemantics { contentDescription = "Done on $count of the last 7 days" }, Arrangement.spacedBy(5.dp)) {
        for (day in days) Box(Modifier.size(12.dp).background(if (day in t.doneDays) Palette.Violet else Color.Transparent, CircleShape).border(1.dp, Palette.Violet, CircleShape))
    }
}

/** A day and an exact time. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RemindChoice(at: Instant?, zone: ZoneId, onChange: (Instant?) -> Unit) = Labelled("Remind me") {
    var day by remember { mutableStateOf<LocalDate?>(null) }
    var picking by remember { mutableStateOf(false) }
    val set = at?.atZone(zone)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn(if (at == null) "Choose a time" else dueLabel(at, zone), { picking = true }, Modifier.weight(1f), Kind.Soft, Icons.Rounded.NotificationsActive, small = true)
        if (at != null) IconBtn(Icons.Rounded.Close, "No reminder") { onChange(null) }
    }
    if (at != null && at < Instant.now()) Txt("This has already passed.", size = 13, color = Palette.Muted)
    if (picking) DayPicker(set?.toLocalDate() ?: LocalDate.now(zone), LocalDate.now(zone), { picking = false }) {
        picking = false
        day = it
    }
    day?.let { chosen ->
        val start = set ?: Instant.now().plusSeconds(3600).atZone(zone)
        val clock = rememberTimePickerState(start.hour, start.minute, DateFormat.is24HourFormat(LocalContext.current))
        AlertDialog(
            onDismissRequest = { day = null },
            title = { Txt("What time?", size = 20, weight = FontWeight.Bold) },
            text = { TimePicker(clock) },
            confirmButton = {
                Btn("Set reminder", {
                    onChange(chosen.atTime(clock.hour, clock.minute).atZone(zone).toInstant())
                    day = null
                }, small = true)
            },
            dismissButton = { Btn("Cancel", { day = null }, kind = Kind.Ghost, small = true) },
        )
    }
}

/** `first` is the day to begin with when someone chooses days. */
@Composable
private fun RepeatChoice(rule: String?, first: DayOfWeek, onChange: (String?) -> Unit) = Labelled("Repeat") {
    val weeks = rule?.takeIf { it.startsWith("weeks") } ?: "weeks:2" // the assistant can also set other numbers
    val kind = if (rule == null || rule == "daily" || rule == WEEKDAYS || rule == weeks) rule else if (rule.startsWith("monthly")) "monthly" else "days"
    Choice(listOf(null to "Never", "daily" to "Every day", WEEKDAYS to "Weekdays", "days" to "Chosen days", weeks to repeatLabel(weeks), "monthly" to "Every month"), kind) {
        onChange(if (it == "days") first.code else it)
    }
    if (kind == "days") Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(6.dp)) {
        val chosen = rule.orEmpty().split(',')
        for (day in DayOfWeek.entries) {
            val on = day.code in chosen
            Box(
                Modifier.weight(1f).heightIn(min = 44.dp).clip(CircleShape).background(if (on) Palette.Violet else Palette.Card).border(1.dp, if (on) Palette.Violet else Palette.Line, CircleShape)
                    .toggleable(on, role = Role.Checkbox) {
                        val next = DayOfWeek.entries.filter { if (it == day) !on else it.code in chosen }
                        if (next.isNotEmpty()) onChange(next.joinToString(",") { it.code })
                    }.semantics { contentDescription = day.getDisplayName(java.time.format.TextStyle.FULL, Locale.getDefault()) },
                Alignment.Center,
            ) { Txt(day.getDisplayName(java.time.format.TextStyle.NARROW, Locale.getDefault()), size = 14, weight = FontWeight.SemiBold, color = if (on) Palette.OnAccent else Palette.Muted) }
        }
    }
    if (rule != null) Txt("When you finish it, the next one appears by itself.", size = 13, color = Palette.Muted)
}

/** How far along a task is. The screen also says it in words, so a screen reader does not need the bar. */
@Composable
fun StepsBar(done: Float, fill: Brush = Palette.Accent) {
    val width by animateFloatAsState(done, label = "steps")
    Box(Modifier.padding(top = 2.dp).fillMaxWidth().height(6.dp).clip(CircleShape).background(Palette.Raised)) {
        Box(Modifier.fillMaxWidth(width).fillMaxHeight().background(fill, CircleShape))
    }
}

/** `project` is where a new task goes, unless the user chooses another. */
@Composable
fun TaskEditor(app: AppModel, user: User, id: String?, project: String?, busy: Boolean, onBack: () -> Unit) =
    Page(if (id == null) "New task" else "Edit task", onBack) {
        var looked by remember { mutableStateOf(id == null) }
        var task by remember { mutableStateOf<Task?>(null) }
        LaunchedEffect(id) {
            if (id != null) task = app.tasks.find(id)?.after(app.waitingChanges.value)
            looked = true
        }
        if (!looked) Loading()
        else if (id != null && task == null) Txt("This task no longer exists.")
        else TaskForm(app, user, task, task?.projectId ?: project, busy, onBack)
    }

/** Deadlines to choose from, at the end of the working day, together with the one that is set. */
@Composable
fun rememberDueDates(user: User, zone: ZoneId, set: Instant?, vararg days: Int): List<Pair<Instant?, String>> = remember(set) {
    val today = Instant.now().atZone(zone).toLocalDate()
    val names = mapOf(0 to "Today", 1 to "Tomorrow", 7 to "In a week", 14 to "In 2 weeks", 30 to "In a month")
    val choices = mutableListOf<Pair<Instant?, String>>(null to "None")
    for (n in days) choices += today.plusDays(n.toLong()).at(user.preferences.workEnd, zone) to (names[n] ?: "In $n days")
    if (set != null && choices.none { it.first == set }) choices.add(1, set to dueLabel(set, zone))
    choices
}

/** What the form starts with, to tell what was changed in it. */
private fun Task.fields() = body(
    "title" to title, "estimated_minutes" to estimatedMinutes, "priority" to priority.name.lowercase(), "deadline" to deadline, "category" to category,
    "remind_at" to remindAt, "project_id" to projectId, "link" to link, "repeat" to repeat, "steps" to steps.map { it.title },
)

@Composable
private fun TaskForm(app: AppModel, user: User, task: Task?, into: String?, busy: Boolean, onBack: () -> Unit) =
    Column(verticalArrangement = Arrangement.spacedBy(18.dp)) {
        val zone = app.zone(user)
        var title by rememberSaveable { mutableStateOf(task?.title.orEmpty()) }
        var minutes by rememberSaveable { mutableIntStateOf(task?.estimatedMinutes ?: 30) }
        var priority by rememberSaveable { mutableStateOf(task?.priority ?: Priority.Medium) }
        var category by rememberSaveable { mutableStateOf(task?.category ?: "General") }
        var deadline by rememberSaveable { mutableStateOf(task?.deadline) }
        var remindAt by rememberSaveable { mutableStateOf(task?.remindAt) }
        var project by rememberSaveable { mutableStateOf(into) }
        val work by app.work.collectAsState()
        var steps by rememberSaveable { mutableStateOf(task?.steps.orEmpty().joinToString("\n") { it.title }) }
        var repeat by rememberSaveable { mutableStateOf(task?.repeat) }
        var link by rememberSaveable { mutableStateOf(task?.link.orEmpty()) }
        val badLink = link.isNotBlank() && pageIn(link)?.url != link.trim()
        var deleting by remember { mutableStateOf(false) }
        val dueDates = rememberDueDates(user, zone, task?.deadline, 0, 1, 3, 7)

        Field("What needs doing?", title, { title = it.take(200) }, keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Panel { Stepper("Time needed", minutes, 5..1440, 5, ::duration) { minutes = it } }
        Labelled("Priority") { Choice(Priority.entries.map { it to it.name }, priority) { priority = it } }
        if (work.projects.isNotEmpty()) Labelled("Project") {
            Choice(listOf<Pair<String?, String>>(null to "None") + work.projects.map { it.id to it.name }, project) { project = it }
        }
        Field("Category", category, { category = it.take(40) }, hint = "Such as Work, Home or Study.", keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Labelled("Deadline") {
            Choice(dueDates, deadline) { deadline = it }
            deadline?.let { Txt("Due ${dueLabel(it, zone)}", size = 13, color = Palette.Muted) }
        }
        RemindChoice(remindAt, zone) { remindAt = it }
        RepeatChoice(repeat, (deadline ?: Instant.now()).atZone(zone).dayOfWeek) { repeat = it }
        Field("Web page", link, { link = it.take(2000) }, hint = if (badLink) "Start with https://" else "Optional.", keyboard = KeyboardOptions(keyboardType = KeyboardType.Uri))
        Field("Steps", steps, { steps = it }, hint = "One per line. Optional.", lines = 4, keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
        Btn(if (task == null) "Add task" else "Save changes", {
            val fields = body(
                "title" to title.trim(), "estimated_minutes" to minutes, "priority" to priority.name.lowercase(), "deadline" to deadline, "remind_at" to remindAt,
                "category" to category.trim().ifEmpty { "General" },
                "project_id" to project, "link" to link.trim().ifEmpty { null }, "repeat" to repeat,
                "steps" to steps.lines().map { it.trim() }.filter { it.isNotEmpty() }.take(12),
            )
            val changed = if (task == null) fields else fields - task.fields().let { old -> fields.keys.filter { fields[it] == old[it] }.toSet() }
            if (task == null) app.save(Change.add(fields)) { onBack() } else if (changed.isEmpty()) onBack() else app.save(Change.edit(task.id, changed)) { onBack() }
        }, Modifier.fillMaxWidth(), enabled = title.isNotBlank() && !badLink, working = busy)
        if (task != null) Btn("Delete task", { deleting = true }, Modifier.fillMaxWidth(), Kind.Danger, enabled = !busy)

        if (deleting && task != null) AlertDialog(
            onDismissRequest = { deleting = false },
            title = { Txt("Delete this task?", size = 20, weight = FontWeight.Bold) },
            text = { Txt("“${task.title}” will also disappear from your plan${if (task.repeat != null) " and stop repeating" else ""}. This can't be undone.", color = Palette.Muted) },
            confirmButton = {
                Btn("Delete", {
                    deleting = false
                    app.save(Change.delete(task.id)) { onBack() }
                }, kind = Kind.Danger, small = true)
            },
            dismissButton = { Btn("Keep it", { deleting = false }, kind = Kind.Ghost, small = true) },
        )
    }
