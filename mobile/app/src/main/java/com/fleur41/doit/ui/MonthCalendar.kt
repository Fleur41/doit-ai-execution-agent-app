package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.firstWeekday
import com.fleur41.doit.data.monthGrid
import com.fleur41.doit.data.show
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
import java.time.ZoneId

/** A whole month. Dots show what is on a day: planned work, deadlines and meetings. */
@Composable
fun MonthCalendar(app: AppModel, month: YearMonth, today: LocalDate, day: LocalDate, zone: ZoneId, pick: (LocalDate) -> Unit) = Panel {
    val marks by app.marks.collectAsState()
    val meetings by app.meetings.collectAsState()
    val days = monthGrid(month, firstWeekday())
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        IconBtn(Icons.AutoMirrored.Rounded.KeyboardArrowLeft, "Previous month") { app.openMonth(month.minusMonths(1)) }
        Title(month.atDay(1).show("LLLL yyyy"), Modifier.weight(1f), 17, TextAlign.Center)
        IconBtn(Icons.AutoMirrored.Rounded.KeyboardArrowRight, "Next month") { app.openMonth(month.plusMonths(1)) }
    }
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row {
            for (d in days.take(7)) Txt(d.show("EEEEE"), Modifier.weight(1f).clearAndSetSemantics {}, 12, FontWeight.SemiBold, Palette.Muted, TextAlign.Center)
        }
        for (week in days.chunked(7)) Row {
            for (d in week) {
                val mark = marks[d]
                val met = meetings.orEmpty().on(d.atStartOfDay(zone).toInstant(), zone).size
                val on = d == day
                val said = listOfNotNull(
                    d.show("EEEE d MMMM"), "today".takeIf { d == today }, mark?.planned?.takeIf { it > 0 }?.let { "$it planned" },
                    mark?.due?.takeIf { it > 0 }?.let { "$it due" }, met.takeIf { it > 0 }?.let { if (it == 1) "1 meeting" else "$it meetings" },
                ).joinToString()
                Box(
                    Modifier.weight(1f).height(48.dp).selectable(on, role = Role.Tab) {
                        if (YearMonth.from(d) != month) app.openMonth(YearMonth.from(d))
                        pick(d)
                    }.semantics { contentDescription = said },
                    Alignment.Center,
                ) {
                    val shape = Modifier.size(44.dp).clip(CircleShape)
                    Column(
                        if (on) shape.background(Palette.Accent) else if (d == today) shape.border(1.dp, Palette.Violet, CircleShape) else shape,
                        Arrangement.Center, Alignment.CenterHorizontally,
                    ) {
                        val color = if (on) Palette.OnAccent else if (YearMonth.from(d) == month) Palette.Text else Palette.Muted.copy(alpha = 0.5f)
                        Txt("${d.dayOfMonth}", Modifier.clearAndSetSemantics {}, 15, if (on || d == today) FontWeight.Bold else FontWeight.Medium, color)
                        Row(Modifier.height(5.dp), Arrangement.spacedBy(3.dp)) {
                            if ((mark?.planned ?: 0) > 0) Dot(if (on) Palette.OnAccent else Palette.Lilac)
                            if ((mark?.due ?: 0) > 0) Dot(if (on) Palette.OnAccent else Palette.Orange)
                            if (met > 0) Dot(if (on) Palette.OnAccent else Palette.Blue)
                        }
                    }
                }
            }
        }
    }
    Row(Modifier.fillMaxWidth().height(44.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
        for ((color, label) in listOf(Palette.Lilac to "Planned", Palette.Orange to "Due", Palette.Blue to "Meeting")) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                Dot(color)
                Txt(label, size = 12, color = Palette.Muted)
            }
        }
        Box(Modifier.weight(1f), Alignment.CenterEnd) {
            if (day != today || month != YearMonth.from(today)) Btn("Today", {
                app.openMonth(YearMonth.from(today))
                pick(today)
            }, kind = Kind.Ghost, small = true)
        }
    }
}

@Composable
private fun Dot(color: Color) = Box(Modifier.size(5.dp).background(color, CircleShape))

/** Deadlines and meetings of the chosen day, which its plan does not show. */
@Composable
fun AlsoOn(app: AppModel, work: Work, day: LocalDate, zone: ZoneId) {
    val meetings by app.meetings.collectAsState()
    val met = meetings.orEmpty().on(day.atStartOfDay(zone).toInstant(), zone)
    val due = work.open.orEmpty().filter { it.deadline?.atZone(zone)?.toLocalDate() == day }
    if (met.isEmpty() && due.isEmpty()) return
    Panel {
        for (m in met) Entry(Palette.Blue, if (m.allDay) "All day" else clockTime(m.startsAt, zone), m.title) { if (m.endsAt > Instant.now()) JoinButton(app, m.link, m.title) }
        for (t in due) Entry(Palette.Orange, "Due ${clockTime(t.deadline!!, zone)}", t.title)
    }
}

@Composable
private fun Entry(color: Color, time: String, title: String, action: @Composable () -> Unit = {}) = Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
    Dot(color)
    Txt(time, Modifier.width(92.dp), 13, color = Palette.Muted)
    Txt(title, Modifier.weight(1f), weight = FontWeight.SemiBold)
    action()
}
