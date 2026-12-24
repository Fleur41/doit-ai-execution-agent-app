package com.fleur41.doit.data

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNamingStrategy
import kotlinx.serialization.json.JsonObject
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime

/** The backend speaks snake_case and may add fields that this version does not know yet. */
@OptIn(ExperimentalSerializationApi::class)
val json = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
    namingStrategy = JsonNamingStrategy.SnakeCase
}

object InstantSerializer : KSerializer<Instant> {
    override val descriptor = PrimitiveSerialDescriptor("Instant", PrimitiveKind.STRING)
    override fun serialize(encoder: Encoder, value: Instant) = encoder.encodeString(value.toString())
    override fun deserialize(decoder: Decoder): Instant = OffsetDateTime.parse(decoder.decodeString()).toInstant()
}

object DateSerializer : KSerializer<LocalDate> {
    override val descriptor = PrimitiveSerialDescriptor("LocalDate", PrimitiveKind.STRING)
    override fun serialize(encoder: Encoder, value: LocalDate) = encoder.encodeString(value.toString())
    override fun deserialize(decoder: Decoder): LocalDate = LocalDate.parse(decoder.decodeString())
}

typealias Time = @Serializable(with = InstantSerializer::class) Instant
typealias Day = @Serializable(with = DateSerializer::class) LocalDate

@Serializable
data class Preferences(
    val timezone: String,
    val language: String,
    val workStart: String,
    val workEnd: String,
    val focusMinutes: Int,
    val breakMinutes: Int,
    val voiceReplies: Boolean,
    val remindersEnabled: Boolean,
    val onboarded: Boolean,
)

@Serializable
data class User(val id: String, val email: String, val fullName: String, val preferences: Preferences)

@Serializable
data class Session(val accessToken: String, val user: User)

@Serializable
enum class Priority {
    @SerialName("low") Low,
    @SerialName("medium") Medium,
    @SerialName("high") High,
    @SerialName("urgent") Urgent,
}

@Serializable
data class Step(val id: String, val title: String, val isDone: Boolean)

@Serializable
data class Task(
    val id: String,
    val title: String,
    val status: String,
    val priority: Priority,
    val estimatedMinutes: Int,
    val deadline: Time?,
    val steps: List<Step>,
    val output: String = "",
    val questions: List<String> = emptyList(), // DOIT needs these answered before it can write
) {
    val done get() = status == "completed"
}

@Serializable
data class Page<T>(val items: List<T>, val total: Int)

@Serializable
enum class BlockStatus {
    @SerialName("scheduled") Scheduled,
    @SerialName("completed") Completed,
    @SerialName("missed") Missed,
}

@Serializable
data class Block(
    val id: String?,
    val taskId: String?,
    val kind: String,
    val status: BlockStatus,
    val title: String,
    val startsAt: Time,
    val endsAt: Time,
) {
    val isBreak get() = kind == "break"
}

@Serializable
data class Plan(
    val id: String,
    val planDate: Day,
    val availableMinutes: Int,
    val reason: String,
    val warnings: List<String>,
    val blocks: List<Block>,
)

@Serializable
data class PlanDay(val day: Day, val active: Plan?, val proposal: Plan?, val missed: List<Block>)

@Serializable
data class Interruption(val id: String, val reason: String)

@Serializable
data class FocusSession(
    val id: String,
    val taskId: String?,
    val taskTitle: String?,
    val plannedMinutes: Int,
    val breakMinutes: Int,
    val startedAt: Time,
    val pausedAt: Time?,
    val pausedSeconds: Double,
    val interruptions: List<Interruption>,
    val status: String,
    val focusedSeconds: Int,
)

@Serializable
data class DayPoint(
    val day: Day,
    val tasksCompleted: Int,
    val tasksPlanned: Int,
    val completionRate: Double?,
    val focusMinutes: Double,
)

@Serializable
data class HourPoint(val hour: Int, val focusMinutes: Double)

@Serializable
data class Summary(
    val today: DayPoint,
    val tasksCompleted: Int,
    val completionRate: Double?,
    val focusMinutes: Double,
    val focusSessions: Int,
    val interruptions: Int,
    val streakDays: Int,
    val trend: List<DayPoint>,
    val hours: List<HourPoint>,
)

@Serializable
data class Reminder(val id: String, val title: String, val body: String, val createdAt: Time, val readAt: Time?)

@Serializable
data class Reminders(val items: List<Reminder>, val unread: Int)

@Serializable
data class TaskDraft(
    val ref: String = "", // a single new task has no links to others
    val title: String,
    val description: String,
    val category: String,
    val priority: Priority,
    val estimatedMinutes: Int,
    val deadline: Time?,
    val steps: List<String>,
    val dependsOn: List<String> = emptyList(),
)

/** A meeting on the phone's calendar. */
@Serializable
data class CalendarEvent(val title: String, val startsAt: Time, val endsAt: Time, val place: String, val allDay: Boolean)

/** What an agent suggestion would do, shown before the user approves it. */
@Serializable
sealed interface Preview {
    @Serializable
    @SerialName("drafts")
    data class Drafts(
        val tasks: List<TaskDraft>,
        val availableMinutes: Int, val days: Int = 1,
        val blocks: List<Block>,
        val warnings: List<String>,
    ) : Preview

    @Serializable
    @SerialName("plan")
    data class DayPlan(val plan: Plan) : Preview

    /** Tasks spread over several days. */
    @Serializable
    @SerialName("days")
    data class Days(val blocks: List<Block>, val warnings: List<String>) : Preview

    @Serializable
    @SerialName("task")
    data class NewTask(val task: TaskDraft) : Preview

    @Serializable
    @SerialName("changes")
    data class Changes(val title: String, val before: JsonObject, val after: JsonObject) : Preview

    @Serializable
    @SerialName("text")
    data class Text(val to: String, val message: String) : Preview

    /** A message in an app such as WhatsApp. The user sends it there. */
    @Serializable
    @SerialName("app_message")
    data class AppMessage(val app: String, val to: String, val group: Boolean, val message: String) : Preview

    @Serializable
    @SerialName("open_app")
    data class OpenApp(val app: String) : Preview

    @Serializable
    @SerialName("record")
    data class Record(val title: String) : Preview

    @Serializable
    @SerialName("email")
    data class Email(val to: String, val subject: String, val body: String, val blanks: List<String>, val google: Boolean = false) : Preview

    @Serializable
    @SerialName("meeting")
    data class Meeting(
        val title: String,
        val startsAt: Time,
        val endsAt: Time,
        val people: List<String>,
        val place: String,
        val agenda: String,
        val conflicts: List<String>,
        val google: Boolean = false,
        val guests: List<String> = emptyList(),
    ) : Preview

    @Serializable
    @SerialName("delete")
    data object Delete : Preview
}

@Serializable
enum class ExecutionStatus {
    @SerialName("proposed") Proposed,
    @SerialName("executed") Executed,
    @SerialName("rejected") Rejected,
    @SerialName("failed") Failed,
}

@Serializable
data class Execution(
    val id: String,
    val tool: String,
    val summary: String,
    val destructive: Boolean,
    val status: ExecutionStatus,
    val preview: Preview?,
    val result: JsonObject?,
    val error: String?,
)

@Serializable
data class Message(
    val id: String,
    val conversationId: String,
    val role: String,
    val content: String,
    val engine: String?,
    val executions: List<Execution>,
)

@Serializable
data class Conversation(val id: String, val title: String, val updatedAt: Time)

@Serializable
data class SystemStatus(val aiEnabled: Boolean)

@Serializable
data class GoogleStart(val url: String, val ticket: String)

@Serializable
data class GoogleResult(val result: String)

/** The connected Google account. The server sends and schedules with it. */
@Serializable
data class GoogleStatus(val available: Boolean, val email: String?, val canSend: Boolean, val canSchedule: Boolean)

@Serializable
enum class RecordingStatus {
    @SerialName("processing") Processing,
    @SerialName("ready") Ready,
    @SerialName("failed") Failed,
}

/** Something another person promised the user in a meeting. */
@Serializable
data class Commitment(val id: String, val person: String, val what: String, val dueAt: Time?)

@Serializable
data class Recording(
    val id: String, val title: String, val startedAt: Time, val seconds: Int, val status: RecordingStatus, val minutes: String, val error: String?,
)

@Serializable
data class Transcript(val text: String, val language: String?)

@Serializable
data class Briefing(val text: String, val language: String)

val LANGUAGES = linkedMapOf(
    "en-IN" to "English", "hi-IN" to "हिन्दी", "bn-IN" to "বাংলা", "ta-IN" to "தமிழ்", "te-IN" to "తెలుగు",
    "gu-IN" to "ગુજરાતી", "kn-IN" to "ಕನ್ನಡ", "ml-IN" to "മലയാളം", "mr-IN" to "मराठी", "pa-IN" to "ਪੰਜਾਬੀ", "od-IN" to "ଓଡ଼ିଆ",
)
