package com.fleur41.doit.ui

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
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.User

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
    DayForm(prefs) { prefs = it }
    Panel {
        Toggle("Read replies aloud when I speak", prefs.voiceReplies) { prefs = prefs.copy(voiceReplies = it) }
        Toggle("Send me reminders", prefs.remindersEnabled) { prefs = prefs.copy(remindersEnabled = it) }
    }
    val google by app.google.collectAsState()
    google?.takeIf { it.available }?.let {
        Panel {
            Txt("Gmail and Google Calendar", weight = FontWeight.SemiBold)
            Txt(it.email?.let { email -> "Connected as $email" } ?: "Connect Google in Settings on the DOIT website. It then works here too.", size = 14, color = Palette.Muted)
            if (it.email != null) Btn(if (sure) "Tap again to disconnect" else "Disconnect", {
                if (sure) app.change({ send("DELETE", "/google") })
                sure = !sure
            }, Modifier.fillMaxWidth(), if (sure) Kind.Danger else Kind.Ghost, enabled = !busy, small = true)
        }
    }
    Btn("Save settings", { app.savePreferences(prefs.fields()) { app.notify("Settings saved.") } }, Modifier.fillMaxWidth(), working = busy)
    Btn("Sign out", app::signOut, Modifier.fillMaxWidth(), Kind.Soft)
    Txt("Times are in ${prefs.timezone}. Connected to ${app.api.server}", Modifier.fillMaxWidth(), 12, color = Palette.Muted, align = TextAlign.Center)
}

@Composable
private fun Toggle(label: String, on: Boolean, onChange: (Boolean) -> Unit) =
    Row(Modifier.heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange), verticalAlignment = Alignment.CenterVertically) {
        Txt(label, Modifier.weight(1f), weight = FontWeight.Medium)
        Switch(on, null, colors = SwitchDefaults.colors(checkedTrackColor = Palette.Violet, checkedThumbColor = Palette.Text, uncheckedTrackColor = Palette.Raised))
    }
