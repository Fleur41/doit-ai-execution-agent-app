package com.fleur41.doit

import kotlinx.coroutines.flow.first
import com.fleur41.doit.ui.Theme
import com.fleur41.doit.data.GoogleResult
import com.fleur41.doit.data.Commitment
import com.fleur41.doit.data.GoogleStart
import androidx.core.content.edit
import android.content.Context
import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Briefing
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.GoogleStatus
import com.fleur41.doit.data.Page
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Recording
import com.fleur41.doit.data.Reminders
import com.fleur41.doit.data.Summary
import com.fleur41.doit.data.SystemStatus
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.User
import com.fleur41.doit.data.body
import com.fleur41.doit.voice.MeetingFile
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.voice.Speaker
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

sealed interface SessionState {
    data object Loading : SessionState
    data object SignedOut : SessionState
    data class Offline(val reason: String) : SessionState
    data class SignedIn(val user: User) : SessionState
}

/** Everything the screens show. Tasks, plans, focus and statistics affect each other, so they load together. */
data class Work(
    val today: PlanDay? = null,
    val day: PlanDay? = null,
    val open: List<Task>? = null,
    val done: List<Task>? = null,
    val week: Summary? = null,
    val summary: Summary? = null,
    val focus: FocusSession? = null,
    val reminders: Reminders? = null,
    val owed: List<Commitment> = emptyList(),
    val error: String? = null,
)

class AppModel(app: Application) : AndroidViewModel(app) {
    val api = Api(app)

    private val _session = MutableStateFlow<SessionState>(SessionState.Loading)
    val session: StateFlow<SessionState> = _session.asStateFlow()
    private val _work = MutableStateFlow(Work())
    val work: StateFlow<Work> = _work.asStateFlow()
    private val _voiceReady = MutableStateFlow(false)
    val voiceReady: StateFlow<Boolean> = _voiceReady.asStateFlow()
    private val _notice = MutableStateFlow<String?>(null)
    val notice: StateFlow<String?> = _notice.asStateFlow()

    /** True while a change is being saved. Buttons that change data are disabled meanwhile. */
    private val _busy = MutableStateFlow(false)
    val busy: StateFlow<Boolean> = _busy.asStateFlow()

    /** The day open in the planner. Null follows today, also past midnight. */
    val plannerDay = MutableStateFlow<LocalDate?>(null)
    val progressDays = MutableStateFlow(7)
    val breakUntil = MutableStateFlow<Instant?>(null)
    val briefing = MutableStateFlow<Briefing?>(null)

    val phone = Phone(app)

    private val settings = app.getSharedPreferences("settings", Context.MODE_PRIVATE)
    val theme = MutableStateFlow(Theme.entries.find { it.name == settings.getString("theme", null) } ?: Theme.Dark)

    /** The phone's calendar and the connected Google calendar, or null when there is neither. */
    val meetings = MutableStateFlow<List<CalendarEvent>?>(null)

    /** False while another app is in front. Android then does not let DOIT open anything. */
    var visible = false

    val recordings = MutableStateFlow<List<Recording>?>(null)

    /** Recordings still on this phone, and why the last one could not be sent. */
    val unsent = MutableStateFlow<List<MeetingFile>>(emptyList())
    val sending = MutableStateFlow(false)
    val sendError = MutableStateFlow<String?>(null)

    val google = MutableStateFlow<GoogleStatus?>(null)
    val focusHistory = MutableStateFlow<List<FocusSession>?>(null)

    val speaker = Speaker(app, viewModelScope, api, ::notify)
    val chat = Chat(app, this, viewModelScope)

    init {
        restore()
        viewModelScope.launch {
            // Runs at the start, and whenever a recording stops, also from the notification.
            MeetingService.state.map { it == null }.distinctUntilChanged().collect { idle -> if (idle) sendMeetings() }
        }
        viewModelScope.launch {
            MeetingService.failed.collect { if (MeetingService.takeFailure()) notify("The microphone is not available. Close other apps that use it and try again.") }
        }
    }

    fun notify(text: String) {
        _notice.value = text
        viewModelScope.launch {
            delay(maxOf(4000L, text.length * 70L))
            _notice.compareAndSet(text, null)
        }
    }

    fun restore() {
        viewModelScope.launch {
            _busy.value = true
            _session.value = try {
                api.restore()?.let(SessionState::SignedIn) ?: SessionState.SignedOut
            } catch (e: ApiException) {
                SessionState.Offline(e.message.orEmpty())
            }
            _busy.value = false
            sendMeetings()
        }
    }

    fun useAnotherServer() {
        _session.value = SessionState.SignedOut
    }

    /** Returns an error message, or null when signed in. */
    suspend fun signIn(path: String, fields: JsonObject): String? = try {
        _session.value = SessionState.SignedIn(api.signIn(path, fields))
        null
    } catch (e: ApiException) {
        e.message
    }

    fun signOut() {
        viewModelScope.launch {
            api.signOut()
            forget()
        }
    }

    private fun forget() {
        speaker.stop()
        chat.open(null)
        _work.value = Work()
        plannerDay.value = null
        breakUntil.value = null
        briefing.value = null
        google.value = null
        focusHistory.value = null
        recordings.value = null
        meetings.value = null
        _session.value = SessionState.SignedOut
    }

    suspend fun refresh() {
        val onPhone = phone.meetings()
        if (google.value?.canSchedule != true) meetings.value = onPhone
        viewModelScope.launch { loadRecordings() }
        viewModelScope.launch { loadGoogle(onPhone) } // on its own, so that a slow Google does not hold up the screens
        try {
            coroutineScope {
                val day = plannerDay.value
                val days = progressDays.value
                val today = async { api.get<PlanDay>("/planner/day") }
                val other = day?.let { async { api.get<PlanDay>("/planner/day?day=$it") } }
                val open = async { api.get<Page<Task>>("/tasks?status=open&limit=100") }
                val done = async { api.get<Page<Task>>("/tasks?status=completed&limit=100") }
                val week = async { api.get<Summary>("/analytics/summary?days=7") }
                val summary = if (days == 7) week else async { api.get<Summary>("/analytics/summary?days=$days") }
                val focus = async { api.get<FocusSession?>("/focus/active") }
                val reminders = async { api.get<Reminders>("/reminders") }
                val owed = async { api.get<List<Commitment>>("/commitments") }
                if (!_voiceReady.value) _voiceReady.value = api.get<SystemStatus>("/system/status").aiEnabled
                _work.value = Work(
                    today.await(), (other ?: today).await(), open.await().items, done.await().items,
                    week.await(), summary.await(), focus.await(), reminders.await(), owed.await(),
                )
            }
        } catch (e: ApiException) {
            if (e.status == 401) forget() else _work.update { it.copy(error = e.message) }
        }
    }

    private suspend fun loadGoogle(onPhone: List<CalendarEvent>?) {
        try {
            val status = api.get<GoogleStatus>("/google")
            google.value = status
            // Both usually show the same calendar, so a meeting can be in each.
            meetings.value = if (!status.canSchedule) onPhone
            else (onPhone.orEmpty() + api.get<List<CalendarEvent>>("/google/events")).distinctBy { Triple(it.title, it.startsAt, it.endsAt) }.sortedBy { it.startsAt }
        } catch (_: ApiException) {
            meetings.value = onPhone // refresh() reports connection problems
        }
    }

    /** Asks the server for Google's address. The ticket is saved, because Android may close DOIT behind the browser. */
    fun connectGoogle(show: (String) -> Boolean) = change({ post<GoogleStart>("/google/connect?app=true") }) {
        settings.edit { putString("google_ticket", it.ticket) }
        if (!show(it.url)) notify("There is no browser on this phone.")
    }

    fun finishGoogle(answer: Map<String, String>) {
        val ticket = settings.getString("google_ticket", null) ?: return
        settings.edit { remove("google_ticket") } // each ticket works once
        viewModelScope.launch {
            session.first { it is SessionState.SignedIn }
            val result = try {
                api.post<GoogleResult>("/google/finish", body(*answer.toList().toTypedArray(), "ticket" to ticket)).result
            } catch (e: ApiException) {
                return@launch notify(e.message.orEmpty())
            }
            notify(
                when (result) {
                    "connected" -> "Google is connected."
                    "partly" -> "Google is connected, but not everything was allowed."
                    "cancelled" -> "Google was not connected."
                    "expired" -> "That took too long. Please connect again."
                    else -> "Google did not accept the sign-in. Please connect again."
                },
            )
            refresh()
        }
    }

    fun useTheme(theme: Theme) {
        settings.edit { putString("theme", theme.name) }
        this.theme.value = theme
    }

    suspend fun loadRecordings() {
        try {
            recordings.value = api.get<List<Recording>>("/recordings")
        } catch (_: ApiException) {
            // refresh() reports connection problems
        }
    }

    suspend fun loadFocusHistory() {
        try {
            focusHistory.value = api.get<Page<FocusSession>>("/focus/sessions?limit=10").items
        } catch (_: ApiException) {
            // refresh() reports connection problems
        }
    }

    /** Hands finished recordings to the server. Each one stays on the phone until that has worked. */
    fun sendMeetings() {
        unsent.value = MeetingService.waiting(getApplication())
        if (session.value !is SessionState.SignedIn || unsent.value.isEmpty() || !sending.compareAndSet(expect = false, update = true)) return
        viewModelScope.launch {
            sendError.value = null
            try {
                for (meeting in unsent.value) {
                    api.sendMeeting(meeting, MeetingService.audio(getApplication(), meeting.id))
                    MeetingService.forget(getApplication(), meeting.id)
                }
            } catch (e: ApiException) {
                sendError.value = e.message
            }
            unsent.value = MeetingService.waiting(getApplication())
            loadRecordings()
            sending.value = false
        }
    }

    fun forgetMeeting(id: String) {
        MeetingService.forget(getApplication(), id)
        unsent.value = MeetingService.waiting(getApplication())
    }

    fun reload() {
        viewModelScope.launch { refresh() }
    }

    /** Runs one change, then refreshes everything it may have affected. */
    fun <T> change(request: suspend Api.() -> T, then: (T) -> Unit = {}) {
        if (!_busy.compareAndSet(expect = false, update = true)) return
        viewModelScope.launch {
            try {
                then(api.request())
            } catch (e: ApiException) {
                notify(e.message.orEmpty())
            }
            refresh()
            _busy.value = false
        }
    }

    fun savePreferences(fields: JsonObject, then: () -> Unit = {}) = change({ patch<User>("/users/me/preferences", fields) }) {
        _session.value = SessionState.SignedIn(it)
        then()
    }

    fun saveName(name: String) = change({ patch<User>("/users/me", body("full_name" to name.trim())) }) {
        _session.value = SessionState.SignedIn(it)
        notify("Name updated.")
    }

    fun openDay(day: LocalDate?) {
        plannerDay.value = day
        _work.update { it.copy(day = it.today?.takeIf { t -> day == null || t.day == day }) }
        reload()
    }

    fun openPeriod(days: Int) {
        progressDays.value = days
        reload()
    }

    fun startFocus(taskId: String?, minutes: Int? = null, then: () -> Unit = {}) {
        val fields = if (minutes == null) body("task_id" to taskId) else body("task_id" to taskId, "minutes" to minutes)
        change({ post<FocusSession>("/focus/sessions", fields) }) { session ->
            breakUntil.value = null
            _work.update { it.copy(focus = session) }
            then()
        }
    }

    fun tellMeHowIAmDoing() = change({ get<Briefing>("/voice/briefing") }) {
        briefing.value = it
        if (voiceReady.value) speaker.speak(it.text, it.language)
    }

    /** Meeting times for the planner, so that tasks are not scheduled over them. */
    fun busyTimes() = meetings.value.orEmpty().filterNot { it.allDay }
        .take(200).map { body("starts_at" to it.startsAt, "ends_at" to it.endsAt) }

    fun zone(user: User): ZoneId = ZoneId.of(user.preferences.timezone)

    override fun onCleared() {
        speaker.stop()
        chat.recorder.stop(discard = true)
    }
}
