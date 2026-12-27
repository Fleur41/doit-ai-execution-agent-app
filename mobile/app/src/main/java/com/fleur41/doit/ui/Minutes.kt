package com.fleur41.doit.ui

import android.Manifest
import android.content.ActivityNotFoundException
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AudioFile
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Delete
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.SessionState
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Recording
import com.fleur41.doit.data.RecordingStatus
import com.fleur41.doit.data.Speaking
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.pieces
import com.fleur41.doit.data.sentenceWith
import com.fleur41.doit.data.timer
import com.fleur41.doit.voice.Existing
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.voice.NO_SOUND
import java.time.Duration
import java.time.ZoneId
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** Asks for the microphone, starts recording, then runs `then`. */
@Composable
fun rememberRecording(app: AppModel, title: String, then: () -> Unit = {}): () -> Unit {
    val context = LocalContext.current
    val wanted = if (Build.VERSION.SDK_INT >= 33) arrayOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS) else arrayOf(Manifest.permission.RECORD_AUDIO)
    return rememberPermissions(app, *wanted) {
        if (app.phone.may(Manifest.permission.RECORD_AUDIO)) {
            app.speaker.stop()
            MeetingService.start(context, title)
            then()
        } else app.notify("The microphone is off for DOIT. You can allow it in your phone's settings.")
    }
}

@Composable
fun MeetingMinutes(app: AppModel, user: User, busy: Boolean, onBack: () -> Unit, openChat: () -> Unit) = Page("Meeting minutes", onBack) {
    val context = LocalContext.current
    val zone = app.zone(user)
    val recording by MeetingService.state.collectAsState()
    val recordings by app.recordings.collectAsState()
    val unsent by app.unsent.collectAsState()
    val sending by app.sending.collectAsState()
    var title by rememberSaveable { mutableStateOf("") }
    val waiting = recordings.orEmpty().any { it.status == RecordingStatus.Processing }
    LaunchedEffect(waiting) {
        do {
            app.loadRecordings()
            delay(5000)
        } while (waiting)
    }

    val chosen by app.chosen.collectAsState()
    chosen?.let { ChosenPanel(app, it, zone) }

    val current = recording
    if (current != null) Panel(line = Palette.Red) {
        val now = rememberNow(1000)
        Txt("Recording${current.file.title.let { if (it.isEmpty()) "" else ": $it" }}", weight = FontWeight.SemiBold)
        Title(timer(Duration.between(current.file.startedAt, now).seconds.coerceAtLeast(0).toDouble()), size = 40)
        if (current.silenced) Txt("Another app is using the microphone, such as a call, so nothing is being recorded. Take the meeting on another device next to this phone.", color = Palette.Orange)
        else if (current.soundless) Txt(NO_SOUND, color = Palette.Orange)
        else Txt("You can lock the phone or use other apps.", color = Palette.Muted)
        Btn("Stop and write the minutes", { MeetingService.stop(context) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.Stop)
    } else Panel {
        Field("What is the meeting about? (optional)", title, { title = it.take(200) })
        val start = rememberRecording(app, title) { title = "" }
        Btn("Record a meeting", start, Modifier.fillMaxWidth(), icon = Icons.Rounded.Mic)
        val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { it?.let(app::choose) }
        Btn("Use a recording you have", {
            try {
                pick.launch(arrayOf("audio/*", "application/ogg"))
            } catch (_: ActivityNotFoundException) {
                app.notify("This phone has no app to choose files with.")
            }
        }, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.AudioFile)
        Txt(
            "Works for a meeting in the room, or on a laptop next to this phone. You can also share a voice note or recording to DOIT from another app. A call on this phone can't be recorded: Android doesn't allow it. " +
                "Tell everyone that you are recording. Sarvam AI writes down what is said, and DOIT keeps the text, not the audio.",
            size = 13, color = Palette.Muted,
        )
    }

    if (sending.running) Panel { Txt("Sending the recording…") }
    else for (m in unsent) Panel(line = Palette.Orange) {
        Txt(m.title.ifEmpty { "Recorded ${dueLabel(m.startedAt, zone)}" }, weight = FontWeight.SemiBold)
        Txt(sending.error ?: if (sending.waiting) "DOIT sends this by itself once it can be reached." else "This recording is only on your phone.", color = Palette.Muted)
        Btn(if (sending.waiting) "Try now" else "Send it and write the minutes", app::sendMeetings, Modifier.fillMaxWidth())
        Btn("Delete it", { app.forgetMeeting(m.id) }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
    }
    for (r in recordings.orEmpty()) MinutesPanel(app, r, zone, busy, openChat = openChat)
    if (recordings?.isEmpty() == true && current == null) Txt("Your minutes appear here after your first recording.", color = Palette.Muted)
}

/** A shared or chosen file is only sent after a look at it: any app can hand one over. */
@Composable
private fun ChosenPanel(app: AppModel, chosen: Existing, zone: ZoneId) = Panel(line = Palette.Violet) {
    var title by rememberSaveable(chosen.file.id) { mutableStateOf(chosen.file.title) }
    Txt("Write the minutes of this recording?", size = 17, weight = FontWeight.Bold)
    Txt("${dueLabel(chosen.file.startedAt, zone)}, ${duration((chosen.file.seconds / 60).coerceAtLeast(1))}", size = 13, color = Palette.Muted)
    Field("What is it about?", title, { title = it.take(200) })
    Btn("Write the minutes", { app.sendChosen(title) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.AudioFile)
    Btn("Cancel", { app.chosen.value = null }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
}

/** With the `words` of a search, it opens at the place where they are: in the minutes, or else in what was said. */
@Composable
fun MinutesPanel(app: AppModel, r: Recording, zone: ZoneId, busy: Boolean, words: List<String> = emptyList(), openChat: () -> Unit) = Panel {
    val missing = words.filter { !r.title.contains(it, ignoreCase = true) }
    val inMinutes = missing.isNotEmpty() && missing.all { r.minutes.contains(it, ignoreCase = true) }
    var sure by remember(r.id) { mutableStateOf(false) }
    var editing by rememberSaveable(r.id) { mutableStateOf(false) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(Modifier.weight(1f)) {
            Txt(r.title, size = 17, weight = FontWeight.Bold)
            Txt("${dueLabel(r.startedAt, zone)}, ${duration((r.seconds / 60).coerceAtLeast(1))}", size = 13, color = Palette.Muted)
        }
        if (r.status == RecordingStatus.Ready && !editing) IconBtn(Icons.Rounded.Edit, "Edit ${r.title}") { editing = true }
        IconBtn(Icons.Rounded.Delete, "Delete ${r.title}", tint = Palette.Red) { sure = true }
    }
    if (sure) Btn("Delete for good", { app.change({ deleteRecording(r.id) }) }, Modifier.fillMaxWidth(), Kind.Danger, enabled = !busy, small = true)
    when (r.status) {
        RecordingStatus.Processing -> Txt("Writing the minutes. You can leave this page.", color = Palette.Muted)
        RecordingStatus.Failed -> Txt(r.error.orEmpty(), color = Palette.Red)
        RecordingStatus.Ready -> {
            if (editing) EditMinutes(app, r) { editing = false }
            else WorkText(app, r.title, r.minutes, missing.takeIf { inMinutes })
            var showSaid by rememberSaveable(r.id) { mutableStateOf(missing.isNotEmpty() && !inMinutes) }
            Btn(if (showSaid) "Hide what was said" else "Show what was said", { showSaid = !showSaid }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
            if (showSaid) Said(app, r.id, missing.takeIf { !inMinutes })
            Btn(if (busy) "Finding every promise…" else "Get it done", {
                app.change({ followUp(r.id) }) {
                    app.chat.open(it.conversationId)
                    openChat()
                }
            }, Modifier.fillMaxWidth(), icon = Icons.Rounded.Bolt, working = busy)
            Txt("Your promises become a plan. Everyone else's become a WhatsApp reminder. You approve each one.", size = 13, color = Palette.Muted)
        }
    }
}

/** Only what was changed here is sent, so a name given on another device in the meantime is kept. */
@Composable
private fun EditMinutes(app: AppModel, r: Recording, onDone: () -> Unit) {
    val scope = rememberCoroutineScope()
    val before = rememberSaveable { listOf(r.title, r.minutes) }
    var title by rememberSaveable { mutableStateOf(r.title) }
    var minutes by rememberSaveable { mutableStateOf(r.minutes) }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    Field("Title", title, { title = it.take(200) })
    Field("Minutes", minutes, { minutes = it.take(50_000) }, lines = 6, hint = "What was said stays as it is. “Get it done” reads that, not the minutes.")
    Problem(error)
    Btn("Save", {
        val changed = buildMap {
            if (title.trim() != before[0]) put("title", title.trim())
            if (minutes.trim() != before[1].trim()) put("minutes", minutes.trim())
        }
        if (changed.isEmpty()) return@Btn onDone()
        working = true
        scope.launch {
            try {
                app.api.call { editRecording(r.id, changed) }
                app.refresh()
                onDone()
            } catch (e: ApiException) {
                error = e.message
            }
            working = false
        }
    }, Modifier.fillMaxWidth(), enabled = title.isNotBlank() && minutes.isNotBlank(), working = working)
    Btn("Cancel", onDone, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !working, small = true)
}

/** Everything that was said. It can be long, so it is only loaded when someone wants to read it. */
@Composable
private fun Said(app: AppModel, id: String, words: List<String>?) {
    var said by remember(id) { mutableStateOf<Recording?>(null) }
    var chosen by remember(id) { mutableStateOf<Speaking?>(null) }
    var error by remember(id) { mutableStateOf<String?>(null) }
    var tries by remember { mutableIntStateOf(0) }
    LaunchedEffect(id, tries) {
        error = null
        try {
            said = app.api.call { recording(id) }
        } catch (e: ApiException) {
            error = e.message
        }
    }
    val r = said ?: return LoadingOr(error) { tries++ }
    if (r.speakers.isNotEmpty()) {
        Txt("Tap a speaker to give them a name.", size = 13, color = Palette.Muted)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (s in r.speakers) Btn(s.name, { chosen = s }, kind = Kind.Soft, icon = Icons.Rounded.Edit, small = true)
        }
    }
    Transcript(r.transcript.orEmpty(), words)
    chosen?.let { s -> NameSheet(app, r, s, { chosen = null }) { said = it } }
}

@Composable
private fun NameSheet(app: AppModel, r: Recording, speaker: Speaking, onClose: () -> Unit, onNamed: (Recording) -> Unit) = Sheet("Who is ${speaker.name}?", onClose) {
    val scope = rememberCoroutineScope()
    val session by app.session.collectAsState()
    var name by remember { mutableStateOf(if (speaker.isNumber) "" else speaker.name) }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    val typed = name.trim().replace(Regex("\\s+"), " ")
    val twin = r.speakers.find { it != speaker && it.name.equals(typed, ignoreCase = true) }
    if (speaker.said.isNotEmpty()) Txt("They said: “${speaker.said}”", color = Palette.Muted)
    Field("Name", name, { name = it.take(60) }, hint = twin?.let { "${it.name} is already in this meeting. Both become one person, and you can't undo that." })
    (session as? SessionState.SignedIn)?.let { me ->
        Btn("It's me", { name = me.user.fullName.take(60) }, Modifier.fillMaxWidth(), Kind.Soft, enabled = !working, small = true)
    }
    Problem(error)
    Btn("Save name", {
        working = true
        scope.launch {
            try {
                onNamed(app.api.call { nameSpeaker(r.id, body("speaker" to speaker.name, "name" to typed)) })
                app.refresh() // the minutes have the name too
                onClose()
            } catch (e: ApiException) {
                error = e.message
            }
            working = false
        }
    }, Modifier.fillMaxWidth(), enabled = typed.isNotEmpty(), working = working)
}

/** Hours of talking are too much for one text, so this is a list in a box of its own. */
@Composable
private fun Transcript(text: String, words: List<String>?) {
    val parts = remember(text) { pieces(text) }
    val found = remember(parts, words) {
        if (words == null) null
        else parts.withIndex().mapNotNull { (i, part) -> sentenceWith(part, words)?.let { Triple(i, it, words.count { w -> part.substring(it).contains(w, ignoreCase = true) }) } }.maxByOrNull { it.third }
    }
    val list = rememberLazyListState()
    val view = remember { BringIntoViewRequester() }
    var sentence by remember { mutableIntStateOf(0) } // how far down in its part it is
    var laidOut by remember { mutableStateOf(false) }
    var shown by rememberSaveable { mutableStateOf(false) }
    val margin = with(LocalDensity.current) { 120.dp.roundToPx() }
    LaunchedEffect(found, sentence, laidOut) {
        if (found == null || shown) return@LaunchedEffect
        list.scrollToItem(found.first, sentence - margin)
        view.bringIntoView()
        shown = laidOut
    }
    SelectionContainer {
        LazyColumn(
            Modifier.fillMaxWidth().bringIntoViewRequester(view).heightIn(max = 420.dp).background(Palette.Raised, RoundedCornerShape(18.dp)),
            list, PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            itemsIndexed(parts) { i, part ->
                if (i == found?.first) Marked(part, found.second, Palette.Violet.copy(alpha = 0.4f), size = 14) {
                    sentence = it
                    laidOut = true
                } else Txt(part, size = 14)
            }
        }
    }
}

/** On the home screen: the running recording, or the way to start one. */
@Composable
fun RecordEntry(open: () -> Unit) {
    val recording by MeetingService.state.collectAsState()
    val current = recording
    if (current == null) return Btn("Take meeting minutes", open, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.Mic)
    val now = rememberNow(1000)
    Btn("Recording ${timer(Duration.between(current.file.startedAt, now).seconds.coerceAtLeast(0).toDouble())}", open, Modifier.fillMaxWidth(), Kind.Danger, Icons.Rounded.Mic)
}
