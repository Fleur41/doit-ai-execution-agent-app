package com.fleur41.doit.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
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
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.Review
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.reviewFacts
import com.fleur41.doit.data.show
import java.time.ZoneId

private const val SHOWN = 6

/** What got done, what slipped, and a plan for the days ahead that waits for a yes. */
@Composable
fun WeekReview(app: AppModel, user: User, busy: Boolean, onBack: () -> Unit) = Page("Your week", onBack) {
    val zone = app.zone(user)
    val work by app.work.collectAsState()
    var weekend by rememberSaveable { mutableStateOf(false) }
    var leftOut by rememberSaveable { mutableStateOf(emptyList<String>()) }
    var review by remember { mutableStateOf<Review?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var tries by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(true) }
    LaunchedEffect(weekend, leftOut, tries, work.savedAt) { // savedAt: after every change, and once a minute
        loading = true
        try {
            review = app.api.call { review(body("weekend" to weekend, "leave_out" to leftOut, "busy" to app.busyTimes())) }
            error = null
        } catch (e: ApiException) {
            error = e.message
        }
        loading = false
    }
    val r = review
    if (r == null || error != null) {
        LoadingOr(error) { tries++ }
        if (r == null) return@Page
    }
    Txt("${r.start.show("d MMM")} to ${r.end.show("d MMM")}", color = Palette.Muted)
    Finished(r)
    if (r.slipped.isEmpty()) Panel(fill = Palette.Praise, line = Palette.Green.copy(alpha = 0.3f)) { Txt("Nothing left to catch up on.", weight = FontWeight.SemiBold) }
    else SlippedTasks(app, r, leftOut, zone, busy) { id -> leftOut = if (id in leftOut) leftOut - id else leftOut + id }
    Panel(line = Palette.Violet) {
        val planned = r.blocks.mapNotNull { it.taskId }.distinct().size
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Txt("The days ahead", size = 18, weight = FontWeight.Bold)
            Txt(
                when {
                    planned > 0 -> "A time for $planned ${if (planned == 1) "task" else "tasks"}. Nothing changes until you approve it." +
                        if (r.alreadyPlanned > 0) " ${r.alreadyPlanned} more ${if (r.alreadyPlanned == 1) "keeps its" else "keep their"} time." else ""
                    r.open == 0 -> "You have no open tasks."
                    r.alreadyPlanned == r.open -> "Every open task has a time."
                    else -> "There is nothing to plan."
                },
                size = 13, color = Palette.Muted,
            )
        }
        Toggle("Also plan Saturday and Sunday", weekend) { weekend = it }
        if (planned > 0) {
            Timeline(r.blocks, zone)
            Warnings(r.warnings)
            Btn("Approve plan", {
                app.change({ planWeek(body("days" to r.days, "task_ids" to r.taskIds, "busy" to app.busyTimes())) }) { app.notify("Your days are planned.") }
            }, Modifier.fillMaxWidth(), enabled = !loading && error == null, working = busy)
        }
    }
}

@Composable
private fun Finished(r: Review) = Panel {
    var all by rememberSaveable { mutableStateOf(false) }
    val count = r.finished.size
    Txt(if (count == 0) "No finished tasks this week" else "You finished $count ${if (count == 1) "task" else "tasks"}", size = 18, weight = FontWeight.Bold)
    val facts = reviewFacts(r)
    if (facts.isNotEmpty()) Txt(facts.joinToString("\n"), size = 13, color = Palette.Muted)
    for (title in if (all) r.finished else r.finished.take(SHOWN)) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Icon(Icons.Rounded.Check, null, Modifier.size(20.dp), Palette.Green)
        Txt(title, Modifier.weight(1f))
    }
    if (count > SHOWN && !all) Btn("Show ${count - SHOWN} more", { all = true }, kind = Kind.Ghost, small = true)
}

@Composable
private fun SlippedTasks(app: AppModel, r: Review, leftOut: List<String>, zone: ZoneId, busy: Boolean, toggle: (String) -> Unit) = Panel {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Txt(if (r.slipped.size == 1) "1 task slipped" else "${r.slipped.size} tasks slipped", size = 18, weight = FontWeight.Bold)
        Txt("Ticked ones get a new time. Untick what can wait.", size = 13, color = Palette.Muted)
    }
    for (t in r.slipped) Row(verticalAlignment = Alignment.CenterVertically) {
        Row(
            Modifier.weight(1f).heightIn(min = 48.dp).toggleable(t.id !in leftOut, role = Role.Checkbox) { toggle(t.id) },
            Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
        ) {
            Checkbox(t.id !in leftOut, null, colors = CheckboxDefaults.colors(checkedColor = Palette.Violet, uncheckedColor = Palette.Muted, checkmarkColor = Palette.OnAccent))
            Column {
                Txt(t.title, weight = FontWeight.Medium)
                Txt("${if (t.why == "due") "Was due" else "Was planned for"} ${dueLabel(t.at, zone)}", size = 13, color = Palette.Muted)
            }
        }
        Btn("Done", { app.save(Change.finish(t.id)) }, Modifier.semantics { contentDescription = "${t.title} is already done" }, Kind.Ghost, enabled = !busy, small = true)
    }
}
