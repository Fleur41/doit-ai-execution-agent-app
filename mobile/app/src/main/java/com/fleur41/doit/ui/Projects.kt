package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.data.Project
import com.fleur41.doit.data.ProjectColor
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.dueLabel
import java.time.Instant
import java.time.ZoneId

@Composable
fun Projects(app: AppModel, user: User, work: Work, busy: Boolean, onBack: () -> Unit, open: (String) -> Unit) {
    var creating by rememberSaveable { mutableStateOf(false) }
    val now = rememberNow(60_000)
    Page("Projects", onBack, action = { IconBtn(Icons.Rounded.Add, "New project") { creating = true } }) {
        for (p in work.projects) ProjectPanel(p, app.zone(user), now, open)
        if (work.projects.isEmpty()) {
            if (work.savedAt == null) LoadingOr(work.error, app::reload)
            else Panel {
                Txt("A project keeps the tasks for one goal together and shows how far along you are.", color = Palette.Muted)
                Btn("Create a project", { creating = true }, Modifier.fillMaxWidth(), icon = Icons.Rounded.Add)
            }
        }
    }
    if (creating) ProjectSheet(app, user, null, busy, { creating = false })
}

@Composable
fun ProjectPanel(p: Project, zone: ZoneId, now: Instant, open: (String) -> Unit) =
    Panel(Modifier.clip(RoundedCornerShape(24.dp)).clickable(role = Role.Button) { open("project/${p.id}") }) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Badge(p)
            Txt(p.name, Modifier.weight(1f), 17, FontWeight.Bold)
        }
        Progress(p, zone, now)
    }

@Composable
private fun Badge(p: Project) = Box(Modifier.size(42.dp).background(p.color.tint.copy(alpha = 0.18f), RoundedCornerShape(14.dp)), Alignment.Center) {
    Icon(Icons.Rounded.Folder, null, tint = p.color.tint)
}

@Composable
private fun Progress(p: Project, zone: ZoneId, now: Instant) = Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
    StepsBar(p.progress, SolidColor(p.color.tint))
    Txt(p.state, size = 13, color = Palette.Muted)
    p.deadline?.let {
        val late = p.late(now)
        Txt((if (late) "Overdue: " else "Due ") + dueLabel(it, zone, now), size = 13, color = if (late) Palette.Red else Palette.Muted)
    }
}

/** At the top of a project's own tasks. */
@Composable
fun ProjectProgress(p: Project, zone: ZoneId, now: Instant) = Panel { Progress(p, zone, now) }

/** On the home screen: the projects that still have work, side by side. */
@Composable
fun ProjectStrip(projects: List<Project>, open: (String) -> Unit) {
    val active = projects.filter { it.tasksOpen > 0 }
    if (active.isEmpty()) return
    Row(verticalAlignment = Alignment.CenterVertically) {
        Title("Projects", Modifier.weight(1f), size = 20)
        Btn("See all", { open("projects") }, kind = Kind.Ghost, small = true)
    }
    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(12.dp)) {
        for (p in active) Panel(Modifier.width(if (active.size == 1) 320.dp else 230.dp).clip(RoundedCornerShape(24.dp)).clickable(role = Role.Button) { open("project/${p.id}") }) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Badge(p)
                androidx.compose.material3.Text(p.name, Modifier.weight(1f), fontFamily = Jakarta, fontWeight = FontWeight.Bold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
            StepsBar(p.progress, SolidColor(p.color.tint))
            Txt("${p.tasksDone} of ${p.tasks} done", size = 13, color = Palette.Muted)
        }
    }
}

/** Creates a project, or changes or deletes `project`. */
@Composable
fun ProjectSheet(app: AppModel, user: User, project: Project?, busy: Boolean, onClose: () -> Unit, onDeleted: () -> Unit = {}) =
    Sheet(if (project == null) "New project" else "Edit project", onClose) {
        val zone = app.zone(user)
        var name by rememberSaveable { mutableStateOf(project?.name.orEmpty()) }
        var color by rememberSaveable { mutableStateOf(project?.color) }
        var deadline by rememberSaveable { mutableStateOf(project?.deadline) }
        var sure by remember { mutableStateOf(false) }
        Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(18.dp)) {
            Field("What do you want to achieve?", name, { name = it.take(80) }, hint = "Such as Bakery launch or Move house.", keyboard = KeyboardOptions(KeyboardCapitalization.Sentences))
            Labelled("Colour") {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    for (c in ProjectColor.entries) Box(
                        Modifier.size(46.dp).clip(CircleShape).border(2.dp, if (c == color) Palette.Text else androidx.compose.ui.graphics.Color.Transparent, CircleShape)
                            .selectable(c == color, role = Role.RadioButton) { color = c }.semantics { contentDescription = c.name }.padding(7.dp).background(c.tint, CircleShape),
                    )
                }
            }
            Labelled("Deadline") {
                Choice(rememberDueDates(user, zone, project?.deadline, 7, 14, 30), deadline) { deadline = it }
                deadline?.let { Txt("Due ${dueLabel(it, zone)}", size = 13, color = Palette.Muted) }
            }
            Btn(if (project == null) "Create project" else "Save changes", {
                val fields = body("name" to name.trim(), "deadline" to deadline) + if (color == null) emptyMap() else body("color" to color!!.name.lowercase())
                app.change({ if (project == null) addProject(fields) else changeProject(project.id, fields) }) { onClose() }
            }, Modifier.fillMaxWidth(), enabled = name.isNotBlank(), working = busy)
            if (project != null) {
                if (sure) Txt("The project goes away. Its tasks stay in your list.", size = 14, color = Palette.Muted)
                Btn(if (sure) "Delete the project" else "Delete project", {
                    if (!sure) sure = true
                    else app.change({ deleteProject(project.id) }) {
                        onClose()
                        onDeleted()
                    }
                }, Modifier.fillMaxWidth(), Kind.Danger, enabled = !busy)
            }
        }
    }
