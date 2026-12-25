package com.fleur41.doit.data

import java.time.Instant
import java.time.ZoneId

/** One thing to do now, and why. */
data class Suggestion(val taskId: String, val title: String, val minutes: Int, val why: String)

/**
 * What the plan says comes first. When nothing is left in it, the server's most important task does.
 * Nothing is suggested while a plan still needs a decision, because that comes before any work.
 */
fun suggest(day: PlanDay?, next: Task?, hours: List<HourPoint>, focusMinutes: Int, now: Instant, zone: ZoneId): Suggestion? {
    if (day == null || day.proposal != null || day.missed.isNotEmpty()) return null
    val block = day.active?.blocks.orEmpty()
        .filter { !it.isBreak && it.taskId != null && it.status == BlockStatus.Scheduled && it.endsAt > now }.minByOrNull { it.startsAt }
    val best = hours.maxByOrNull { it.focusMinutes }?.takeIf { it.focusMinutes > 0 }
    val goodHour = if (best?.hour == now.atZone(zone).hour) " You usually focus best around now." else ""
    fun length(minutes: Int) = minutes.coerceIn(5, focusMinutes.coerceAtLeast(5))
    return when {
        block != null -> {
            val why = if (block.startsAt <= now) "In your plan until ${clockTime(block.endsAt, zone)}."
            else "Next in your plan, at ${clockTime(block.startsAt, zone)}. You can start early."
            Suggestion(block.taskId!!, block.title, length(block.minutes()), why + goodHour)
        }
        next != null -> Suggestion(next.id, next.title, length(next.estimatedMinutes), reason(next, now, zone) + goodHour)
        else -> null
    }
}

private fun reason(task: Task, now: Instant, zone: ZoneId): String {
    val today = now.atZone(zone).toLocalDate()
    val due = task.deadline?.atZone(zone)?.toLocalDate()
    return when {
        task.deadline != null && task.deadline < now -> "The deadline has passed, so it comes first."
        task.deadline != null && due == today -> "Due today at ${clockTime(task.deadline, zone)}."
        due == today.plusDays(1) -> "Due tomorrow."
        task.priority >= Priority.High -> "${task.priority.name} priority."
        else -> "First on your list."
    }
}
