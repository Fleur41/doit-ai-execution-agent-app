package com.fleur41.doit.data

import java.time.DayOfWeek
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.time.format.TextStyle
import java.time.temporal.TemporalAdjusters
import java.time.temporal.WeekFields
import java.util.Locale
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.roundToInt

fun duration(minutes: Int): String {
    val (h, m) = minutes / 60 to minutes % 60
    return if (h == 0) "$m min" else if (m == 0) "${h}h" else "${h}h ${m}m"
}

/** How much of the day's plan is done, out of 100. Null when nothing was planned. */
val DayPoint.score get() = completionRate?.let { (it * 100).roundToInt() }

/** Today's score next to yesterday's. A lower one is not called a loss, because the day is not over. */
fun comparison(today: DayPoint, yesterday: DayPoint?): String? {
    val before = yesterday?.score ?: return null
    val now = today.score ?: return "Yesterday: $before"
    return if (now > before) "+${now - before} from yesterday" else if (now == before) "Same as yesterday" else "Yesterday: $before"
}

/** The days that are over. Today would only pull the score down until its work is done. */
val Summary.finishedDays get() = trend.dropLast(1)

/** How the finished days went next to the period before, in points out of 100. Null when one of them had no plans. */
fun Summary.change(): Int? {
    val before = previousRate ?: return null
    val planned = finishedDays.sumOf { it.tasksPlanned }
    if (planned == 0) return null
    val now = finishedDays.sumOf { it.tasksCompleted } / planned.toDouble()
    return (now * 100).roundToInt() - (before * 100).roundToInt()
}

fun duration(minutes: Double) = duration(minutes.roundToInt())

fun Block.minutes() = Duration.between(startsAt, endsAt).toMinutes().toInt()

fun clockTime(at: Instant, zone: ZoneId, locale: Locale = Locale.getDefault()): String =
    DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withLocale(locale).format(at.atZone(zone))

fun LocalDate.show(pattern: String, locale: Locale = Locale.getDefault()): String =
    format(DateTimeFormatter.ofPattern(pattern, locale))

/** Monday or Sunday, or Saturday in some countries. */
fun firstWeekday(): DayOfWeek = WeekFields.of(Locale.getDefault()).firstDayOfWeek

fun startOfWeek(day: LocalDate, first: DayOfWeek = firstWeekday()): LocalDate = day.with(TemporalAdjusters.previousOrSame(first))

/** The whole weeks that cover a month, so the first and last row may show days of its neighbours. */
fun monthGrid(month: YearMonth, weekStart: DayOfWeek): List<LocalDate> {
    val first = month.atDay(1).with(TemporalAdjusters.previousOrSame(weekStart))
    val last = month.atEndOfMonth().with(TemporalAdjusters.nextOrSame(weekStart.minus(1)))
    return generateSequence(first) { it.plusDays(1) }.takeWhile { it <= last }.toList()
}

/** "Today 5:00 PM", "Tomorrow 9:00 AM" or "12 Jan, 9:00 AM". */
fun dueLabel(at: Instant, zone: ZoneId, now: Instant = Instant.now(), locale: Locale = Locale.getDefault()): String {
    val day = at.atZone(zone).toLocalDate()
    val today = now.atZone(zone).toLocalDate()
    val time = clockTime(at, zone, locale)
    return when (day) {
        today -> "Today $time"
        today.plusDays(1) -> "Tomorrow $time"
        else -> "${day.show("d MMM", locale)}, $time"
    }
}

/** A suggested deadline next to the words it was worked out from, so that a wrong one stands out. */
fun draftDue(deadline: Instant?, words: String, zone: ZoneId, now: Instant = Instant.now(), locale: Locale = Locale.getDefault()): String? = when {
    words.isEmpty() -> deadline?.let { "Due ${dueLabel(it, zone, now, locale)}" }
    deadline == null -> "No deadline, from “$words”"
    // Always with the weekday, and never "tomorrow": people compare it with what was said.
    else -> "Due ${deadline.atZone(zone).toLocalDate().show("EEE", locale)} ${dueLabel(deadline, zone, Instant.EPOCH, locale)}, from “$words”"
}

/** The heading an open task belongs under. The server sorts by deadline, so each heading comes up once. */
fun dueGroup(deadline: Instant?, now: Instant, zone: ZoneId): String {
    val today = now.atZone(zone).toLocalDate()
    val day = deadline?.atZone(zone)?.toLocalDate()
    return when {
        deadline == null || day == null -> "No deadline"
        deadline < now -> "Overdue"
        day == today -> "Today"
        day == today.plusDays(1) -> "Tomorrow"
        else -> "Later"
    }
}

/** Focus sessions come in rounds of four, with a longer rest after each round. */
const val ROUND = 4

/** How many dots to show for a day: whole rounds, with room for the next session. */
fun sessionDots(done: Int) = (done / ROUND + 1) * ROUND

fun timer(seconds: Double): String {
    val s = max(0, ceil(seconds).toInt())
    return "%02d:%02d".format(Locale.ROOT, s / 60, s % 60)
}

/** Seconds left, always derived from server timestamps so a sleeping phone cannot drift. */
fun FocusSession.remaining(now: Instant): Double {
    val elapsed = Duration.between(startedAt, pausedAt ?: now).toMillis() / 1000.0 - pausedSeconds
    return max(0.0, plannedMinutes * 60 - max(0.0, elapsed))
}

fun LocalDate.at(time: String, zone: ZoneId): Instant = atTime(LocalTime.parse(time)).atZone(zone).toInstant()

const val WEEKDAYS = "mon,tue,wed,thu,fri"

/** "mon", as the server writes it. */
val DayOfWeek.code get() = name.take(3).lowercase()

/** How often a task comes back: "daily", "weeks:2", "monthly:31" or days such as "mon,thu". The website shows the same words. */
fun repeatLabel(rule: String, locale: Locale = Locale.getDefault()): String {
    if (rule == "daily") return "Every day"
    if (rule.startsWith("weeks")) return "Every ${rule.substringAfter(':')} weeks"
    if (rule.startsWith("monthly")) return "Every month"
    if (rule == WEEKDAYS) return "Weekdays"
    val days = DayOfWeek.entries.filter { it.code in rule.split(',') }
    return "Every " + days.joinToString { it.getDisplayName(if (days.size == 1) TextStyle.FULL else TextStyle.SHORT, locale) }
}

private val CALL = Regex(
    "https://(?:meet\\.google\\.com/|(?:[\\w-]+\\.)*zoom\\.us/(?:j|my|w|s)/|teams\\.microsoft\\.com/(?:l/meetup-join|meet)/|teams\\.live\\.com/meet/|(?:[\\w-]+\\.)+webex\\.com/|meet\\.jit\\.si/)[^\\s<>\"']+",
)

/** The address of a video call that someone wrote into an event. The server knows the same ones. */
fun joinLink(text: String): String = CALL.find(text)?.value?.replace("&amp;", "&").orEmpty().take(2000)

/** The numbers of a week in words. A weaker week is not pointed out. */
fun reviewFacts(r: Review, locale: Locale = Locale.getDefault()): List<String> {
    val more = if (r.rate == null || r.previousRate == null) 0 else ((r.rate - r.previousRate) * 100).roundToInt()
    return listOfNotNull(
        r.rate?.let { "${(it * 100).roundToInt()}% of what you planned" + if (more > 0) ", $more points more than the week before" else "" },
        "${duration(r.focusMinutes)} of focus".takeIf { r.focusMinutes > 0 },
        r.bestDay?.let { "Most done on ${it.dayOfWeek.getDisplayName(TextStyle.FULL, locale)}" },
    )
}

/** Where the sentence with the most of the words is, or null when it has none of them. */
fun sentenceWith(text: String, words: List<String>): IntRange? =
    Regex("\\S[^\\n]*?(?:[.!?।]+(?=\\s|$)|(?=\\n|$))").findAll(text).map { m -> m.range to words.count { m.value.contains(it, ignoreCase = true) } }
        .filter { it.second > 0 }.maxByOrNull { it.second }?.first

/** A long text in parts that a list can show one by one: its lines, and long ones cut after a sentence or at least a word. */
fun pieces(text: String, size: Int = 1000): List<String> = text.lines().filter { it.isNotBlank() }.flatMap { line ->
    val parts = mutableListOf<String>()
    var rest = line.trim()
    while (rest.length > size) {
        val end = rest.take(size)
        val cut = Regex("[.!?।]\\s").findAll(end).lastOrNull()?.range?.last ?: end.lastIndexOf(' ').takeIf { it > 0 } ?: size
        parts += rest.take(cut).trim()
        rest = rest.drop(cut).trim()
    }
    parts + rest
}
