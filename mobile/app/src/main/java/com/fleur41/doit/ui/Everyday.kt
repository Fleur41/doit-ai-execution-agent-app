package com.fleur41.doit.ui

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Contact
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.draftDue
import com.fleur41.doit.data.dueLabel
import java.time.Instant
import java.time.ZoneId

/** Asks for permissions, then runs `then` whatever the answer was: every action has a way to work without them. */
@Composable
fun rememberPermissions(app: AppModel, vararg names: String, then: () -> Unit): () -> Unit {
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { then() }
    return { if (names.all(app.phone::may)) then() else launcher.launch(arrayOf(*names)) }
}

/** A text, email or meeting that the agent prepared. It goes out only when the user taps the button here. */
@Composable
fun DeviceAction(app: AppModel, e: Execution, zone: ZoneId, workEnd: String, busy: Boolean, openRecorder: () -> Unit) = Panel(line = Palette.Violet) {
    var editing by remember(e.id) { mutableStateOf(false) }
    Title(e.summary, size = 17)
    val message = e.preview
    if (editing && message is Preview.AppMessage) {
        MessageEditor(message, zone, workEnd, busy, { editing = false }) { dates, text -> app.chat.editMessage(e, dates, text) { editing = false } }
        return@Panel
    }
    when (val p = e.preview) {
        is Preview.Text -> {
            val to = recipient(app, p.to, "Phone number", KeyboardType.Phone, { n -> n.count(Char::isDigit) >= 3 && n.none(Char::isLetter) }, app.phone::numbers)
            Quote(p.message)
            val send = rememberPermissions(app, Manifest.permission.SEND_SMS) { app.chat.sendText(e, to, p.message) }
            Btn("Send text", send, Modifier.fillMaxWidth(), icon = Icons.AutoMirrored.Rounded.Send, enabled = to.isNotBlank(), working = busy)
        }
        is Preview.AppMessage -> {
            // Only WhatsApp can open the chat with one person. Everywhere else, and for groups, the user picks it there.
            val direct = !p.group && p.app.replace(" ", "").startsWith("whatsapp", ignoreCase = true)
            val to = if (direct && p.to.isNotBlank()) recipient(app, p.to, "Phone number", KeyboardType.Phone, { n -> n.count(Char::isDigit) >= 3 && n.none(Char::isLetter) }, app.phone::numbers) else ""
            Quote(p.message)
            for (d in p.dates) if (d.deadline != null || d.dueWords.isNotEmpty()) Column {
                Txt(d.what, size = 14, weight = FontWeight.SemiBold)
                draftDue(d.deadline, d.dueWords, zone)?.let { Txt(it, size = 13, color = Palette.Orange) }
            }
            Txt(
                if (to.isNotBlank()) "It opens with the message filled in. You tap Send there." else "Choose ${p.to.ifBlank { "who gets it" }} in ${p.app}, then tap Send there.",
                size = 13, color = Palette.Muted,
            )
            Btn("Open in ${p.app}", { app.chat.sendIn(e, p.app, to, p.message) }, Modifier.fillMaxWidth(), icon = Icons.AutoMirrored.Rounded.Send, working = busy)
            if (p.editable && e.status == ExecutionStatus.Proposed) Btn("Edit", { editing = true }, Modifier.fillMaxWidth(), Kind.Soft, enabled = !busy, small = true)
        }
        is Preview.OpenApp -> Btn("Open ${p.app}", { app.chat.openApp(e, p.app) }, Modifier.fillMaxWidth(), working = busy)
        is Preview.Record -> {
            Txt("DOIT records what is said and writes the minutes. Tell everyone that you are recording.", size = 14, color = Palette.Muted)
            val start = rememberRecording(app, p.title) {
                app.chat.decide(e, true)
                openRecorder()
            }
            Btn("Start recording", start, Modifier.fillMaxWidth(), icon = Icons.Rounded.Mic, working = busy)
        }
        is Preview.Email -> {
            val to = recipient(app, p.to, "Email address", KeyboardType.Email, { '@' in it }, app.phone::emails)
            Txt(p.subject, weight = FontWeight.SemiBold)
            Quote(p.body)
            if (p.blanks.isNotEmpty()) Txt("Fill in before you send: ${p.blanks.joinToString()}", size = 13, color = Palette.Orange)
            if (p.google) Btn("Send email", { app.chat.withGoogle(e, to) }, Modifier.fillMaxWidth(), icon = Icons.AutoMirrored.Rounded.Send, enabled = '@' in to, working = busy)
            Btn("Open in email", { app.chat.openEmail(e, to, p.subject, p.body) }, Modifier.fillMaxWidth(), if (p.google) Kind.Soft else Kind.Primary, Icons.Rounded.Email, enabled = !busy, working = busy && !p.google)
        }
        is Preview.Meeting -> {
            Txt("${dueLabel(p.startsAt, zone)} to ${clockTime(p.endsAt, zone)}", weight = FontWeight.SemiBold)
            if (p.people.isNotEmpty()) Txt("With ${p.people.joinToString()}", color = Palette.Muted)
            if (p.place.isNotEmpty()) Txt(p.place, color = Palette.Muted)
            if (p.agenda.isNotEmpty()) Quote(p.agenda)
            if (p.conflicts.isNotEmpty()) Txt("Overlaps with ${p.conflicts.joinToString()}", size = 13, color = Palette.Orange)
            val add = rememberPermissions(app, Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR) { app.chat.addMeeting(e, p) }
            if (p.google && p.guests.isNotEmpty()) Txt("Google will email an invitation to ${p.guests.joinToString()}.", size = 13, color = Palette.Muted)
            // One button at a time: the phone usually shows the same Google calendar, and using both would add it twice.
            if (p.google) Btn(if (p.guests.isEmpty()) "Add to Google Calendar" else "Add and send invitations", { app.chat.withGoogle(e) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.CalendarMonth, working = busy)
            if (!p.google || e.status == ExecutionStatus.Failed) Btn("Add to calendar", add, Modifier.fillMaxWidth(), icon = Icons.Rounded.CalendarMonth, working = busy)
        }
        else -> Unit
    }
    if (e.status == ExecutionStatus.Failed) Txt(e.error.orEmpty(), color = Palette.Red)
    if (e.status == ExecutionStatus.Proposed) Btn("No thanks", { app.chat.decide(e, false) }, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !busy, small = true)
}

/** Corrects a message about promises. The server writes it again for other dates, unless the user changed the text. */
@Composable
private fun MessageEditor(p: Preview.AppMessage, zone: ZoneId, workEnd: String, busy: Boolean, onCancel: () -> Unit, onSave: (List<Instant?>, String?) -> Unit) {
    var dates by remember { mutableStateOf(p.dates.map { it.deadline }) }
    var text by remember { mutableStateOf(p.message) }
    val own = text.trim() != p.message.trim()
    val moved = dates != p.dates.map { it.deadline }
    fun passed(n: Int) = hasPassed(dates[n], p.dates[n].deadline)
    p.dates.forEachIndexed { n, d ->
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Txt(d.what, weight = FontWeight.SemiBold)
            DueEditor(d.what, dates[n], d.dueWords, passed(n), zone, workEnd) { due -> dates = dates.toMutableList().also { it[n] = due } }
        }
    }
    Field("Message", text, { text = it.take(2000) }, hint = messageHint(own, moved), lines = 3)
    Btn("Update message", { onSave(dates, text.trim().takeIf { own }) }, Modifier.fillMaxWidth(), enabled = !busy && text.isNotBlank() && (own || moved) && dates.indices.none(::passed), working = busy)
    Btn("Cancel", onCancel, Modifier.fillMaxWidth(), Kind.Ghost, enabled = !busy, small = true)
}

private fun messageHint(own: Boolean, moved: Boolean) = when {
    own && moved -> "Your own text is kept, so check that it says the new dates."
    own -> "Your own text is kept."
    moved -> "DOIT writes the message again with the new dates."
    else -> "Change a date, and DOIT writes the message again."
}

/** Long texts, such as minutes, scroll inside, so that the button below stays in reach. */
@Composable
private fun Quote(text: String) = Txt(
    text, Modifier.fillMaxWidth().background(Palette.Raised, RoundedCornerShape(18.dp)).heightIn(max = 260.dp).verticalScroll(rememberScrollState()).padding(16.dp), size = 14,
)

/** Turns "Mum" into a number or address from the contacts. The user always sees where the message will go. */
@Composable
private fun recipient(
    app: AppModel, to: String, label: String, keyboard: KeyboardType, isAddress: (String) -> Boolean, find: suspend (String) -> List<Contact>,
): String {
    var address by rememberSaveable(to) { mutableStateOf(if (isAddress(to)) to else "") }
    var found by remember(to) { mutableStateOf<List<Contact>?>(null) }
    var allowed by remember { mutableStateOf(app.phone.may(Manifest.permission.READ_CONTACTS)) }
    val search = rememberPermissions(app, Manifest.permission.READ_CONTACTS) { allowed = app.phone.may(Manifest.permission.READ_CONTACTS) }
    LaunchedEffect(to, allowed) {
        if (isAddress(to) || !allowed) return@LaunchedEffect
        val matches = find(to)
        found = matches
        if (address.isEmpty()) matches.singleOrNull()?.let { address = it.address }
    }
    val matches = found.orEmpty()
    if (matches.isNotEmpty()) Choice(matches.map { it.address to "${it.name} · ${it.address}" }, address) { address = it }
    else {
        if (!isAddress(to) && to.isNotBlank()) {
            if (!allowed) Btn("Find $to in my contacts", search, Modifier.fillMaxWidth(), Kind.Soft, small = true)
            else if (found != null) Txt("$to isn't in your contacts.", size = 13, color = Palette.Muted)
        }
        Field(label, address, { address = it.trim().take(200) }, keyboard = KeyboardOptions(keyboardType = keyboard))
    }
    return address
}

/** Today's meetings, or the offer to connect the calendar. */
@Composable
fun Meetings(app: AppModel, zone: ZoneId, now: Instant) {
    val meetings by app.meetings.collectAsState()
    val connect = rememberPermissions(app, Manifest.permission.READ_CALENDAR, Manifest.permission.WRITE_CALENDAR) {
        if (!app.phone.may(Manifest.permission.READ_CALENDAR)) app.notify("Calendar access is off. You can allow it in your phone's settings.")
        app.reload()
    }
    val events = meetings
    if (events == null) return Panel {
        Txt("Plan around your meetings", weight = FontWeight.SemiBold)
        Txt("Connect your calendar so DOIT can tell you what's on, find free time and keep meetings clear.", size = 14, color = Palette.Muted)
        Btn("Connect calendar", connect, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.CalendarMonth)
    }
    val today = events.on(now, zone)
    Title("Meetings today", size = 20)
    Panel {
        if (today.isEmpty()) Txt("No meetings today.", color = Palette.Muted)
        for (m in today) Row(horizontalArrangement = Arrangement.spacedBy(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Txt(if (m.allDay) "All day" else clockTime(m.startsAt, zone), Modifier.width(76.dp), 14, color = Palette.Lilac)
            Txt(m.title, Modifier.weight(1f), weight = FontWeight.SemiBold, color = if (m.endsAt < now) Palette.Muted else Palette.Text)
            if (m.endsAt > now) JoinButton(app, m.link, m.title)
        }
    }
}

fun List<CalendarEvent>.on(now: Instant, zone: ZoneId): List<CalendarEvent> {
    val start = now.atZone(zone).toLocalDate().atStartOfDay(zone)
    return filter { it.startsAt < start.plusDays(1).toInstant() && it.endsAt > start.toInstant() }
}
