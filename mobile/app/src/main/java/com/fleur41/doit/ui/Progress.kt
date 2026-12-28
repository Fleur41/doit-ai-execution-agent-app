package com.fleur41.doit.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Work
import com.fleur41.doit.data.DayPoint
import com.fleur41.doit.data.Summary
import com.fleur41.doit.data.change
import com.fleur41.doit.data.comparison
import com.fleur41.doit.data.duration
import com.fleur41.doit.data.finishedDays
import com.fleur41.doit.data.score
import com.fleur41.doit.data.show
import kotlin.math.abs
import kotlin.math.roundToInt

@Composable
fun Progress(app: AppModel, work: Work, open: (String) -> Unit) = Page("Your progress", tabs = true) {
    work.week?.let { DayScore(it.today, it.trend.getOrNull(it.trend.lastIndex - 1)) }
    Btn("Review your week", { open("review") }, Modifier.fillMaxWidth(), Kind.Soft)
    val days by app.progressDays.collectAsState()
    Choice(listOf(7 to "7 days", 30 to "30 days"), days, app::openPeriod)
    val data = work.summary
    if (data == null) {
        LoadingOr(work.error, app::reload)
        return@Page
    }
    val stats = listOf(
        "${data.tasksCompleted}" to "Tasks completed",
        (data.completionRate?.let { "${(it * 100).roundToInt()}%" } ?: "–") to "Completion rate",
        duration(data.focusMinutes) to if (data.breakMinutes > 0) "Focus, ${duration(data.breakMinutes)} of breaks" else "Focus time",
        "${data.streakDays} ${if (data.streakDays == 1) "day" else "days"}" to "Streak",
    )
    for (row in stats.chunked(2)) Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        for ((value, label) in row) Column(
            Modifier.weight(1f).clip(RoundedCornerShape(22.dp)).background(Palette.Card).border(1.dp, Palette.Line, RoundedCornerShape(22.dp)).padding(18.dp),
        ) {
            Txt(value, size = 26, weight = FontWeight.Bold)
            Txt(label, size = 13, color = Palette.Muted)
        }
    }
    Trend(data)
    Bars("Focus time", data.trend, { it.focusMinutes }) { duration(it) }
    Bars("Tasks completed", data.trend, { it.tasksCompleted.toDouble() }) { "${it.roundToInt()} done" }
    val best = data.hours.maxByOrNull { it.focusMinutes }
    if (best != null && best.focusMinutes > 0) Panel(fill = Palette.Praise, line = Palette.Green.copy(alpha = 0.3f)) {
        Txt("You focus most around ${(best.hour + 11) % 12 + 1} ${if (best.hour < 12) "am" else "pm"}", weight = FontWeight.Bold)
        Txt("Keep that hour for the hardest thing on your list.", color = Palette.Muted)
    }
}

/** Today's score, and how it compares with yesterday. */
@Composable
private fun DayScore(today: DayPoint, yesterday: DayPoint?) = Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp)).background(Brush.linearGradient(Palette.Hero)).padding(20.dp),
    Arrangement.spacedBy(20.dp), Alignment.CenterVertically,
) {
    val score = today.score
    Ring(116.dp, (score ?: 0) / 100f) {
        Txt(score?.toString() ?: "–", size = 32, weight = FontWeight.Bold)
        Txt("Score", size = 12, color = Palette.Muted)
    }
    Column(Modifier.weight(1f), Arrangement.spacedBy(6.dp)) {
        Txt(today.day.show("EEE, d MMM"), size = 13, color = Palette.Lilac)
        Txt("Today's score", size = 20, weight = FontWeight.Bold)
        Txt(
            if (score == null) "Plan your day to get a score." else "${today.tasksCompleted} of ${today.tasksPlanned} tasks done, ${duration(today.focusMinutes)} of focus",
            size = 13, color = Palette.Muted,
        )
        comparison(today, yesterday)?.let {
            val color = if (it.startsWith("+")) Palette.Green else Palette.Lilac
            Txt(it, Modifier.background(color.copy(alpha = 0.14f), CircleShape).padding(horizontal = 12.dp, vertical = 4.dp), 13, FontWeight.SemiBold, color)
        }
    }
}

/** The score of each finished day as a line. Days without a plan have no score, so the line passes over them. Tap to see one day. */
@Composable
private fun Trend(data: Summary) {
    val finished = data.finishedDays
    val scored = finished.withIndex().filter { it.value.score != null }
    if (scored.size < 2) return
    var picked by remember(finished.size) { mutableIntStateOf(scored.last().index) }
    val chosen = scored.find { it.index == picked } ?: scored.last()
    val days = finished.size
    val change = data.change()
    Panel {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Txt("Daily score", weight = FontWeight.Bold)
            Txt("${chosen.value.day.show("EEE d MMM")}: ${chosen.value.score}", size = 13, color = Palette.Lilac)
        }
        if (change != null) Txt(
            (if (change == 0) "The same as in the ${data.trend.size} days before." else "${if (change > 0) "+$change" else "−${-change}"} points compared with the ${data.trend.size} days before.") + " Today counts from tomorrow.",
            size = 13, color = Palette.Muted,
        )
        Row(Modifier.height(150.dp), Arrangement.spacedBy(10.dp)) {
            Column(Modifier.fillMaxHeight(), Arrangement.SpaceBetween, Alignment.End) { for (mark in listOf("100", "50", "0")) Txt(mark, size = 11, color = Palette.Muted) }
            val said = scored.joinToString { "${it.value.day.show("d MMMM")} ${it.value.score}" }
            Canvas(
                Modifier.weight(1f).fillMaxHeight().padding(vertical = 7.dp).semantics { contentDescription = "Daily score: $said" }
                    .pointerInput(scored) {
                        detectTapGestures { at ->
                            val day = at.x / size.width * days - 0.5f
                            picked = scored.minBy { abs(it.index - day) }.index
                        }
                    },
            ) {
                // Each day has the middle of its own column, like the bars below.
                fun place(day: IndexedValue<DayPoint>) = Offset((day.index + 0.5f) * size.width / days, size.height * (1 - day.value.score!!.coerceAtMost(100) / 100f))
                for (y in listOf(0f, 0.5f, 1f)) drawLine(Palette.Line, Offset(0f, size.height * y), Offset(size.width, size.height * y), 1.dp.toPx())
                val points = scored.map(::place)
                val line = Path().apply { points.forEachIndexed { i, p -> if (i == 0) moveTo(p.x, p.y) else lineTo(p.x, p.y) } }
                val area = Path().apply {
                    addPath(line)
                    lineTo(points.last().x, size.height)
                    lineTo(points.first().x, size.height)
                    close()
                }
                drawPath(area, Brush.verticalGradient(listOf(Palette.Violet.copy(alpha = 0.28f), Color.Transparent)))
                drawPath(line, Palette.Violet, style = Stroke(2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
                val dot = place(chosen)
                drawCircle(Palette.Card, 7.dp.toPx(), dot)
                drawCircle(Palette.Violet, 5.dp.toPx(), dot)
            }
        }
        Row(Modifier.fillMaxWidth().padding(start = 32.dp), Arrangement.SpaceBetween) {
            for (p in listOf(finished.first(), finished.last())) Txt(p.day.show("d MMM"), size = 12, color = Palette.Muted)
        }
    }
}

/** One pill per day. Tap a pill for its exact value. */
@Composable
private fun Bars(title: String, points: List<DayPoint>, value: (DayPoint) -> Double, show: (Double) -> String) = Panel {
    var picked by remember(points.size) { mutableIntStateOf(points.lastIndex) }
    val max = points.maxOf(value)
    val wide = points.size <= 7
    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
        Txt(title, weight = FontWeight.Bold)
        Txt("${points[picked].day.show("EEE d MMM")}: ${show(value(points[picked]))}", size = 13, color = Palette.Lilac)
    }
    Row(horizontalArrangement = Arrangement.spacedBy(if (wide) 10.dp else 3.dp)) {
        points.forEachIndexed { i, p ->
            Column(
                Modifier.weight(1f).clickable(remember { MutableInteractionSource() }, null) { picked = i }
                    .semantics(mergeDescendants = true) { contentDescription = "${p.day.show("EEEE d MMMM")}, ${show(value(p))}" },
                Arrangement.spacedBy(8.dp), Alignment.CenterHorizontally,
            ) {
                val shape = RoundedCornerShape(14.dp)
                Box(Modifier.widthIn(max = 28.dp).fillMaxWidth().height(150.dp).clip(shape).background(if (i == picked) Palette.Picked else Palette.Raised), Alignment.BottomCenter) {
                    if (value(p) > 0) Box(Modifier.fillMaxWidth().fillMaxHeight((value(p) / max).toFloat().coerceAtLeast(0.08f)).background(Palette.Accent, shape))
                }
                if (wide) Txt(p.day.show("EEE"), size = 12, color = if (i == picked) Palette.Text else Palette.Muted)
            }
        }
    }
    if (!wide) Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
        for (p in listOf(points.first(), points.last())) Txt(p.day.show("d MMM"), size = 12, color = Palette.Muted)
    }
}
