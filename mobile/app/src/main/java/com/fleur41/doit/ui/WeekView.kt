package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.WeekDay
import com.fleur41.doit.data.clockTime
import com.fleur41.doit.data.show
import com.fleur41.doit.data.startOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

private val COLUMN = 156.dp
private val GAP = 8.dp

/** Seven days side by side, with what is planned, due and in the calendar. It scrolls sideways and opens at today. */
@Composable
fun WeekView(app: AppModel, start: LocalDate, today: LocalDate, zone: ZoneId, pick: (LocalDate) -> Unit) {
    val loaded by app.week.collectAsState()
    val meetings by app.meetings.collectAsState()
    val end = start.plusDays(6)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        IconBtn(Icons.AutoMirrored.Rounded.KeyboardArrowLeft, "Previous week") { app.openWeek(start.minusDays(7)) }
        Txt("${start.show("d MMM")} to ${end.show("d MMM yyyy")}", Modifier.weight(1f), weight = FontWeight.Bold)
        if (today < start || today > end) Btn("This week", { app.openWeek(startOfWeek(today)) }, kind = Kind.Ghost, small = true)
        IconBtn(Icons.AutoMirrored.Rounded.KeyboardArrowRight, "Next week") { app.openWeek(start.plusDays(7)) }
    }
    val week = loaded?.takeIf { it.firstOrNull()?.day == start } ?: return Loading()
    val scroll = rememberScrollState()
    val column = with(LocalDensity.current) { (COLUMN + GAP).roundToPx() }
    LaunchedEffect(start) { scroll.scrollTo(if (today in start..end) column * (today.toEpochDay() - start.toEpochDay()).toInt() else 0) }
    val now = rememberNow(60_000)
    Row(Modifier.horizontalScroll(scroll).height(IntrinsicSize.Min), Arrangement.spacedBy(GAP)) {
        for (d in week) {
            val shape = RoundedCornerShape(20.dp)
            Column(
                Modifier.width(COLUMN).fillMaxHeight().heightIn(min = 320.dp).background(Palette.Card, shape).border(1.dp, if (d.day == today) Palette.Violet else Palette.Line, shape).padding(8.dp),
                Arrangement.spacedBy(6.dp),
            ) {
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(role = Role.Button) { pick(d.day) }.heightIn(min = 44.dp).padding(horizontal = 6.dp)
                        .semantics { contentDescription = "Open ${d.day.show("EEEE d MMMM")}" },
                    Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
                ) {
                    Txt("${d.day.dayOfMonth}", size = 18, weight = FontWeight.Bold, color = if (d.day == today) Palette.Lilac else Palette.Text)
                    Txt(if (d.day == today) "Today" else d.day.show("EEE"), size = 12, color = Palette.Muted)
                }
                for (i in items(d, meetings.orEmpty().on(d.day.atStartOfDay(zone).toInstant(), zone), zone)) WeekEntry(app, i, now)
            }
        }
    }
}

private class Item(val at: Instant, val time: String, val title: String, val color: Color, val done: Boolean = false, val link: String = "", val ends: Instant = Instant.EPOCH)

private fun items(d: WeekDay, met: List<CalendarEvent>, zone: ZoneId): List<Item> = (
    met.map { Item(if (it.allDay) Instant.EPOCH else it.startsAt, if (it.allDay) "All day" else clockTime(it.startsAt, zone), it.title, Palette.Blue, link = it.link, ends = it.endsAt) } +
        d.blocks.filter { !it.isBreak }.map { Item(it.startsAt, clockTime(it.startsAt, zone) + if (it.status == BlockStatus.Missed) " · missed" else "", it.title, Palette.Violet, it.status == BlockStatus.Completed) } +
        d.due.map { Item(it.deadline, "Due ${clockTime(it.deadline, zone)}", it.title, Palette.Orange, it.status == "completed") }
    ).sortedBy { it.at }

@Composable
private fun WeekEntry(app: AppModel, i: Item, now: Instant) = Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min).clip(RoundedCornerShape(12.dp)).background(Palette.Raised)) {
    Box(Modifier.width(3.dp).fillMaxHeight().background(i.color))
    Column(Modifier.weight(1f).padding(horizontal = 9.dp, vertical = 8.dp)) {
        Txt(i.time, size = 11, color = Palette.Muted)
        Txt(i.title, size = 13, weight = FontWeight.SemiBold, color = if (i.done) Palette.Muted else Palette.Text, style = if (i.done) Struck else TextStyle.Default)
        if (i.ends > now) JoinButton(app, i.link, i.title)
    }
}
