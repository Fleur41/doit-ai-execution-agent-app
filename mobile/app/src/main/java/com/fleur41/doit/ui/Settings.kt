package com.fleur41.doit.ui

import androidx.lifecycle.compose.LifecycleResumeEffect
import com.fleur41.doit.widget.NextWidget
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.openInBrowser
import com.fleur41.doit.data.User
import com.fleur41.doit.data.ZIP_FILE
import java.time.LocalDate

@Composable
fun Settings(app: AppModel, user: User, busy: Boolean, onBack: () -> Unit) = Page("Settings", onBack) {
    var name by remember(user.fullName) { mutableStateOf(user.fullName) }
    var sure by remember { mutableStateOf(false) }
    var prefs by remember { mutableStateOf(user.preferences) }
    Panel {
        Field("Name", name, { name = it.take(100) })
        Txt(user.email, color = Palette.Muted)
        if (name.isNotBlank() && name.trim() != user.fullName) Btn("Save name", { app.saveName(name) }, Modifier.fillMaxWidth(), Kind.Soft, enabled = !busy)
    }
    val theme by app.theme.collectAsState()
    val server by app.server.collectAsState()
    Panel {
        Txt("Appearance", weight = FontWeight.SemiBold)
        Choice(listOf(Theme.Light to "Light", Theme.Dark to "Dark", Theme.Automatic to "Automatic"), theme ?: Theme.Dark, app::useTheme)
    }
    DayForm(prefs) { prefs = it }
    Panel {
        Toggle("Read replies aloud when I speak", prefs.voiceReplies) { prefs = prefs.copy(voiceReplies = it) }
        Toggle("Send me reminders", prefs.remindersEnabled) { prefs = prefs.copy(remindersEnabled = it) }
    }
    val google by app.google.collectAsState()
    val context = LocalContext.current
    google?.let {
        val missing = listOfNotNull("sending email".takeIf { _ -> !it.canSend }, "your calendar".takeIf { _ -> !it.canSchedule }).joinToString(" and ")
        Panel {
            Txt("Gmail and Google Calendar", weight = FontWeight.SemiBold)
            it.email?.let { email -> Txt("Connected as $email") }
            Txt(
                when {
                    !it.available -> "Google is not set up on this server yet. The steps are in docs/google.md in the project."
                    it.email != null && missing.isNotEmpty() -> "Google did not allow $missing. Connect again and tick every box."
                    else -> "DOIT sends an email or adds a meeting only when you tap the button. It cannot read your email. The titles, times and places of your next two weeks of events go to the AI with each message."
                },
                size = 14, color = if (it.email != null && missing.isNotEmpty()) Palette.Orange else Palette.Muted,
            )
            if (it.available && missing.isNotEmpty()) Btn(
                if (it.email == null) "Connect Google" else "Connect again", { app.connectGoogle { url -> openInBrowser(context, url) } },
                Modifier.fillMaxWidth(), working = busy,
            )
            if (it.email != null) Btn(if (sure) "Tap again to disconnect" else "Disconnect", {
                if (sure) app.change({ disconnectGoogle() })
                sure = !sure
            }, Modifier.fillMaxWidth(), if (sure) Kind.Danger else Kind.Ghost, enabled = !busy, small = true)
        }
    }
    var canAddWidget by remember { mutableStateOf(NextWidget.canAdd(context)) }
    LifecycleResumeEffect(Unit) { // also after Android's own window for adding it
        canAddWidget = NextWidget.canAdd(context)
        onPauseOrDispose {}
    }
    if (canAddWidget) Panel {
        Txt("Home screen widget", weight = FontWeight.SemiBold)
        Txt("Your next task, with a tick and a microphone.", size = 14, color = Palette.Muted)
        Btn("Add to home screen", { NextWidget.add(context) }, Modifier.fillMaxWidth(), Kind.Soft)
    }
    Panel {
        val save = rememberSaving(app, ZIP_FILE)
        Txt("Your data", weight = FontWeight.SemiBold)
        Txt("Save a copy of all your tasks, projects, plans, meetings and conversations as one zip file. Keep it in a safe place: anyone who has it can read it.", size = 14, color = Palette.Muted)
        Btn("Save a backup", { app.change({ backup().bytes() }) { save("DOIT backup ${LocalDate.now(app.zone(user))}.zip", it) } }, Modifier.fillMaxWidth(), Kind.Soft, enabled = !busy)
    }
    Btn("Save settings", { app.savePreferences(prefs.fields()) { app.notify("Settings saved.") } }, Modifier.fillMaxWidth(), working = busy)
    Btn("Sign out", app::signOut, Modifier.fillMaxWidth(), Kind.Soft)
    Txt("Times are in ${prefs.timezone}. Connected to $server", Modifier.fillMaxWidth(), 12, color = Palette.Muted, align = TextAlign.Center)
}

@Composable
fun Toggle(label: String, on: Boolean, onChange: (Boolean) -> Unit) =
    Row(Modifier.heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange), verticalAlignment = Alignment.CenterVertically) {
        Txt(label, Modifier.weight(1f), weight = FontWeight.Medium)
        Switch(on, null, colors = SwitchDefaults.colors(checkedTrackColor = Palette.Violet, checkedThumbColor = Palette.OnAccent, uncheckedTrackColor = Palette.Raised))
    }
