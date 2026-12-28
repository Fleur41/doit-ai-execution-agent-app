package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.data.User
import com.fleur41.doit.data.at
import com.fleur41.doit.data.body
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.show
import com.fleur41.doit.data.startOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth

private enum class View { Day, Week, Month }

@Composable
fun Planner(app: AppModel, user: User, work: Work, busy: Boolean, openFocus: () -> Unit) {
    val zone = app.zone(user)
    val today = rememberNow(60_000).atZone(zone).toLocalDate()
    val chosen by app.plannerDay.collectAsState()
    val day = chosen ?: today
    val data = work.day?.takeIf { it.day == day }
    var asking by remember { mutableStateOf(false) }

    val calendar by app.calendar.collectAsState()
    val weekStart by app.weekStart.collectAsState()
    val pick = { d: LocalDate -> app.openDay(d.takeIf { it != today }) }

    Page("Planner", tabs = true, action = {
        if (day >= today && weekStart == null) Btn(if (data?.active == null) "Plan this day" else "Plan again", { asking = true }, small = true, enabled = !busy)
    }) {
        val month = calendar
        Choice(listOf(View.Day to "Day", View.Week to "Week", View.Month to "Month"), if (month != null) View.Month else if (weekStart != null) View.Week else View.Day) {
            if (it == View.Week) app.openWeek(startOfWeek(day)) else app.openMonth(if (it == View.Month) YearMonth.from(day) else null)
        }
        weekStart?.let { start ->
            WeekView(app, start, today, zone) {
                app.openMonth(null)
                pick(it)
            }
            return@Page
        }
        if (month == null) WeekStrip(today, day, pick) else MonthCalendar(app, month, today, day, zone, pick)
        AlsoOn(app, work, day, zone)
        if (data == null) {
            LoadingOr(work.error, app::reload)
            return@Page
        }
        if (data.proposal == null) RecoveryCard(app, data.missed, busy) { app.openDay(it.takeIf { d -> d != today }) }
        data.proposal?.let { ProposalCard(app, it, zone, busy) }
        data.active?.let {
            if (data.proposal != null) Title("Your current plan", size = 18)
            LivePlan(app, it, zone, openFocus)
            Warnings(it.warnings)
        }
        if (data.active == null && data.proposal == null) Panel {
            Txt(if (day < today) "Nothing was planned for this day." else "Nothing planned yet. DOIT can arrange your open tasks into this day.", color = Palette.Muted)
        }
    }

    if (asking) Sheet("How much time do you have?", { asking = false }) {
        Txt("Breaks are included. You'll see the plan before anything changes.", color = Palette.Muted)
        for (row in listOf(60, 120, 180, 240, 360, 480).chunked(3)) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            for (minutes in row) Btn(duration(minutes), {
                asking = false
                val start = if (day == today) Instant.now() else day.at(user.preferences.workStart, zone)
                app.change({ propose(body("available_minutes" to minutes, "start_at" to start, "busy" to app.busyTimes())) })
            }, Modifier.weight(1f), Kind.Soft)
        }
    }
}

@Composable
private fun WeekStrip(today: LocalDate, day: LocalDate, pick: (LocalDate) -> Unit) =
    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(6.dp)) {
        for (d in (-1L..6L).map(today::plusDays).let { if (day in it) it else it + day }) {
            val on = d == day
            Column(
                Modifier.width(56.dp).clip(CircleShape).background(if (on) Palette.Text else Color.Transparent)
                    .selectable(on, role = Role.Tab) { pick(d) }.padding(vertical = 12.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Txt(if (d == today) "Today" else d.show("EEE"), Modifier.clearAndSetSemantics { contentDescription = d.show("EEEE d MMMM") }, 12, FontWeight.Medium, if (on) Palette.Background else Palette.Muted)
                Txt("${d.dayOfMonth}", Modifier.clearAndSetSemantics {}, 18, FontWeight.Bold, if (on) Palette.Background else Palette.Text)
            }
        }
    }
