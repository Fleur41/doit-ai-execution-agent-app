package com.fleur41.doit.data

import com.squareup.moshi.Json
import com.squareup.moshi.JsonAdapter
import com.squareup.moshi.JsonClass
import com.squareup.moshi.JsonReader
import com.squareup.moshi.JsonWriter
import com.squareup.moshi.Moshi
import com.squareup.moshi.adapter
import com.squareup.moshi.adapters.PolymorphicJsonAdapterFactory
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime

private object InstantAdapter : JsonAdapter<Instant>() {
    override fun fromJson(reader: JsonReader): Instant = OffsetDateTime.parse(reader.nextString()).toInstant()
    override fun toJson(writer: JsonWriter, value: Instant?) { writer.value(value?.toString()) }
}

private object DateAdapter : JsonAdapter<LocalDate>() {
    override fun fromJson(reader: JsonReader): LocalDate = LocalDate.parse(reader.nextString())
    override fun toJson(writer: JsonWriter, value: LocalDate?) { writer.value(value?.toString()) }
}

/** Reads and writes the backend's JSON. Fields that this version does not know yet are ignored. */
val moshi: Moshi = Moshi.Builder()
    .add(Instant::class.java, InstantAdapter.nullSafe())
    .add(LocalDate::class.java, DateAdapter.nullSafe())
    .add(
        PolymorphicJsonAdapterFactory.of(Preview::class.java, "type")
            .withSubtype(Preview.Drafts::class.java, "drafts")
            .withSubtype(Preview.DayPlan::class.java, "plan")
            .withSubtype(Preview.Days::class.java, "days")
            .withSubtype(Preview.NewTask::class.java, "task")
            .withSubtype(Preview.Changes::class.java, "changes")
            .withSubtype(Preview.Text::class.java, "text")
            .withSubtype(Preview.AppMessage::class.java, "app_message")
            .withSubtype(Preview.OpenApp::class.java, "open_app")
            .withSubtype(Preview.Record::class.java, "record")
            .withSubtype(Preview.Email::class.java, "email")
            .withSubtype(Preview.Meeting::class.java, "meeting")
            .withSubtype(Preview.MeetingMove::class.java, "meeting_move")
            .withSubtype(Preview.MeetingCancel::class.java, "meeting_cancel")
            .withSubtype(Preview.Delete::class.java, "delete"),
    )
    .build()

@OptIn(ExperimentalStdlibApi::class)
inline fun <reified T> T.toJson(): String = moshi.adapter<T>().serializeNulls().toJson(this)

/** Null when the text cannot be read, for example because an older version of the app wrote it. */
@OptIn(ExperimentalStdlibApi::class)
inline fun <reified T> fromJson(text: String): T? = runCatching { moshi.adapter<T>().fromJson(text) }.getOrNull()

/** A JSON object. Property names are written exactly as the backend expects them. */
typealias Fields = Map<String, Any?>

fun body(vararg fields: Pair<String, Any?>): Fields = mapOf(*fields)

@JsonClass(generateAdapter = true)
data class Preferences(
    val timezone: String,
    val language: String,
    @Json(name = "work_start") val workStart: String,
    @Json(name = "work_end") val workEnd: String,
    @Json(name = "focus_minutes") val focusMinutes: Int,
    @Json(name = "break_minutes") val breakMinutes: Int,
    @Json(name = "voice_replies") val voiceReplies: Boolean,
    @Json(name = "reminders_enabled") val remindersEnabled: Boolean,
    val onboarded: Boolean,
    @Json(name = "long_break_minutes") val longBreakMinutes: Int = 15, // after every fourth session
    @Json(name = "auto_rounds") val autoRounds: Boolean = false, // breaks and the next sessions start by themselves
)

@JsonClass(generateAdapter = true)
data class User(val id: String, val email: String, @Json(name = "full_name") val fullName: String, val preferences: Preferences)

@JsonClass(generateAdapter = true)
data class Session(@Json(name = "access_token") val accessToken: String, val user: User)

@JsonClass(generateAdapter = false)
enum class Priority {
    @Json(name = "low") Low,
    @Json(name = "medium") Medium,
    @Json(name = "high") High,
    @Json(name = "urgent") Urgent,
}

@JsonClass(generateAdapter = true)
data class Step(val id: String, val title: String, @Json(name = "is_done") val isDone: Boolean)

@JsonClass(generateAdapter = true)
data class Task(
    val id: String,
    val title: String,
    val status: String,
    val priority: Priority,
    @Json(name = "estimated_minutes") val estimatedMinutes: Int,
    val deadline: Instant?,
    val steps: List<Step>,
    val output: String = "",
    val category: String = "General",
    val questions: List<String> = emptyList(), // DOIT needs these answered before it can write
    @Json(name = "project_id") val projectId: String? = null,
    val description: String = "",
    val link: String? = null, // the web page it is about
    val repeat: String? = null, // how often it comes back, see repeatLabel
    @Json(name = "remind_at") val remindAt: Instant? = null, // the moment the user asked to be reminded
    val starred: Boolean = false,
    @Json(name = "done_days") val doneDays: List<LocalDate> = emptyList(), // when a repeating task was finished before
) {
    val done get() = status == "completed"
}

@JsonClass(generateAdapter = false)
enum class ProjectColor {
    @Json(name = "violet") Violet,
    @Json(name = "blue") Blue,
    @Json(name = "green") Green,
    @Json(name = "orange") Orange,
    @Json(name = "pink") Pink,
    @Json(name = "red") Red,
}

/** Tasks that lead to the same goal. */
@JsonClass(generateAdapter = true)
data class Project(
    val id: String,
    val name: String,
    val color: ProjectColor,
    val deadline: Instant?,
    @Json(name = "tasks_open") val tasksOpen: Int,
    @Json(name = "tasks_done") val tasksDone: Int,
    @Json(name = "minutes_left") val minutesLeft: Int,
) {
    val tasks get() = tasksOpen + tasksDone
    val progress get() = if (tasks == 0) 0f else tasksDone / tasks.toFloat()

    /** Such as "3 of 5 tasks done, 1h 20m left". */
    val state get() = when {
        tasks == 0 -> "No tasks yet"
        tasksOpen == 0 -> if (tasks == 1) "Its task is done" else "All $tasks tasks done"
        else -> "$tasksDone of $tasks ${if (tasks == 1) "task" else "tasks"} done, ${duration(minutesLeft)} left"
    }

    fun late(now: Instant) = tasksOpen > 0 && deadline != null && deadline < now
}

@JsonClass(generateAdapter = true)
data class Page<T>(val items: List<T>, val total: Int)

@JsonClass(generateAdapter = false)
enum class BlockStatus {
    @Json(name = "scheduled") Scheduled,
    @Json(name = "completed") Completed,
    @Json(name = "missed") Missed,
}

@JsonClass(generateAdapter = true)
data class Block(
    val id: String?,
    @Json(name = "task_id") val taskId: String?,
    val kind: String,
    val status: BlockStatus,
    val title: String,
    @Json(name = "starts_at") val startsAt: Instant,
    @Json(name = "ends_at") val endsAt: Instant,
) {
    val isBreak get() = kind == "break"
}

@JsonClass(generateAdapter = true)
data class Plan(
    val id: String,
    @Json(name = "plan_date") val planDate: LocalDate,
    @Json(name = "available_minutes") val availableMinutes: Int,
    val reason: String,
    val warnings: List<String>,
    val blocks: List<Block>,
)

/** The last seven days, and a suggested plan for the coming ones. */
@JsonClass(generateAdapter = true)
data class Review(
    val start: LocalDate,
    val end: LocalDate,
    val finished: List<String>,
    @Json(name = "completion_rate") val rate: Double?,
    @Json(name = "previous_completion_rate") val previousRate: Double?,
    @Json(name = "focus_minutes") val focusMinutes: Int,
    @Json(name = "best_day") val bestDay: LocalDate?,
    val slipped: List<Slipped>,
    val open: Int,
    @Json(name = "already_planned") val alreadyPlanned: Int,
    val days: List<LocalDate>,
    @Json(name = "task_ids") val taskIds: List<String>,
    val blocks: List<Block>,
    val warnings: List<String>,
)

/** `why` is "due" when its deadline passed, and "planned" when its time in the plan did. */
@JsonClass(generateAdapter = true)
data class Slipped(val id: String, val title: String, val why: String, val at: Instant)

@JsonClass(generateAdapter = true)
data class DueTask(val id: String, val title: String, val status: String, val deadline: Instant)

/** One column of the week. */
@JsonClass(generateAdapter = true)
data class WeekDay(val day: LocalDate, val blocks: List<Block>, val due: List<DueTask>)

/** For the tabs above the tasks. What is in progress is also open. */
@JsonClass(generateAdapter = true)
data class TaskCounts(val open: Int, @Json(name = "in_progress") val started: Int, val completed: Int)

/** What the calendar shows about one day: tasks in its plan, and open tasks due on it. */
@JsonClass(generateAdapter = true)
data class DayMark(val day: LocalDate, val planned: Int, val due: Int)

@JsonClass(generateAdapter = true)
data class PlanDay(val day: LocalDate, val active: Plan?, val proposal: Plan?, val missed: List<Block>)

@JsonClass(generateAdapter = true)
data class Interruption(val id: String, val reason: String)

@JsonClass(generateAdapter = true)
data class FocusSession(
    val id: String,
    @Json(name = "task_id") val taskId: String?,
    @Json(name = "task_title") val taskTitle: String?,
    @Json(name = "planned_minutes") val plannedMinutes: Int,
    @Json(name = "break_minutes") val breakMinutes: Int,
    @Json(name = "started_at") val startedAt: Instant,
    @Json(name = "paused_at") val pausedAt: Instant?,
    @Json(name = "paused_seconds") val pausedSeconds: Double,
    val interruptions: List<Interruption>,
    val status: String,
    @Json(name = "focused_seconds") val focusedSeconds: Int,
    @Json(name = "ended_at") val endedAt: Instant? = null,
    @Json(name = "break_seconds") val breakSeconds: Int = 0, // how long the break after it was
) {
    /** When the break after it is over. Null when there is none. */
    val breakEnd: Instant? get() = endedAt?.takeIf { status == "completed" && breakMinutes > 0 }?.plusSeconds(breakMinutes * 60L)
}

@JsonClass(generateAdapter = true)
data class DayPoint(
    val day: LocalDate,
    @Json(name = "tasks_completed") val tasksCompleted: Int,
    @Json(name = "tasks_planned") val tasksPlanned: Int,
    @Json(name = "completion_rate") val completionRate: Double?,
    @Json(name = "focus_minutes") val focusMinutes: Double,
    @Json(name = "focus_sessions") val focusSessions: Int = 0,
    @Json(name = "break_minutes") val breakMinutes: Int = 0,
)

@JsonClass(generateAdapter = true)
data class HourPoint(val hour: Int, @Json(name = "focus_minutes") val focusMinutes: Double)

@JsonClass(generateAdapter = true)
data class Summary(
    val today: DayPoint,
    @Json(name = "tasks_completed") val tasksCompleted: Int,
    @Json(name = "completion_rate") val completionRate: Double?,
    @Json(name = "focus_minutes") val focusMinutes: Double,
    @Json(name = "focus_sessions") val focusSessions: Int,
    val interruptions: Int,
    @Json(name = "streak_days") val streakDays: Int,
    val trend: List<DayPoint>,
    val hours: List<HourPoint>,
    /** The same number of days before these. */
    @Json(name = "previous_completion_rate") val previousRate: Double? = null,
    @Json(name = "break_minutes") val breakMinutes: Int = 0,
)

@JsonClass(generateAdapter = true)
data class Reminder(
    val id: String, val title: String, val body: String, @Json(name = "created_at") val createdAt: Instant, @Json(name = "read_at") val readAt: Instant?,
    val kind: String = "", @Json(name = "task_id") val taskId: String? = null,
)

@JsonClass(generateAdapter = true)
data class Reminders(val items: List<Reminder>, val unread: Int)

@JsonClass(generateAdapter = true)
data class TaskDraft(
    val ref: String = "", // a single new task has no links to others
    val title: String,
    val description: String,
    val category: String,
    val priority: Priority,
    @Json(name = "estimated_minutes") val estimatedMinutes: Int,
    val deadline: Instant?,
    val steps: List<String>,
    @Json(name = "depends_on") val dependsOn: List<String> = emptyList(),
    @Json(name = "due_words") val dueWords: String = "", // what the deadline was worked out from
)

/** A date in a message about promises, with the words it was worked out from. */
@JsonClass(generateAdapter = true)
data class PromisedDate(val what: String, val deadline: Instant?, @Json(name = "due_words") val dueWords: String)

/** What a single new task will be. Unlike a draft it can be about a web page, and it is never sent back. */
@JsonClass(generateAdapter = true)
data class NewTaskFields(
    val title: String,
    val description: String,
    val category: String,
    val priority: Priority,
    @Json(name = "estimated_minutes") val estimatedMinutes: Int,
    val deadline: Instant?,
    val steps: List<String>,
    val link: String? = null,
    val repeat: String? = null,
    @Json(name = "remind_at") val remindAt: Instant? = null,
) {
    val draft get() = TaskDraft("", title, description, category, priority, estimatedMinutes, deadline, steps)
}

/** A meeting on the phone's calendar or in Google Calendar. Only Google's have an `id`, by which DOIT can move or cancel them. */
@JsonClass(generateAdapter = true)
data class CalendarEvent(
    val title: String, @Json(name = "starts_at") val startsAt: Instant, @Json(name = "ends_at") val endsAt: Instant, val place: String, @Json(name = "all_day") val allDay: Boolean,
    val id: String = "", val link: String = "", val mine: Boolean = true, val guests: Int = 0,
)

/** What an agent suggestion would do, shown before the user approves it. */
sealed interface Preview {
    @JsonClass(generateAdapter = true)
    data class Drafts(
        val tasks: List<TaskDraft>,
        @Json(name = "available_minutes") val availableMinutes: Int, val days: Int = 1,
        val blocks: List<Block>,
        val warnings: List<String>,
        val project: String = "", // the name of the project the tasks go into
    ) : Preview

    @JsonClass(generateAdapter = true)
    data class DayPlan(val plan: Plan) : Preview

    /** Tasks spread over several days. */
    @JsonClass(generateAdapter = true)
    data class Days(val blocks: List<Block>, val warnings: List<String>) : Preview

    @JsonClass(generateAdapter = true)
    data class NewTask(val task: NewTaskFields, val project: String = "") : Preview

    @JsonClass(generateAdapter = true)
    data class Changes(val title: String, val before: Fields, val after: Fields) : Preview

    @JsonClass(generateAdapter = true)
    data class Text(val to: String, val message: String) : Preview

    /** A message in an app such as WhatsApp. The user sends it there. */
    @JsonClass(generateAdapter = true)
    data class AppMessage(val app: String, val to: String, val group: Boolean, val message: String, val dates: List<PromisedDate> = emptyList(), val editable: Boolean = false) : Preview

    @JsonClass(generateAdapter = true)
    data class OpenApp(val app: String) : Preview

    @JsonClass(generateAdapter = true)
    data class Record(val title: String) : Preview

    @JsonClass(generateAdapter = true)
    data class Email(val to: String, val subject: String, val body: String, val blanks: List<String>, val google: Boolean = false) : Preview

    @JsonClass(generateAdapter = true)
    data class Meeting(
        val title: String,
        @Json(name = "starts_at") val startsAt: Instant,
        @Json(name = "ends_at") val endsAt: Instant,
        val people: List<String>,
        val place: String,
        val agenda: String,
        val conflicts: List<String>,
        val google: Boolean = false,
        val guests: List<String> = emptyList(),
    ) : Preview

    @JsonClass(generateAdapter = true)
    data class Times(@Json(name = "starts_at") val startsAt: Instant, @Json(name = "ends_at") val endsAt: Instant)

    @JsonClass(generateAdapter = true)
    data class MeetingMove(
        val title: String,
        @Json(name = "starts_at") val startsAt: Instant,
        @Json(name = "ends_at") val endsAt: Instant,
        val before: Times,
        val guests: Int,
        val conflicts: List<String>,
    ) : Preview

    /** `mine` is false when someone else planned it. Then it only leaves the user's own calendar. */
    @JsonClass(generateAdapter = true)
    data class MeetingCancel(
        val title: String,
        @Json(name = "starts_at") val startsAt: Instant,
        @Json(name = "ends_at") val endsAt: Instant,
        @Json(name = "all_day") val allDay: Boolean,
        val mine: Boolean,
        val guests: Int,
    ) : Preview

    @JsonClass(generateAdapter = true)
    data class Delete(val type: String = "delete") : Preview
}

@JsonClass(generateAdapter = false)
enum class ExecutionStatus {
    @Json(name = "proposed") Proposed,
    @Json(name = "executed") Executed,
    @Json(name = "rejected") Rejected,
    @Json(name = "failed") Failed,
}

@JsonClass(generateAdapter = true)
data class Execution(
    val id: String,
    val tool: String,
    val summary: String,
    val destructive: Boolean,
    val status: ExecutionStatus,
    val preview: Preview?,
    val result: Fields?,
    val error: String?,
    val group: String? = null, // "add", "change" or "remove" when it can be confirmed together with others
)

@JsonClass(generateAdapter = true)
data class Message(
    val id: String,
    @Json(name = "conversation_id") val conversationId: String,
    val role: String,
    val content: String,
    val engine: String?,
    val executions: List<Execution>,
)

@JsonClass(generateAdapter = true)
data class Conversation(val id: String, val title: String, @Json(name = "updated_at") val updatedAt: Instant)

@JsonClass(generateAdapter = true)
data class SystemStatus(@Json(name = "ai_enabled") val aiEnabled: Boolean)

@JsonClass(generateAdapter = true)
data class GoogleStart(val url: String, val ticket: String)

@JsonClass(generateAdapter = true)
data class GoogleResult(val result: String)

/** The connected Google account. The server sends and schedules with it. */
@JsonClass(generateAdapter = true)
data class GoogleStatus(val available: Boolean, val email: String?, @Json(name = "can_send") val canSend: Boolean, @Json(name = "can_schedule") val canSchedule: Boolean)

@JsonClass(generateAdapter = false)
enum class RecordingStatus {
    @Json(name = "processing") Processing,
    @Json(name = "ready") Ready,
    @Json(name = "failed") Failed,
}

/** Something another person promised the user in a meeting. */
@JsonClass(generateAdapter = true)
data class Commitment(val id: String, val person: String, val what: String, @Json(name = "due_at") val dueAt: Instant?)

@JsonClass(generateAdapter = true)
data class Recording(
    val id: String, val title: String, @Json(name = "started_at") val startedAt: Instant, val seconds: Int, val status: RecordingStatus, val minutes: String, val error: String?,
    // Only when one recording is asked for:
    val transcript: String? = null,
    val speakers: List<Speaking> = emptyList(),
)

/** Someone in a recording. `said` is something they said, to recognise them by. */
@JsonClass(generateAdapter = true)
data class Speaking(val name: String, val said: String) {
    val isNumber get() = Regex("Speaker \\d+").matches(name)
}

/** `excerpts` has, by id, the place with the words of whatever was not found by its title. `more` says that not everything is here. */
@JsonClass(generateAdapter = true)
data class Found(
    val tasks: List<Task>, val projects: List<Project>, val meetings: List<Recording>, val excerpts: Map<String, String>, val more: Boolean,
    val conversations: List<Conversation> = emptyList(), // missing on an older server
    val places: Map<String, String> = emptyMap(), // by conversation, the message that the excerpt is from
) {
    val none get() = tasks.isEmpty() && projects.isEmpty() && meetings.isEmpty() && conversations.isEmpty()
}

/** What restoring a backup adds, or would add, such as "12 tasks". `kept` counts what is here already and stays as it is. */
@JsonClass(generateAdapter = true)
data class Restored(@Json(name = "made_at") val madeAt: Instant, val adds: List<String>, val kept: Int)

@JsonClass(generateAdapter = true)
data class Transcript(val text: String, val language: String?)

/** What was understood so far. The last one is `done`. */
@JsonClass(generateAdapter = true)
data class LiveMessage(val text: String, val language: String?, val done: Boolean)

@JsonClass(generateAdapter = true)
data class Briefing(val text: String, val language: String)

val LANGUAGES = linkedMapOf(
    "en-IN" to "English", "hi-IN" to "हिन्दी", "bn-IN" to "বাংলা", "ta-IN" to "தமிழ்", "te-IN" to "తెలుగు",
    "gu-IN" to "ગુજરાતી", "kn-IN" to "ಕನ್ನಡ", "ml-IN" to "മലയാളം", "mr-IN" to "मराठी", "pa-IN" to "ਪੰਜਾਬੀ", "od-IN" to "ଓଡ଼ିଆ",
)
