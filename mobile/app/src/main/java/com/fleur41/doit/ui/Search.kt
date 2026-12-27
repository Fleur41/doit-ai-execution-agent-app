package com.fleur41.doit.ui

import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Chat
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Found
import com.fleur41.doit.data.Recording
import com.fleur41.doit.data.User
import com.fleur41.doit.data.after
import com.fleur41.doit.data.dueLabel
import kotlinx.coroutines.delay
import java.time.ZoneId

/** One box for tasks, projects, saved links and meetings. */
@Composable
fun Search(app: AppModel, user: User, busy: Boolean, onBack: () -> Unit, open: (String) -> Unit) = Page("Search", onBack) {
    val zone = app.zone(user)
    val now = rememberNow(60_000)
    val work by app.work.collectAsState()
    val unsent by app.waitingChanges.collectAsState()
    var typed by rememberSaveable { mutableStateOf("") }
    var found by remember { mutableStateOf<Found?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var tries by remember { mutableIntStateOf(0) }
    val box = remember { FocusRequester() }
    LaunchedEffect(Unit) { if (typed.isEmpty()) box.requestFocus() }
    val words = typed.trim()
    LaunchedEffect(words, tries, work.savedAt) { // savedAt: after every change, and once a minute
        error = null
        if (words.isEmpty()) {
            found = null
            return@LaunchedEffect
        }
        delay(300) // asks once someone stops typing, not after every letter
        try {
            found = app.api.call { search(words) }
        } catch (e: ApiException) {
            error = if (e.status == 404) "Search needs a newer DOIT server." else e.message
        }
    }
    SearchBox("Search everything", typed, Modifier.focusRequester(box)) { typed = it }
    if (words.isEmpty()) {
        Txt("Finds tasks, projects, saved links, meetings and conversations, also by your notes, your steps and what was said.", color = Palette.Muted)
        return@Page
    }
    Unsent(app)
    val f = found
    if (f == null || error != null) LoadingOr(error) { tries++ }
    if (f == null) return@Page
    val tasks = f.tasks.mapNotNull { it.after(unsent) }
    if (f.none && error == null) Panel { Txt("Nothing found. Try fewer words, or another one.", color = Palette.Muted) }
    if (f.projects.isNotEmpty()) Title("Projects", size = 18)
    for (p in f.projects) key(p.id) { ProjectPanel(p, zone, now, open) }
    if (tasks.isNotEmpty()) Title("Tasks", size = 18)
    for (t in tasks) key(t.id) { TaskCard(app, t, work.projects.find { it.id == t.projectId }, zone, busy, open, f.excerpts[t.id]) }
    if (f.meetings.isNotEmpty()) Title("Meetings", size = 18)
    for (m in f.meetings) key(m.id) { Meeting(app, m, f.excerpts[m.id], words.split(Regex("\\s+")), zone, busy) { open("assistant") } }
    if (f.conversations.isNotEmpty()) Title("Conversations", size = 18)
    for (c in f.conversations) key(c.id) {
        Panel(Modifier.clip(RoundedCornerShape(24.dp)).clickable(onClickLabel = "Open the conversation", role = Role.Button) {
            app.chat.open(c.id, f.places[c.id], words.split(Regex("\\s+")))
            open("assistant")
        }) { Hit(Icons.AutoMirrored.Rounded.Chat, c.title, dueLabel(c.updatedAt, zone), f.excerpts[c.id]) }
    }
    if (f.more) Txt("There is more. Add a word to narrow it down.", size = 13, color = Palette.Muted)
}

@Composable
private fun Meeting(app: AppModel, m: Recording, excerpt: String?, words: List<String>, zone: ZoneId, busy: Boolean, openChat: () -> Unit) {
    var expanded by rememberSaveable { mutableStateOf(false) }
    val focus = LocalFocusManager.current
    Panel(Modifier.clip(RoundedCornerShape(24.dp)).clickable(onClickLabel = if (expanded) "Hide the minutes" else "Show the minutes", role = Role.Button) {
        focus.clearFocus() // the keyboard would cover half of it
        expanded = !expanded
    }) {
        Hit(Icons.Rounded.Mic, m.title, dueLabel(m.startedAt, zone), excerpt)
    }
    if (expanded) MinutesPanel(app, m, zone, busy, words, openChat)
}

@Composable
private fun Hit(icon: ImageVector, title: String, date: String, excerpt: String?) =
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = Palette.Pink)
        Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
            Txt(title, weight = FontWeight.SemiBold)
            Txt(date, size = 13, color = Palette.Muted)
            if (excerpt != null) Txt(excerpt, size = 13, color = Palette.Muted)
        }
    }
