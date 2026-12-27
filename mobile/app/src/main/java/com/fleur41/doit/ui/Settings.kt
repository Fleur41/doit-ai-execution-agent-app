package com.fleur41.doit.ui

import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material3.Icon
import androidx.compose.runtime.rememberCoroutineScope
import com.fleur41.doit.data.Restored
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.openBackup
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import kotlinx.coroutines.launch
import okhttp3.MultipartBody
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
    YourData(app, user, busy)
    Btn("Save settings", { app.savePreferences(prefs.fields()) { app.notify("Settings saved.") } }, Modifier.fillMaxWidth(), working = busy)
    Account(app)
    Btn("Sign out", app::signOut, Modifier.fillMaxWidth(), Kind.Soft)
    Txt("Times are in ${prefs.timezone}. Connected to $server", Modifier.fillMaxWidth(), 12, color = Palette.Muted, align = TextAlign.Center)
}

@Composable
fun Toggle(label: String, on: Boolean, onChange: (Boolean) -> Unit) =
    Row(Modifier.heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange), verticalAlignment = Alignment.CenterVertically) {
        Txt(label, Modifier.weight(1f), weight = FontWeight.Medium)
        Switch(on, null, colors = SwitchDefaults.colors(checkedTrackColor = Palette.Violet, checkedThumbColor = Palette.OnAccent, uncheckedTrackColor = Palette.Raised))
    }

/** Saving everything as one file, and putting it back. */
@Composable
private fun YourData(app: AppModel, user: User, busy: Boolean) = Panel {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val zone = app.zone(user)
    val save = rememberSaving(app, ZIP_FILE)
    var chosen by remember { mutableStateOf<Pair<MultipartBody.Part, Restored>?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch {
            val file = try {
                openBackup(context, uri)
            } catch (_: Exception) { // whatever the other app's storage throws
                return@launch app.notify("DOIT can't open that file.")
            }
            app.change({ restore("check", file) }) { chosen = file to it }
        }
    }
    Txt("Your data", weight = FontWeight.SemiBold)
    Txt("Save a copy of all your tasks, projects, plans, meetings and conversations as one zip file. Keep it in a safe place: anyone who has it can read it.", size = 14, color = Palette.Muted)
    Btn("Save a backup", { app.change({ backup().bytes() }) { save("DOIT backup ${LocalDate.now(zone)}.zip", it) } }, Modifier.fillMaxWidth(), Kind.Soft, enabled = !busy)
    Btn("Restore a backup", {
        try {
            pick.launch(arrayOf(ZIP_FILE, "application/json", "application/octet-stream", "application/x-zip-compressed"))
        } catch (_: ActivityNotFoundException) {
            app.notify("This phone has no app to choose files with.")
        }
    }, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !busy)
    chosen?.let { (file, found) ->
        val close = { chosen = null }
        Sheet(if (found.adds.isEmpty()) "Everything is here already" else "Restore this backup?", close) {
            val made = "Made: ${dueLabel(found.madeAt, zone)}."
            if (found.adds.isEmpty()) Txt("$made It has nothing that is missing.", color = Palette.Muted)
            else {
                Txt("$made DOIT adds what is missing. What you have now is not changed or removed.", color = Palette.Muted)
                for (what in found.adds) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Add, null, Modifier.size(20.dp), Palette.Green)
                    Txt(what)
                }
                if (found.kept > 0) Txt(if (found.kept == 1) "1 thing from the backup stays as it is here." else "${found.kept} things from the backup stay as they are here.", size = 13, color = Palette.Muted)
                Btn("Restore", {
                    app.change({ restore("restore", file) }) {
                        close()
                        app.notify("Your backup is restored.")
                    }
                }, Modifier.fillMaxWidth(), working = busy)
            }
            Btn(if (found.adds.isEmpty()) "Close" else "Cancel", close, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !busy)
        }
    }
}

private enum class AccountStep { Password, Delete }

@Composable
private fun Account(app: AppModel) = Panel {
    var step by remember { mutableStateOf<AccountStep?>(null) }
    Txt("Password and account", weight = FontWeight.SemiBold)
    Btn("Change password", { step = AccountStep.Password }, Modifier.fillMaxWidth(), Kind.Soft)
    Btn("Delete account", { step = AccountStep.Delete }, Modifier.fillMaxWidth(), Kind.Danger)
    when (step) {
        AccountStep.Password -> PasswordSheet(app) { step = null }
        AccountStep.Delete -> DeleteSheet(app) { step = null }
        null -> Unit
    }
}

/** Errors show in the sheet, because it covers the usual notices. */
@Composable
internal fun Problem(text: String?) {
    if (text != null) Txt(text, Modifier.semantics { liveRegion = LiveRegionMode.Assertive }, color = Palette.Red)
}

private val SECRET = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password)

@Composable
private fun PasswordSheet(app: AppModel, onClose: () -> Unit) = Sheet("Change your password", onClose) {
    val scope = rememberCoroutineScope()
    var current by remember { mutableStateOf("") }
    var new by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    Txt("You stay signed in here. Your other devices have to sign in again.", color = Palette.Muted)
    Field("Current password", current, { current = it.take(128) }, mask = PasswordVisualTransformation(), keyboard = SECRET)
    Field("New password", new, { new = it.take(128) }, hint = "At least 10 characters.", mask = PasswordVisualTransformation(), keyboard = SECRET)
    Problem(error)
    Btn("Change password", {
        working = true
        scope.launch {
            error = app.changePassword(current, new)
            working = false
            if (error == null) onClose()
        }
    }, Modifier.fillMaxWidth(), enabled = current.isNotEmpty() && new.trim().length >= 10, working = working)
}

@Composable
private fun DeleteSheet(app: AppModel, onClose: () -> Unit) = Sheet("Delete your account?", onClose) {
    val scope = rememberCoroutineScope()
    var password by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    Txt("All your tasks, projects, plans, meetings and conversations are deleted for good, on every device. This can't be undone. To keep a copy, save a backup first.", color = Palette.Muted)
    Field("Your password", password, { password = it.take(128) }, mask = PasswordVisualTransformation(), keyboard = SECRET)
    Problem(error)
    Btn("Delete for good", {
        working = true
        scope.launch {
            error = app.deleteAccount(password)
            working = false
        }
    }, Modifier.fillMaxWidth(), Kind.Danger, enabled = password.isNotEmpty(), working = working)
    Btn("Keep my account", onClose, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !working)
}
