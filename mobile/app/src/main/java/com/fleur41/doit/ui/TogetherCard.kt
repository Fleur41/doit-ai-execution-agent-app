package com.fleur41.doit.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.dueLabel
import com.fleur41.doit.data.duration
import java.time.ZoneId

private val HEADINGS = listOf("add" to "To add", "change" to "To change", "remove" to "To remove")

/** What a message suggests. Several things that can be confirmed together share one card. */
@Composable
fun Executions(all: List<Execution>, app: AppModel, zone: ZoneId, workEnd: String, busy: Boolean, open: (String) -> Unit) {
    var apart by rememberSaveable { mutableStateOf(false) }
    val waiting = all.filter { it.group != null && it.status == ExecutionStatus.Proposed }
    val together = if (apart || waiting.size < 2) emptyList() else waiting
    for (e in all - together.toSet()) ExecutionCard(e, app, zone, workEnd, busy, open)
    if (together.isNotEmpty()) TogetherCard(together, app, zone, busy) { apart = true }
}

@Composable
private fun TogetherCard(items: List<Execution>, app: AppModel, zone: ZoneId, busy: Boolean, onApart: () -> Unit) = Panel(line = Palette.Violet) {
    var off by rememberSaveable { mutableStateOf(emptyList<String>()) }
    val chosen = items.filter { it.id !in off }
    for ((group, heading) in HEADINGS) {
        val own = items.filter { it.group == group }
        if (own.isEmpty()) continue
        Txt(heading, size = 14, weight = FontWeight.Bold, color = if (group == "remove") Palette.Red else Palette.Lilac)
        for (e in own) {
            val on = e.id !in off
            Row(
                Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, !busy, Role.Checkbox) { off = if (it) off - e.id else off + e.id },
                Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
            ) {
                Checkbox(on, null, enabled = !busy, colors = CheckboxDefaults.colors(checkedColor = Palette.Violet, uncheckedColor = Palette.Muted, checkmarkColor = Palette.OnAccent))
                Column(Modifier.weight(1f)) {
                    Txt(e.summary, weight = FontWeight.SemiBold)
                    e.preview?.let { detail(it, zone) }?.takeIf { it.isNotEmpty() }?.let { Txt(it, size = 13, color = Palette.Muted) }
                    val clashes = (e.preview as? Preview.Meeting)?.conflicts ?: (e.preview as? Preview.MeetingMove)?.conflicts
                    if (!clashes.isNullOrEmpty()) Txt("Overlaps with ${clashes.joinToString()}", size = 13, color = Palette.Orange)
                }
            }
        }
    }
    Btn(
        if (chosen.size == items.size) "Confirm all ${items.size}" else "Confirm ${chosen.size}", { app.chat.decideTogether(chosen, items - chosen.toSet()) },
        Modifier.fillMaxWidth(), enabled = chosen.isNotEmpty(), working = busy,
    )
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Show each one", onApart, Modifier.weight(1f), Kind.Soft, enabled = !busy, small = true)
        Btn("No thanks", { app.chat.decideTogether(emptyList(), items) }, Modifier.weight(1f), Kind.Ghost, enabled = !busy, small = true)
    }
}

/** The one line that tells suggestions apart. "Show each one" has the rest. The website says the same. */
internal fun detail(p: Preview, zone: ZoneId): String {
    fun names(blocks: List<Block>) = blocks.filter { !it.isBreak }.map { it.title }.distinct().joinToString()
    return when (p) {
        is Preview.Drafts -> p.tasks.joinToString { it.title }
        is Preview.NewTask -> listOfNotNull(
            duration(p.task.draft.estimatedMinutes), p.task.draft.deadline?.let { "due ${dueLabel(it, zone)}" }, p.task.remindAt?.let { "reminder ${dueLabel(it, zone)}" },
        ).joinToString()
        is Preview.Meeting -> dueLabel(p.startsAt, zone) + if (p.guests.isEmpty()) "" else ", invites ${p.guests.joinToString()}"
        is Preview.MeetingMove -> "${dueLabel(p.before.startsAt, zone)} → ${dueLabel(p.startsAt, zone)}"
        is Preview.MeetingCancel -> (if (p.allDay) "All day" else dueLabel(p.startsAt, zone)) + if (p.mine && p.guests > 0) ", guests are told" else ""
        is Preview.Changes -> p.after.keys.joinToString { if (it == "remind_at") "reminder" else it.replace('_', ' ') }
        is Preview.Days -> names(p.blocks)
        is Preview.DayPlan -> names(p.plan.blocks)
        is Preview.Delete -> "This can't be undone."
        else -> ""
    }
}
