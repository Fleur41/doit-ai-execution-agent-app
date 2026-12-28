package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.LANGUAGES
import com.fleur41.doit.data.Preferences
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.data.duration
import kotlinx.coroutines.launch
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val INTRO = listOf(
    "Stop planning.\nGet it done." to "Say what you need to finish and how long you have. DOIT plans it, keeps you focused, and re-plans when life happens.",
    "A day that\nfits you." to "Your tasks go around your meetings, with breaks. Nothing changes until you approve it.",
    "Meetings that\nlead somewhere." to "Record one and get the minutes, your tasks, and reminders for what others promised.",
)

/** An example, so a screen reader skips it: the text below says the same. */
@Composable
private fun SamplePlan() = Column(Modifier.clearAndSetSemantics {}, Arrangement.spacedBy(10.dp)) {
    for ((i, item) in listOf("9:00" to "Update my CV", "9:50" to "Practise for the interview", "11:00" to "Team meeting").withIndex()) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Txt(item.first, Modifier.width(44.dp), 13, FontWeight.SemiBold, Palette.Muted, TextAlign.End)
            val shape = RoundedCornerShape(18.dp)
            Box(Modifier.weight(1f).clip(shape).then(if (i == 0) Modifier.background(Palette.Accent) else Modifier.background(Palette.Raised)).padding(18.dp)) {
                Txt(item.second, weight = FontWeight.SemiBold, color = if (i == 0) Palette.OnAccent else Palette.Text)
            }
        }
    }
}

@Composable
private fun SampleMeeting() = Column(Modifier.clearAndSetSemantics {}, Arrangement.spacedBy(10.dp)) {
    Panel {
        Txt("“I'll send the budget by Friday.”", weight = FontWeight.Medium, color = Palette.Lilac)
    }
    for ((icon, text) in listOf(Icons.Rounded.CheckCircle to "Your task: send the budget, due Friday", Icons.AutoMirrored.Rounded.Send to "A message to Sam about the slides, ready to send")) Panel {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, tint = Palette.Green)
            Txt(text, Modifier.weight(1f), 14, FontWeight.Medium)
        }
    }
}

@Composable
fun Welcome(start: (creating: Boolean) -> Unit) = Backdrop {
    Column(Modifier.fillMaxSize().safeDrawingPadding().padding(28.dp)) {
        val pages = rememberPagerState { INTRO.size }
        Row(Modifier.fillMaxWidth().clearAndSetSemantics {}, Arrangement.spacedBy(6.dp)) {
            repeat(INTRO.size) { Box(Modifier.weight(1f).height(4.dp).background(if (it <= pages.currentPage) Palette.Violet else Palette.Raised, CircleShape)) }
        }
        Txt("DOIT", Modifier.padding(top = 16.dp), size = 22, weight = FontWeight.Bold)
        HorizontalPager(pages, Modifier.weight(1f), pageSpacing = 28.dp) { page ->
            val (title, text) = INTRO[page]
            Column(Modifier.fillMaxSize()) {
                Box(Modifier.weight(1f).fillMaxWidth().clipToBounds(), Alignment.Center) {
                    when (page) {
                        0 -> VoiceRing(280.dp, null, "Start") { start(true) }
                        1 -> SamplePlan()
                        else -> SampleMeeting()
                    }
                }
                Title(title, size = 34)
                Txt(text, Modifier.padding(top = 12.dp, bottom = 24.dp), 16, color = Palette.Muted)
            }
        }
        Btn("Get started", { start(true) }, Modifier.fillMaxWidth(), icon = Icons.AutoMirrored.Rounded.ArrowForward)
        Spacer(Modifier.height(8.dp))
        Btn("I already have an account", { start(false) }, Modifier.fillMaxWidth(), Kind.Ghost)
    }
}

@Composable
fun SignIn(app: AppModel, startCreating: Boolean, onBack: () -> Unit) {
    val scope = rememberCoroutineScope()
    var creating by rememberSaveable { mutableStateOf(startCreating) }
    var name by rememberSaveable { mutableStateOf("") }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var server by rememberSaveable { mutableStateOf(app.server.value) }
    var showServer by rememberSaveable { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }

    fun submit() {
        error = when {
            creating && name.isBlank() -> "Enter your name."
            !Regex("\\S+@\\S+\\.\\S+").matches(email.trim()) -> "Enter a valid email address."
            creating && password.length < 10 -> "Use at least 10 characters for the password."
            password.isEmpty() -> "Enter your password."
            else -> null
        }
        if (error != null || working) return
        working = true
        scope.launch {
            if (server != app.server.value) app.settings.setServer(server)
            val login = arrayOf<Pair<String, Any?>>("email" to email.trim(), "password" to password)
            error = if (creating) app.signIn { register(body(*login, "full_name" to name.trim(), "timezone" to ZoneId.systemDefault().id)) }
            else app.signIn { login(body(*login)) }
            working = false
        }
    }

    Page(onBack = onBack) {
        Column {
            Title(if (creating) "Create your account" else "Welcome back", size = 30)
            Txt(if (creating) "Your first plan is about a minute away." else "Sign in to pick up where you left off.", color = Palette.Muted)
        }
        if (creating) Field("Name", name, { name = it.take(100) }, keyboard = KeyboardOptions(KeyboardCapitalization.Words, imeAction = ImeAction.Next))
        Field("Email", email, { email = it }, keyboard = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Email, imeAction = ImeAction.Next))
        Field(
            "Password", password, { password = it }, hint = if (creating) "At least 10 characters." else null, mask = PasswordVisualTransformation(),
            keyboard = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password, imeAction = ImeAction.Done), onDone = KeyboardActions { submit() },
        )
        if (showServer) Field(
            "Server address", server, { server = it }, hint = "Where DOIT's backend runs, for example http://192.168.1.20:8000",
            keyboard = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Uri),
        )
        error?.let { Txt(it, Modifier.semantics { liveRegion = LiveRegionMode.Assertive }, color = Palette.Red) }
        Btn(if (creating) "Create account" else "Sign in", ::submit, Modifier.fillMaxWidth(), working = working)
        Btn(if (creating) "I already have an account" else "Create an account instead", { creating = !creating }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
        if (!showServer) Btn("Change server", { showServer = true }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
    }
}

private val CLOCK = DateTimeFormatter.ofPattern("HH:mm")
private fun minutesOf(time: String) = LocalTime.parse(time).run { hour * 60 + minute }
private fun timeOf(minutes: Int): String = LocalTime.of(minutes / 60, minutes % 60).format(CLOCK)

/** The settings the planner needs. Used for first-time setup and in Settings. */
@Composable
fun DayForm(p: Preferences, onChange: (Preferences) -> Unit) {
    val start = minutesOf(p.workStart)
    val end = minutesOf(p.workEnd)
    Panel {
        Stepper("Day starts", start, 0..(end - 60).coerceAtLeast(0), 30, ::timeOf) { onChange(p.copy(workStart = timeOf(it))) }
        Stepper("Day ends", end, (start + 60).coerceAtMost(1439)..1439, 30, ::timeOf) { onChange(p.copy(workEnd = timeOf(it))) }
        Stepper("Focus for", p.focusMinutes, 5..180, 5, ::duration) { onChange(p.copy(focusMinutes = it)) }
        Stepper("Then rest", p.breakMinutes, 0..60, 5, ::duration) { onChange(p.copy(breakMinutes = it)) }
        Stepper("Rest after every fourth", p.longBreakMinutes, 0..60, 5, ::duration) { onChange(p.copy(longBreakMinutes = it)) }
    }
    Labelled("Spoken updates in") { Choice(LANGUAGES.toList(), p.language) { onChange(p.copy(language = it)) } }
}

fun Preferences.fields() = body(
    "work_start" to workStart, "work_end" to workEnd, "focus_minutes" to focusMinutes, "break_minutes" to breakMinutes,
    "long_break_minutes" to longBreakMinutes, "auto_rounds" to autoRounds,
    "language" to language, "voice_replies" to voiceReplies, "reminders_enabled" to remindersEnabled, "onboarded" to true,
)

@Composable
fun Setup(app: AppModel, user: User, busy: Boolean) {
    var prefs by remember { mutableStateOf(user.preferences) }
    Page {
        Column {
            Title("Hi ${user.fullName.substringBefore(' ')}, how does your day run?", size = 30)
            Txt("DOIT uses this to build plans you can keep. You can change it any time.", color = Palette.Muted)
        }
        DayForm(prefs) { prefs = it }
        Btn("Start using DOIT", { app.savePreferences(prefs.fields()) }, Modifier.fillMaxWidth(), working = busy)
    }
}
