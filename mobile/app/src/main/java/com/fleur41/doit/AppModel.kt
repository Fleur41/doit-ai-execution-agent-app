package com.fleur41.doit

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.paging.cachedIn
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Briefing
import com.fleur41.doit.data.CalendarEvent
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.Commitment
import com.fleur41.doit.data.DayMark
import com.fleur41.doit.data.DoitService
import com.fleur41.doit.data.Fields
import com.fleur41.doit.data.FocusSession
import com.fleur41.doit.data.GoogleStatus
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Project
import com.fleur41.doit.data.Recording
import com.fleur41.doit.data.Reminder
import com.fleur41.doit.data.Reminders
import com.fleur41.doit.data.Session
import com.fleur41.doit.data.Summary
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.TaskCounts
import com.fleur41.doit.data.User
import com.fleur41.doit.data.WeekDay
import com.fleur41.doit.data.body
import com.fleur41.doit.data.firstWeekday
import com.fleur41.doit.data.load
import com.fleur41.doit.data.monthGrid
import com.fleur41.doit.data.save
import com.fleur41.doit.ui.Theme
import com.fleur41.doit.voice.Existing
import com.fleur41.doit.voice.MeetingFile
import com.fleur41.doit.voice.MeetingService
import com.fleur41.doit.voice.Speaker
import com.fleur41.doit.voice.Unusable
import com.fleur41.doit.voice.inspect
import com.fleur41.doit.voice.keep
import com.fleur41.doit.widget.NextWidget
import com.fleur41.doit.work.Jobs
import com.fleur41.doit.work.SAVED_NEXT
import com.fleur41.doit.work.SAVED_TODAY
import com.fleur41.doit.work.SAVED_USER
import com.fleur41.doit.work.Sending
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.YearMonth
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
    val week: Summary? = null,
    val summary: Summary? = null,
    val focus: FocusSession? = null,
    val reminders: Reminders? = null,
    val owed: List<Commitment> = emptyList(),
    val projects: List<Project> = emptyList(),
    /** The most important open task, by the same order that DOIT plans with. */
    val next: Task? = null,
    val error: String? = null,
    /** When this was loaded. Still shown while the server cannot be reached. */
    val savedAt: Instant? = null,
)

private const val SAVED_WEEK = "week"
private const val SAVED_OWED = "owed"
private const val SAVED_PROJECTS = "projects"
private const val SAVED_REMINDERS = "reminders"

class AppModel(app: Application) : AndroidViewModel(app) {
    private val shared = app.doit
    val api = shared.api
    val settings = shared.settings
    val tasks = shared.tasks
    private val saved = shared.database.snapshots()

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

    /** The month open in the planner's calendar, or null while it shows only the week. */
    val calendar = MutableStateFlow<YearMonth?>(null)
    val marks = MutableStateFlow<Map<LocalDate, DayMark>>(emptyMap())
    val progressDays = MutableStateFlow(7)

    /** The session after which there is a break now, or was until a moment ago. */
    val resting = MutableStateFlow<FocusSession?>(null)
    private var rested: String? = null

    /** The first day of the week that is open in the planner, or null while it shows a day or a month. */
    val weekStart = MutableStateFlow<LocalDate?>(null)
    val week = MutableStateFlow<List<WeekDay>?>(null)
    val briefing = MutableStateFlow<Briefing?>(null)

    val phone = Phone(app)
    val quiet get() = shared.quiet

    /** How many changes the server has not seen yet. */
    val waitingChanges: StateFlow<List<Change>> = shared.outbox.waiting.stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())
    val waiting: StateFlow<Int> = shared.outbox.waiting.map { it.size }.stateIn(viewModelScope, SharingStarted.Eagerly, 0)
    val talk = shared.talk

    /** Null for the first moment, while it is read. Nothing is drawn until then, so that the wrong colours never flash. */
    val theme: StateFlow<Theme?> = settings.theme.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val server: StateFlow<String> = settings.server.stateIn(viewModelScope, SharingStarted.Eagerly, BuildConfig.SERVER_URL)

    val openTasks = tasks.paged(finished = false).cachedIn(viewModelScope)
    val doneTasks = tasks.paged(finished = true).cachedIn(viewModelScope)

    /** The screen a notification asked for, until it has been opened. */
    val wanted = MutableStateFlow<String?>(null)

    /** The phone's calendar and the connected Google calendar, or null when there is neither. */
    val meetings = MutableStateFlow<List<CalendarEvent>?>(null)

    /** False while another app is in front. Android then does not let DOIT open anything. */
    var visible = false

    val recordings = MutableStateFlow<List<Recording>?>(null)

    /** Recordings still on this phone, and how sending them is going. */
    val unsent = MutableStateFlow<List<MeetingFile>>(emptyList())
    val sending: StateFlow<Sending> = Jobs.sending(app).stateIn(viewModelScope, SharingStarted.Eagerly, Sending())

    /** A recording made elsewhere that waits for the user's yes. */
    val chosen = MutableStateFlow<Existing?>(null)

    val google = MutableStateFlow<GoogleStatus?>(null)
    val focusHistory = MutableStateFlow<List<FocusSession>?>(null)

    val speaker = Speaker(app, viewModelScope, api, ::notify)
    val chat = Chat(app, this, viewModelScope)

    init {
        restore()
        viewModelScope.launch {
            combine(MeetingService.state, sending) { _, _ -> }.collect {
                unsent.value = MeetingService.waiting(getApplication())
                if (session.value is SessionState.SignedIn) loadRecordings()
            }
        }
        viewModelScope.launch { talk.collect { if (it) wanted.value = "assistant" } }
        viewModelScope.launch { shared.changed.collect { if (session.value is SessionState.SignedIn) refresh() } }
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
            try {
                val user = api.restore()
                if (user == null) forget() else enter(user)
            } catch (e: ApiException) {
                val user = saved.load<User>(SAVED_USER)
                if (user == null) _session.value = SessionState.Offline(e.message.orEmpty())
                else {
                    showSaved(user, e.message)
                    _session.value = SessionState.SignedIn(user)
                }
            }
            _busy.value = false
        }
    }

    private suspend fun enter(user: User) {
        saved.save(SAVED_USER, user)
        shared.outbox.keepOnly(user.id)
        _session.value = SessionState.SignedIn(user)
        Jobs.start(getApplication())
        if (MeetingService.waiting(getApplication()).isNotEmpty()) Jobs.sendRecordings(getApplication())
    }

    /** Yesterday's plan would mislead, so only what was loaded today is shown. */
    private suspend fun showSaved(user: User, error: String?) {
        val row = saved.find(SAVED_TODAY)
        val today = saved.load<PlanDay>(SAVED_TODAY)?.takeIf { it.day == LocalDate.now(zone(user)) }
        _work.value = Work(
            today = today, day = today, open = tasks.savedOpen(), week = saved.load<Summary>(SAVED_WEEK).takeIf { today != null },
            reminders = saved.load<Reminders>(SAVED_REMINDERS), owed = saved.load<List<Commitment>>(SAVED_OWED).orEmpty(),
            projects = saved.load<List<Project>>(SAVED_PROJECTS).orEmpty(),
            error = error, savedAt = row?.savedAt,
        )
    }

    fun useAnotherServer() {
        _session.value = SessionState.SignedOut
    }

    /** Returns an error message, or null when signed in. */
    suspend fun signIn(request: suspend DoitService.() -> Session): String? = try {
        val user = api.signIn(request)
        shared.forgetAccount() // whoever used this phone before
        enter(user)
        null
    } catch (e: ApiException) {
        e.message
    }

    fun signOut() {
        viewModelScope.launch {
            api.signOut()
            chosen.value = null
            forget()
        }
    }

    /** Returns an error message, or null when it is done. */
    suspend fun changePassword(current: String, new: String): String? = try {
        api.call { changePassword(body("current_password" to current, "new_password" to new)) }
        notify("Your password is changed.")
        null
    } catch (e: ApiException) {
        e.message
    }

    /** Returns an error message, or null when it is done. Nothing of it stays on this phone either. */
    suspend fun deleteAccount(password: String): String? = try {
        api.call { deleteAccount(body("password" to password)) }
        for (m in MeetingService.waiting(getApplication())) MeetingService.forget(getApplication(), m.id)
        notify("Your account is deleted.")
        signOut()
        null
    } catch (e: ApiException) {
        e.message
    }

    private suspend fun forget() {
        chat.forget()
        shared.forgetAccount()
        _work.value = Work()
        plannerDay.value = null
        calendar.value = null
        marks.value = emptyMap()
        resting.value = null
        weekStart.value = null
        week.value = null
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
        viewModelScope.launch { loadMarks() }
        viewModelScope.launch { loadWeek() }
        viewModelScope.launch { loadGoogle(onPhone) } // on its own, so that a slow Google does not hold up the screens
        try {
            shared.outbox.flush() // first, or the answers would undo what is on the screen
            coroutineScope {
                val day = plannerDay.value
                val days = progressDays.value
                val today = async { api.call { planDay() } }
                val other = day?.let { async { api.call { planDay(it) } } }
                val open = async { tasks.refresh() }
                val week = async { api.call { summary(7) } }
                val summary = if (days == 7) week else async { api.call { summary(days) } }
                val focus = async { api.call { activeFocus() }.body() }
                val reminders = async { api.call { reminders() } }
                val owed = async { api.call { commitments() } }
                val projects = async { projects() }
                val next = async { api.call { prioritized() }.firstOrNull() }
                if (!_voiceReady.value) _voiceReady.value = api.call { status() }.aiEnabled
                _work.value = Work(
                    today.await(), (other ?: today).await(), open.await(), week.await(), summary.await(), focus.await(),
                    reminders.await(), owed.await(), projects.await(), next.await(), savedAt = Instant.now(),
                )
                keep(_work.value)
            }
        } catch (e: ApiException) {
            if (e.status == 401) forget() else _work.update { it.copy(error = e.message) }
        }
    }

    private suspend fun projects(): List<Project> = try {
        api.call { projects() }
    } catch (e: ApiException) {
        if (e.status == 404) emptyList() else throw e // a server from before there were projects
    }

    /** For the next time without a connection, and for the notifications. */
    private suspend fun keep(work: Work) {
        saved.save(SAVED_TODAY, work.today)
        saved.save(SAVED_NEXT, work.next)
        saved.save(SAVED_WEEK, work.week)
        saved.save(SAVED_REMINDERS, work.reminders)
        saved.save(SAVED_OWED, work.owed)
        saved.save(SAVED_PROJECTS, work.projects)
        shared.focusChanged(work.focus)
        shared.alerts.remindOf(work.open.orEmpty())
        NextWidget.draw(shared)
        if (work.today != announced) Jobs.remindOf(getApplication(), work.today)
        announced = work.today
    }

    /** The plan whose notices are set. */
    private var announced: PlanDay? = null

    private suspend fun loadGoogle(onPhone: List<CalendarEvent>?) {
        try {
            val status = api.call { google() }
            google.value = status
            // Both usually show the same calendar, so a meeting can be in each. Google's is the one that DOIT can change.
            meetings.value = if (!status.canSchedule) onPhone
            else (api.call { googleEvents() } + onPhone.orEmpty()).distinctBy { Triple(it.title, it.startsAt, it.endsAt) }.sortedBy { it.startsAt }
        } catch (_: ApiException) {
            meetings.value = onPhone // refresh() reports connection problems
        }
    }

    /** Asks the server for Google's address. The ticket is saved, because Android may close DOIT behind the browser. */
    fun connectGoogle(show: (String) -> Boolean) = change({ connectGoogle().also { settings.setGoogleTicket(it.ticket) } }) {
        if (!show(it.url)) notify("There is no browser on this phone.")
    }

    fun finishGoogle(answer: Map<String, String>) {
        viewModelScope.launch {
            val ticket = settings.takeGoogleTicket() ?: return@launch
            session.first { it is SessionState.SignedIn }
            val result = try {
                api.call { finishGoogle(answer + ("ticket" to ticket)) }.result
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
        viewModelScope.launch { settings.setTheme(theme) }
    }

    fun useQuietFocus(on: Boolean) {
        viewModelScope.launch { settings.setQuietFocus(on) }
    }

    suspend fun loadRecordings() {
        try {
            recordings.value = api.call { recordings() }
        } catch (_: ApiException) {
            // refresh() reports connection problems
        }
    }

    suspend fun loadFocusHistory() {
        try {
            focusHistory.value = api.call { focusSessions(10) }.items
            // A session that ended through its notification or on the web has a break too.
            val last = focusHistory.value?.firstOrNull() ?: return
            val end = last.breakEnd ?: return
            if (resting.value == null && last.breakSeconds == 0 && last.id != rested && end > Instant.now()) resting.value = last
        } catch (_: ApiException) {
            // refresh() reports connection problems
        }
    }

    fun sendMeetings() = Jobs.sendRecordings(getApplication(), now = true)

    fun choose(uri: Uri) {
        viewModelScope.launch {
            try {
                chosen.value = inspect(getApplication(), uri)
            } catch (e: Unusable) {
                notify(e.message.orEmpty())
            }
        }
    }

    fun sendChosen(title: String) {
        val recording = chosen.value ?: return
        chosen.value = null
        viewModelScope.launch {
            try {
                recording.keep(getApplication(), title)
                unsent.value = MeetingService.waiting(getApplication())
                sendMeetings()
            } catch (e: Unusable) {
                notify(e.message.orEmpty())
            }
        }
    }

    fun forgetMeeting(id: String) {
        MeetingService.forget(getApplication(), id)
        unsent.value = MeetingService.waiting(getApplication())
    }

    fun readReminders() {
        shared.alerts.clearReminders()
        if ((work.value.reminders?.unread ?: 0) > 0) change({ readReminders() })
    }

    fun reload() {
        viewModelScope.launch { refresh() }
    }

    /** Runs one change, then refreshes everything it may have affected. */
    fun <T> change(request: suspend DoitService.() -> T, then: (T) -> Unit = {}) {
        if (!_busy.compareAndSet(expect = false, update = true)) return
        viewModelScope.launch {
            try {
                then(api.call(request))
            } catch (e: ApiException) {
                notify(e.message.orEmpty())
            }
            refresh()
            _busy.value = false
        }
    }

    /** A change that also works without a connection. */
    fun save(change: Change, then: () -> Unit = {}) {
        if (!_busy.compareAndSet(expect = false, update = true)) return
        viewModelScope.launch {
            try {
                val sent = shared.outbox.send(change)
                then()
                if (sent) refresh() else showUnsent()
            } catch (e: ApiException) {
                notify(e.message.orEmpty())
                refresh()
            }
            _busy.value = false
        }
    }

    private suspend fun showUnsent() {
        Jobs.checkNow(getApplication()) // waits for a connection by itself
        val today = saved.load<PlanDay>(SAVED_TODAY)
        val open = tasks.savedOpen()
        tasks.searchAgain()
        _work.update {
            it.copy(
                today = if (it.today?.day == today?.day) today else it.today, day = if (it.day?.day == today?.day) today else it.day,
                open = open, next = saved.load<Task>(SAVED_NEXT), error = "Can't reach DOIT.",
            )
        }
        NextWidget.draw(shared)
        shared.alerts.remindOf(open)
        notify("Saved on this phone. DOIT sends it when there is a connection.")
    }

    fun savePreferences(fields: Fields, then: () -> Unit = {}) = change({ savePreferences(fields).also { saved.save(SAVED_USER, it) } }) {
        _session.value = SessionState.SignedIn(it)
        then()
    }

    fun saveName(name: String) = change({ saveProfile(body("full_name" to name.trim())).also { saved.save(SAVED_USER, it) } }) {
        _session.value = SessionState.SignedIn(it)
        notify("Name updated.")
    }

    fun openDay(day: LocalDate?) {
        plannerDay.value = day
        _work.update { it.copy(day = it.today?.takeIf { t -> day == null || t.day == day }) }
        reload()
    }

    /** For the tabs above the tasks. Null without a connection. */
    suspend fun taskCounts(project: String?): TaskCounts? = try {
        api.call { counts(project) }
    } catch (_: ApiException) {
        null
    }

    fun openWeek(start: LocalDate?) {
        calendar.value = null
        weekStart.value = start
        viewModelScope.launch { loadWeek() }
    }

    private suspend fun loadWeek() {
        val start = weekStart.value ?: return
        try {
            val days = api.call { plannerWeek(start) }
            if (weekStart.value == start) week.value = days
        } catch (e: ApiException) {
            if (week.value?.firstOrNull()?.day != start) notify(e.message.orEmpty())
        }
    }

    /** Hides a reminder until later. This phone rings by itself, because the server is only asked every quarter of an hour. */
    fun snooze(reminder: Reminder, until: Instant) = change({ snooze(reminder.id, body("until" to until)) }) {
        shared.alerts.dismiss(reminder)
        if (reminder.taskId != null) shared.alerts.snooze(reminder.taskId, reminder.title, until)
    }

    fun remove(reminder: Reminder) = change({ removeReminder(reminder.id) }) { shared.alerts.dismiss(reminder) }

    fun openMonth(month: YearMonth?) {
        weekStart.value = null
        calendar.value = month
        viewModelScope.launch { loadMarks() }
    }

    private suspend fun loadMarks() {
        val days = monthGrid(calendar.value ?: return, firstWeekday())
        try {
            // Added to what is known, so the dots stay while someone goes back and forth.
            val new = api.call { planDays(days.first(), days.last()) }.associateBy { it.day }
            marks.update { it - days.toSet() + new }
        } catch (_: ApiException) {
            // The calendar works without its dots, and refresh() reports connection problems.
        }
    }

    fun openPeriod(days: Int) {
        progressDays.value = days
        reload()
    }

    /** Lengths that are left out are taken from the settings. */
    fun startFocus(taskId: String?, minutes: Int? = null, breakMinutes: Int? = null, then: () -> Unit = {}) {
        change({ startFocus(body("task_id" to taskId, "minutes" to minutes, "break_minutes" to breakMinutes)) }) { session ->
            resting.value = null
            _work.update { it.copy(focus = session) }
            then()
        }
    }

    /** The break is over or was skipped. How long it took goes to the statistics. */
    fun endBreak(leave: Boolean = true) {
        val session = resting.value ?: return
        val planned = session.breakMinutes * 60L
        val left = Duration.between(Instant.now(), session.breakEnd ?: Instant.now()).seconds.coerceAtLeast(0)
        if (rested != session.id) viewModelScope.launch {
            try {
                api.call { changeFocus(session.id, "break", body("seconds" to (planned - left).coerceIn(1, planned))) }
            } catch (_: ApiException) {
                // only a number in the statistics
            }
        }
        rested = session.id
        if (leave) resting.value = null
    }

    fun tellMeHowIAmDoing() = change({ briefing() }) {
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
