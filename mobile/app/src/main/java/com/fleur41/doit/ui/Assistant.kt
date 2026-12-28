package com.fleur41.doit.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.VolumeOff
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.PhotoCamera
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import com.fleur41.doit.data.sentenceWith
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Chat
import com.fleur41.doit.ChatState
import com.fleur41.doit.data.Message
import com.fleur41.doit.data.Photo
import com.fleur41.doit.data.User
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.followUps
import java.time.ZoneId

private val EXAMPLES = listOf(
    "I have three hours. Prepare me for an interview, update my CV and learn Python.",
    "What should I do first?",
    "I'm falling behind. Rearrange my day.",
)

@Composable
fun Assistant(app: AppModel, user: User, busy: Boolean, onBack: () -> Unit, open: (String) -> Unit) {
    val chat = app.chat
    val state by chat.state.collectAsState()
    val level by chat.recorder.level.collectAsState()
    val words by chat.words.collectAsState()
    val voiceReady by app.voiceReady.collectAsState()
    val recording = level != null
    val context = LocalContext.current

    fun listen() {
        app.speaker.stop()
        if (!chat.recorder.start()) app.notify("The microphone is busy. Try again, or type instead.")
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) listen() else app.notify("Microphone access is off. Allow it in your phone's settings, or type instead.")
    }
    fun toggleMic() = when {
        recording -> chat.finishTalking()
        context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> listen()
        else -> permission.launch(Manifest.permission.RECORD_AUDIO)
    }
    val opening = remember { chat.takeOpening() }
    var asking by rememberSaveable { mutableStateOf(opening?.photo == true) }
    PhotoSheet(app, asking, voiceReady && !state.waiting) { asking = false }
    PaperSheet(app, opening?.paper == true, voiceReady && !state.waiting)
    PageSheet(app, !state.waiting)
    LaunchedEffect(Unit) {
        if (state.conversation == null && state.blank && !state.waiting) chat.open(null)
        if (opening?.listen == true && voiceReady) toggleMic()
    }
    val talk by app.talk.collectAsState()
    LaunchedEffect(talk, voiceReady) { // right after the start, it is not known yet whether voice works
        if (!talk || !voiceReady) return@LaunchedEffect
        app.talk.value = false
        if (!recording && !state.waiting) toggleMic()
    }
    DisposableEffect(Unit) {
        onDispose {
            app.talk.value = false
            chat.recorder.stop(discard = true)
            app.speaker.stop()
        }
    }

    Backdrop {
        Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(top = 12.dp)) {
            Box(Modifier.padding(horizontal = 20.dp)) {
                TopBar("DOIT", onBack) {
                    if (!state.blank && !recording) IconBtn(Icons.Rounded.Add, "New conversation", enabled = !state.waiting) { chat.open(null) }
                }
            }
            Box(Modifier.weight(1f)) {
                if (state.opening && !recording) Loading()
                else if (state.blank || recording) Ready(state, level, words, voiceReady, ::toggleMic, chat::send, app.zone(user), chat::open)
                else Conversation(app, user, state, busy, voiceReady, open)
            }
            if (recording) Row(Modifier.fillMaxWidth().padding(20.dp), Arrangement.spacedBy(12.dp)) {
                Btn("Cancel", { chat.recorder.stop(discard = true) }, kind = Kind.Soft)
                Btn("Edit", { chat.finishTalking(edit = true) }, kind = Kind.Soft)
                Btn("Send", { chat.finishTalking() }, Modifier.weight(1f), icon = Icons.Rounded.ArrowUpward)
            } else {
                if (!state.waiting) FollowUps(followUps(state.messages), chat::send)
                Composer(chat, state, words, voiceReady, ::toggleMic, { asking = true }, opening?.text.orEmpty(), chat::send)
            }
        }
    }
}

@Composable
private fun Ready(state: ChatState, level: Float?, words: String, voiceReady: Boolean, toggleMic: () -> Unit, send: (String) -> Unit, zone: ZoneId, resume: (String) -> Unit) {
    val scroll = rememberScrollState()
    Column(
        Modifier.fillMaxSize().verticalScroll(scroll).padding(20.dp), Arrangement.spacedBy(18.dp, Alignment.CenterVertically), Alignment.CenterHorizontally,
    ) {
        val recording = level != null
        VoiceRing(250.dp, level, if (recording) "Stop and send" else "Speak to DOIT", voiceReady && !state.waiting, toggleMic)
        val title = if (recording) "Listening…" else if (state.transcribing) "Writing that down…" else if (voiceReady) "Ready to listen" else "What do you want to get done?"
        Title(title, size = 26, align = TextAlign.Center)
        if (words.isNotEmpty() && (recording || state.transcribing)) {
            LaunchedEffect(words) { scroll.animateScrollTo(scroll.maxValue) } // the newest words are at the end
            Txt(words, size = 20, weight = FontWeight.Medium, align = TextAlign.Center)
        } else Txt(
            if (recording) "Say it, and your words appear here." else (if (voiceReady) "Tap the ring to talk, or type below." else "Voice is off, so type it below.") + " Mention how much time you have.",
            color = Palette.Muted, align = TextAlign.Center,
        )
        if (recording) return@Column
        for (example in EXAMPLES) Box(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Palette.Card).border(1.dp, Palette.Line, RoundedCornerShape(16.dp))
                .clickable(!state.waiting, role = Role.Button) { send(example) }.padding(14.dp),
        ) { Txt(example, size = 14) }
        val previous = state.previous
        if (previous.isEmpty()) return@Column
        var listing by remember { mutableStateOf(false) }
        Btn("Continue your last conversation", { resume(previous[0].id) }, kind = Kind.Ghost, small = true)
        if (previous.size > 1) Btn("Past conversations", { listing = true }, kind = Kind.Ghost, small = true)
        if (listing) Sheet("Past conversations", { listing = false }) {
            Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState())) {
                for (c in previous) Column(
                    Modifier.fillMaxWidth().clickable(role = Role.Button) {
                        listing = false
                        resume(c.id)
                    }.padding(vertical = 12.dp),
                ) {
                    Txt(c.title, weight = FontWeight.SemiBold)
                    Txt(dueLabel(c.updatedAt, zone), size = 13, color = Palette.Muted)
                }
            }
        }
    }
}

@Composable
private fun Conversation(app: AppModel, user: User, state: ChatState, busy: Boolean, voiceReady: Boolean, open: (String) -> Unit) {
    val list = rememberLazyListState()
    val context = LocalContext.current
    val speaking by app.speaker.speaking.collectAsState()
    val above = if (state.more) 1 else 0 // the button
    val first = state.messages.firstOrNull()?.id
    var topmost by remember { mutableStateOf(first) }
    LaunchedEffect(first) { // older messages appeared above: stay at the same one
        val at = state.messages.indexOfFirst { it.id == topmost }
        if (at > 0) list.scrollToItem(at + above)
        topmost = first
    }
    var sentence by remember { mutableIntStateOf(0) } // how far down in its message the found sentence is
    val margin = with(LocalDensity.current) { 120.dp.roundToPx() }
    LaunchedEffect(state.messages.lastOrNull()?.id, state.sending, sentence) {
        val found = if (state.wanted == null) -1 else state.messages.indexOfFirst { it.id == state.wanted }
        if (found >= 0) return@LaunchedEffect list.scrollToItem(found + above, sentence - margin)
        // Bring the newest exchange to the top, so a long proposal is read from its beginning.
        val newest = if (state.sending != null) state.messages.size else state.messages.indexOfLast { it.role == "user" }
        if (newest >= 0) list.animateScrollToItem(newest + above)
    }
    LazyColumn(state = list, contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        if (state.more) item("earlier") {
            Box(Modifier.fillMaxWidth(), Alignment.Center) { Btn("Show earlier messages", app.chat::showEarlier, kind = Kind.Soft, working = state.loadingEarlier, small = true) }
        }
        items(state.messages, Message::id) { m ->
            if (m.role == "user" && m.id == state.messages.first().id && state.photo != null) Shown(state.photo)
            else if (m.role == "user") Said(m.content, state.words.takeIf { m.id == state.wanted }) { sentence = it } else Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Column {
                    SelectionContainer {
                        if (m.id == state.wanted) Marked(m.content, sentenceWith(m.content, state.words), Palette.Violet.copy(alpha = 0.4f), size = 16) { sentence = it }
                        else Txt(m.content, size = 16)
                    }
                    Row(Modifier.offset(x = (-12).dp)) { // lines the first icon up with the text
                        ReplyAction(Icons.Rounded.ContentCopy, "Copy") { copyText(app, context, m.content) }
                        ReplyAction(Icons.Rounded.Share, "Share") { shareText(context, m.content) }
                        if (voiceReady) ReplyAction(
                            if (speaking) Icons.AutoMirrored.Rounded.VolumeOff else Icons.AutoMirrored.Rounded.VolumeUp, if (speaking) "Stop reading" else "Read aloud",
                        ) { if (speaking) app.speaker.stop() else app.speaker.speak(m.content, user.preferences.language) }
                    }
                }
                Executions(m.executions, app, app.zone(user), user.preferences.workEnd, busy, open)
            }
        }
        state.sending?.let { sending ->
            item("sending") {
                Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    if (sending.photo == null) Said(sending.text)
                    else Shown(sending.photo)
                    if (state.error == null) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                        CircularProgressIndicator(Modifier.size(20.dp), Palette.Pink, 2.dp)
                        Txt(if (sending.photo != null) "Reading your photo…" else if (sending.paper != null) "Reading your document…" else if (sending.page != null) "Opening the page…" else "Working on it…", color = Palette.Muted)
                    } else {
                        Txt(state.error, color = Palette.Red)
                        Btn("Try again", app.chat::retry, kind = Kind.Soft, small = true)
                    }
                }
            }
        }
    }
}

@Composable
private fun ReplyAction(icon: ImageVector, label: String, onClick: () -> Unit) = Box(
    Modifier.size(44.dp).clip(CircleShape).clickable(role = Role.Button, onClick = onClick), Alignment.Center,
) { Icon(icon, label, Modifier.size(19.dp), Palette.Muted) }

/** Sent with one tap. */
@Composable
private fun FollowUps(options: List<String>, send: (String) -> Unit) {
    if (options.isEmpty()) return
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp), Arrangement.spacedBy(8.dp)) {
        for (option in options) Box(
            Modifier.clip(CircleShape).background(Palette.Card).border(1.dp, Palette.Line, CircleShape).clickable(role = Role.Button) { send(option) }
                .heightIn(min = 44.dp).padding(horizontal = 16.dp),
            Alignment.Center,
        ) { Txt(option, size = 14, weight = FontWeight.Medium, color = Palette.Lilac) }
    }
}

@Composable
private fun Shown(photo: Photo) = Box(Modifier.fillMaxWidth(), Alignment.CenterEnd) {
    Image(
        remember(photo) { photo.image.asImageBitmap() }, "Your photo",
        Modifier.heightIn(max = 280.dp).widthIn(max = 310.dp).clip(RoundedCornerShape(22.dp, 22.dp, 6.dp, 22.dp)),
    )
}

@Composable
private fun Said(text: String, words: List<String>? = null, onPlaced: (Int) -> Unit = {}) = Box(Modifier.fillMaxWidth(), Alignment.CenterEnd) {
    val bubble = Modifier.widthIn(max = 310.dp).clip(RoundedCornerShape(22.dp, 22.dp, 6.dp, 22.dp)).background(Palette.Accent).padding(horizontal = 16.dp, vertical = 12.dp)
    if (words == null) Txt(text, bubble, weight = FontWeight.Medium, color = Palette.OnAccent)
    else Marked(text, sentenceWith(text, words), Color.Black.copy(alpha = 0.35f), bubble, weight = FontWeight.Medium, color = Palette.OnAccent, onPlaced = onPlaced)
}

@Composable
private fun Composer(chat: Chat, state: ChatState, words: String, voiceReady: Boolean, toggleMic: () -> Unit, addPhoto: () -> Unit, start: String, send: (String) -> Unit) = Row(
    Modifier.padding(horizontal = 16.dp, vertical = 12.dp).fillMaxWidth().clip(RoundedCornerShape(30.dp)).background(Palette.Raised)
        .border(1.dp, Palette.Line, RoundedCornerShape(30.dp)).padding(start = if (voiceReady) 6.dp else 18.dp, end = 6.dp, top = 6.dp, bottom = 6.dp),
    Arrangement.spacedBy(8.dp), Alignment.Bottom,
) {
    val focus = LocalFocusManager.current
    var draft by rememberSaveable(stateSaver = TextFieldValue.Saver) { mutableStateOf(TextFieldValue(start, TextRange(start.length))) }
    val typed = draft.text.isNotBlank()
    val field = remember { FocusRequester() }
    LaunchedEffect(Unit) { if (start.isNotEmpty()) field.requestFocus() }
    val spoken by chat.draft.collectAsState()
    LaunchedEffect(spoken) {
        val text = listOf(draft.text.trim(), spoken ?: return@LaunchedEffect).filter { it.isNotEmpty() }.joinToString(" ").take(4000)
        draft = TextFieldValue(text, TextRange(text.length))
        chat.draft.value = null
        field.requestFocus()
    }
    if (voiceReady) Box(Modifier.size(46.dp).clip(CircleShape).clickable(!state.waiting, role = Role.Button, onClick = addPhoto), Alignment.Center) {
        Icon(Icons.Rounded.PhotoCamera, "Add a photo or a document", tint = Palette.Muted)
    }
    BasicTextField(
        draft, { if (it.text.length <= 4000) draft = it else draft = it.copy(it.text.take(4000)) },
        Modifier.weight(1f).focusRequester(field).heightIn(min = 46.dp, max = 140.dp).padding(vertical = 12.dp).semantics { contentDescription = "Message" },
        textStyle = TextStyle(fontFamily = Jakarta, fontSize = 16.sp, color = Palette.Text), cursorBrush = SolidColor(Palette.Pink),
        decorationBox = { input ->
            if (draft.text.isEmpty()) Txt(if (state.transcribing) words.ifEmpty { "Writing that down…" } else "Tell DOIT what you need to do", color = Palette.Muted)
            input()
        },
    )
    Box(
        Modifier.size(46.dp).clip(CircleShape).background(Palette.Accent).clickable(!state.waiting && (typed || voiceReady), role = Role.Button) {
            if (typed) {
                send(draft.text)
                draft = TextFieldValue()
                focus.clearFocus() // closes the keyboard, which would hide the reply
            } else toggleMic()
        },
        Alignment.Center,
    ) {
        if (state.waiting) CircularProgressIndicator(Modifier.size(20.dp), Palette.OnAccent, 2.dp)
        else if (typed) Icon(Icons.Rounded.ArrowUpward, "Send", tint = Palette.OnAccent) else Icon(Icons.Rounded.Mic, "Speak", tint = Palette.OnAccent)
    }
}
