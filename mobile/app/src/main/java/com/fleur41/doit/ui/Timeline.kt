package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Coffee
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.EventRepeat
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.Plan
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.minutes
import com.fleur41.doit.data.show
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

val Struck = TextStyle(textDecoration = TextDecoration.LineThrough)

/** Blocks of several days get a heading per day. */
@Composable
fun Timeline(blocks: List<Block>, zone: ZoneId, onFocus: ((Block) -> Unit)? = null, onSkip: ((Block) -> Unit)? = null) {
    val days = blocks.groupBy { it.startsAt.atZone(zone).toLocalDate() }
    if (days.size < 2) return DayList(blocks, zone, onFocus, onSkip)
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        for ((day, own) in days) {
            Txt(day.show("EEEE d MMMM"), size = 14, weight = FontWeight.Bold, color = Palette.Lilac)
            DayList(own, zone, onFocus, onSkip)
        }
    }
}

/** The day as a list. The block happening now is filled in violet. */
@Composable
private fun DayList(blocks: List<Block>, zone: ZoneId, onFocus: ((Block) -> Unit)?, onSkip: ((Block) -> Unit)?) {
    val now = rememberNow(30_000)
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        val line = nowAbove(blocks, now)
        blocks.forEachIndexed { i, b ->
            if (i == line) NowLine(clockTime(now, zone))
            if (b.isBreak) Row(Modifier.padding(start = 68.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
                Icon(Icons.Rounded.Coffee, null, Modifier.size(16.dp), Palette.Muted)
                Txt("${duration(b.minutes())} break", size = 13, color = Palette.Muted)
            } else BlockRow(b, zone, b.status == BlockStatus.Scheduled && b.startsAt <= now && now < b.endsAt, onFocus, onSkip)
        }
    }
}

/** The block that the line for the present moment goes above: between two blocks, once the day has begun. Null when a block is on now. */
fun nowAbove(blocks: List<Block>, now: Instant): Int? {
    if (blocks.any { it.startsAt <= now && now < it.endsAt }) return null
    return blocks.indexOfFirst { it.startsAt > now }.takeIf { it > 0 }
}

/** Where the day is, in the gap between two blocks. */
@Composable
private fun NowLine(time: String) = Row(Modifier.fillMaxWidth().clearAndSetSemantics { contentDescription = "Now, $time" }, Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
    Txt("Now", Modifier.width(48.dp), 12, FontWeight.Bold, Palette.Pink, TextAlign.End)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).background(Palette.Pink, CircleShape))
        Box(Modifier.fillMaxWidth().height(2.dp).background(Palette.Pink))
    }
}

@Composable
private fun BlockRow(b: Block, zone: ZoneId, current: Boolean, onFocus: ((Block) -> Unit)?, onSkip: ((Block) -> Unit)?) {
    val (clock, half) = clockTime(b.startsAt, zone).split(' ', '\u202f', '\u00a0').let { it[0] to it.getOrNull(1) }
    val shape = RoundedCornerShape(18.dp)
    val scheduled = b.status == BlockStatus.Scheduled
    val fill = when {
        current -> Modifier.background(Palette.Accent)
        b.status == BlockStatus.Missed -> Modifier.border(1.dp, Palette.Orange.copy(alpha = 0.6f), shape)
        else -> Modifier.background(Palette.Raised)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Column(Modifier.width(48.dp).padding(top = 12.dp), horizontalAlignment = Alignment.End) {
            Txt(clock, size = 13, weight = FontWeight.SemiBold)
            if (half != null) Txt(half, size = 11, color = Palette.Muted)
        }
        Row(Modifier.fillMaxWidth().clip(shape).then(fill).height(IntrinsicSize.Min), verticalAlignment = Alignment.CenterVertically) {
            val accent = if (scheduled && !current) SolidColor(Palette.Violet) else SolidColor(androidx.compose.ui.graphics.Color.Transparent)
            Box(Modifier.width(3.dp).fillMaxHeight().padding(vertical = 12.dp).background(accent, RoundedCornerShape(3.dp)))
            Column(Modifier.weight(1f).padding(start = 13.dp, top = 12.dp, bottom = 10.dp)) {
                val done = b.status == BlockStatus.Completed
                Txt(b.title, weight = FontWeight.SemiBold, color = if (current) Palette.OnAccent else if (done) Palette.Muted else Palette.Text, style = if (done) Struck else TextStyle.Default)
                val (note, tint) = when {
                    current -> " · now" to Palette.OnAccent
                    done -> " · done" to Palette.Green
                    b.status == BlockStatus.Missed -> " · missed" to Palette.Orange
                    else -> "" to Palette.Muted
                }
                Txt(duration(b.minutes()) + note, size = 13, color = tint)
                if (scheduled && onSkip != null) Box(
                    Modifier.heightIn(min = 40.dp).clickable(role = Role.Button) { onSkip(b) }.semantics { contentDescription = "Can't do ${b.title}" },
                    Alignment.CenterStart,
                ) { Txt("Can't do it", size = 13, weight = FontWeight.SemiBold, color = if (current) Palette.OnAccent else Palette.Lilac) }
            }
            if (scheduled && onFocus != null) IconBtn(Icons.Rounded.PlayArrow, "Focus on ${b.title}", Modifier.padding(end = 12.dp), fill = Palette.Background.copy(alpha = 0.45f)) { onFocus(b) }
        }
    }
}

@Composable
fun Warnings(items: List<String>) {
    for (w in items) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Icon(Icons.Rounded.ErrorOutline, null, Modifier.size(18.dp), Palette.Orange)
        Txt(w, size = 13)
    }
}

/** The active plan with its two actions: start focusing, or admit it is not going to happen. */
@Composable
fun LivePlan(app: AppModel, plan: Plan, zone: ZoneId, openFocus: () -> Unit) = Timeline(
    plan.blocks, zone,
    onFocus = { app.startFocus(it.taskId, then = openFocus) },
    onSkip = { b -> app.change({ skipBlock(b.id!!) }) },
)

@Composable
fun ProposalCard(app: AppModel, plan: Plan, zone: ZoneId, busy: Boolean) = Panel(line = Palette.Violet) {
    fun decide(action: String) = app.change({ decidePlan(plan.id, action) }) {
        if (action == "approve") app.notify("Your plan is set.")
    }
    Column {
        Title("Suggested plan", size = 18)
        Txt("${plan.reason.ifEmpty { "Built for ${duration(plan.availableMinutes)}." }} Nothing changes until you approve it.", size = 13, color = Palette.Muted)
    }
    Timeline(plan.blocks, zone)
    Warnings(plan.warnings)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Approve plan", { decide("approve") }, Modifier.weight(1f), enabled = !busy)
        Btn("Dismiss", { decide("reject") }, kind = Kind.Ghost, enabled = !busy)
    }
}

@Composable
fun RecoveryCard(app: AppModel, missed: List<Block>, busy: Boolean, openPlanner: (LocalDate) -> Unit) {
    if (missed.isEmpty()) return
    val titles = missed.map { it.title }.distinct()
    Panel(line = Palette.Orange.copy(alpha = 0.5f)) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Icons.Rounded.EventRepeat, null, tint = Palette.Orange)
            Column {
                Txt(if (titles.size == 1) "${titles[0]} slipped" else "${titles.size} tasks slipped", weight = FontWeight.Bold)
                Txt("DOIT can find a new time that fits around the rest.", size = 13, color = Palette.Muted, align = TextAlign.Start)
            }
        }
        Btn("Find a new time", { app.change({ recover(com.fleur41.doit.data.body("available_minutes" to null, "busy" to app.busyTimes())) }) { openPlanner(it.planDate) } }, Modifier.fillMaxWidth(), enabled = !busy)
    }
}
