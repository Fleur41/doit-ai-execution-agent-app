package com.fleur41.doit

import android.Manifest
import android.content.Context
import android.net.Uri
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Conversation
import com.fleur41.doit.data.Execution
import com.fleur41.doit.data.ExecutionStatus
import com.fleur41.doit.data.Message
import com.fleur41.doit.data.NoPaper
import com.fleur41.doit.data.NoPhoto
import com.fleur41.doit.data.Paper
import com.fleur41.doit.data.Photo
import com.fleur41.doit.data.Preview
import com.fleur41.doit.data.TaskDraft
import com.fleur41.doit.data.WebPage
import com.fleur41.doit.data.body
import com.fleur41.doit.data.openPaper
import com.fleur41.doit.data.openPhoto
import com.fleur41.doit.data.takenPhoto
import com.fleur41.doit.voice.LiveWords
import com.fleur41.doit.voice.Recorder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import java.time.Instant
import java.util.UUID

/** `spokenIn` is set when the message was spoken: the reply is then read out in the same language. A `photo`, `page` or `paper` is sent instead of the text. */
data class Outgoing(val text: String, val spokenIn: String?, val photo: Photo? = null, val page: WebPage? = null, val paper: Paper? = null, val id: String = UUID.randomUUID().toString())

data class ChatState(
    val conversation: String? = null,
    val messages: List<Message> = emptyList(),
    val sending: Outgoing? = null,
    val error: String? = null,
    val transcribing: Boolean = false,
    val previous: List<Conversation> = emptyList(),
    val photo: Photo? = null, // what this conversation started with, to compare with the tasks that were found
    val more: Boolean = false, // there are messages before the first one
    val loadingEarlier: Boolean = false,
    val opening: Boolean = false,
    val wanted: String? = null, // the message that a search found, to open the conversation there
    val words: List<String> = emptyList(), // what the search was for
) {
    val waiting get() = transcribing || (sending != null && error == null)
    val blank get() = messages.isEmpty() && sending == null
}

/** The server sends the messages in pages of this size. */
const val MESSAGES = 100

/** With an older page in front, unless something else was opened meanwhile. A server from before there were pages sends the same ones again. */
fun ChatState.withEarlier(before: String, page: List<Message>): ChatState {
    if (messages.firstOrNull()?.id != before) return this
    val known = messages.map { it.id }.toSet()
    val new = page.filter { it.id !in known }
    return copy(messages = new + messages, more = new.size == MESSAGES, loadingEarlier = false)
}

/** How another screen starts a conversation: with the first words written, by listening at once, or with a photo or a document. */
data class Opening(val text: String = "", val listen: Boolean = false, val photo: Boolean = false, val paper: Boolean = false)

/** What people often ask next. Nothing while something waits for a decision, because that comes first. */
fun followUps(messages: List<Message>): List<String> {
    val last = messages.lastOrNull() ?: return emptyList()
    if (last.role == "user" || last.engine in setOf("error", "basic")) return emptyList() // without the AI, none of them would work
    if (last.executions.any { it.status == ExecutionStatus.Proposed || it.status == ExecutionStatus.Failed || it.result?.containsKey("questions") == true }) return emptyList()
    return listOfNotNull(
        "Make it shorter".takeIf { last.content.length > 280 }, "Add this to my tasks".takeIf { last.executions.isEmpty() },
        "Draft an email about this", "What should I do next?",
    )
}

/** The conversation with the agent. It lives in the app model, so leaving the screen does not lose a reply. */
class Chat(private val context: Context, private val app: AppModel, private val scope: CoroutineScope) {
    private val _state = MutableStateFlow(ChatState())
    val state: StateFlow<ChatState> = _state.asStateFlow()
    private val live = LiveWords(app.api, scope)
    val words = live.words
    val recorder = Recorder(context, scope, live, ::transcribe, app::notify)

    /** Spoken words to change before they are sent. The message box takes them once. */
    val draft = MutableStateFlow<String?>(null)
    private var editing = false

    fun finishTalking(edit: Boolean = false) {
        editing = edit
        recorder.stop()
    }
    private var work: Job? = null

    private val user get() = (app.session.value as? SessionState.SignedIn)?.user

    private var opening: Opening? = null

    /** Chosen or shared, but only sent after a look at it: any app can hand one over. */
    val photo = MutableStateFlow<Photo?>(null)

    /** Reads the photo that was just taken when `uri` is null. */
    fun show(uri: Uri?) {
        scope.launch {
            try {
                photo.value = if (uri == null) takenPhoto(context) else openPhoto(context, uri)
            } catch (e: NoPhoto) {
                app.notify(e.message.orEmpty())
            }
        }
    }

    /** Shared or copied, and like a photo only sent after a look at it. */
    val page = MutableStateFlow<WebPage?>(null)

    /** What to do with it arrives in a new conversation. */
    fun sendPage() {
        val chosen = page.value ?: return
        if (_state.value.waiting) return
        page.value = null
        app.speaker.stop()
        work?.cancel()
        _state.value = ChatState()
        deliver(Outgoing(chosen.url, null, page = chosen))
    }

    /** A document, which is also only sent after a look at its name. */
    val paper = MutableStateFlow<Paper?>(null)

    fun showPaper(uri: Uri) {
        scope.launch {
            try {
                paper.value = openPaper(context, uri)
            } catch (e: NoPaper) {
                app.notify(e.message.orEmpty())
            }
        }
    }

    /** Its summary and what to do because of it arrive in a new conversation, where the user can ask about it. */
    fun sendPaper() {
        val chosen = paper.value ?: return
        if (_state.value.waiting) return
        paper.value = null
        app.speaker.stop()
        work?.cancel()
        _state.value = ChatState()
        deliver(Outgoing(chosen.name, null, paper = chosen))
    }

    /** Its tasks arrive in a new conversation. */
    fun sendPhoto() {
        val chosen = photo.value ?: return
        if (_state.value.waiting) return
        photo.value = null
        app.speaker.stop()
        work?.cancel()
        _state.value = ChatState(photo = chosen)
        deliver(Outgoing("Tasks from a photo", null, chosen))
    }

    /** Prepares a new conversation. One that still waits for its reply is kept. */
    fun begin(with: Opening) {
        if (_state.value.waiting) return
        open(null)
        opening = with
    }

    /** Only once, so that turning the phone does not start listening again. */
    fun takeOpening(): Opening? = opening.also { opening = null }

    /** Leaves nothing on the screen, and asks the server for nothing: after signing out it would only refuse. */
    fun forget() {
        work?.cancel()
        recorder.stop(discard = true)
        app.speaker.stop()
        _state.value = ChatState()
    }

    /** Opens a conversation, or a blank one when `id` is null. With `at`, as far back as that message. */
    fun open(id: String?, at: String? = null, words: List<String> = emptyList()) {
        forget()
        _state.value = ChatState(conversation = id, opening = id != null)
        if (user == null) return
        work = scope.launch {
            try {
                if (id == null) {
                    val previous = app.api.call { conversations() }.items
                    _state.update { it.copy(previous = previous) }
                } else {
                    val messages = app.api.call { messages(id) }
                    var loaded = ChatState(id, messages, more = messages.size == MESSAGES)
                    while (at != null && loaded.more && loaded.messages.none { it.id == at }) {
                        val first = loaded.messages.first().id
                        loaded = loaded.withEarlier(first, app.api.call { messages(id, first) })
                    }
                    _state.value = loaded.copy(wanted = at?.takeIf { loaded.messages.any { m -> m.id == at } }, words = words)
                }
            } catch (e: ApiException) {
                _state.update { it.copy(opening = false) }
                app.notify(e.message.orEmpty())
            }
        }
    }

    fun showEarlier() {
        val id = _state.value.conversation ?: return
        val first = _state.value.messages.firstOrNull()?.id ?: return
        if (_state.value.loadingEarlier) return
        _state.update { it.copy(loadingEarlier = true) }
        scope.launch {
            try {
                val page = app.api.call { messages(id, first) }
                _state.update { it.withEarlier(first, page) }
            } catch (e: ApiException) {
                _state.update { it.copy(loadingEarlier = false) }
                app.notify(e.message.orEmpty())
            }
        }
    }

    fun send(text: String, spokenIn: String? = null) {
        if (text.isNotBlank() && !_state.value.waiting) deliver(Outgoing(text.trim(), spokenIn))
    }

    /** Sends the same message again. Its id lets the server recognise it, so nothing runs twice. */
    fun retry() {
        _state.value.sending?.let(::deliver)
    }

    private fun deliver(message: Outgoing) {
        _state.update { it.copy(sending = message, error = null, wanted = null) }
        work = scope.launch {
            try {
                val reply = if (message.photo != null) app.api.sendPhoto(message.photo, message.id)
                else if (message.paper != null) app.api.sendPaper(message.paper, message.id)
                else if (message.page != null) app.api.call { sendLink(body("url" to message.page.url, "title" to message.page.title, "client_id" to message.id)) }
                else {
                    val fields = body("content" to message.text, "conversation_id" to _state.value.conversation, "client_id" to message.id,
                        "calendar" to app.phone.meetings())
                    app.api.call { sendMessage(fields) }
                }
                val mine = Message(message.id, reply.conversationId, "user", message.text, null, emptyList())
                _state.update { it.copy(conversation = reply.conversationId, messages = it.messages + mine + reply, sending = null) }
                app.reload()
                // Asked to open an app, DOIT does so at once: nothing is changed or sent.
                val wanted = reply.executions.lastOrNull { it.status == ExecutionStatus.Proposed && it.preview is Preview.OpenApp }
                if (wanted != null && app.visible) openApp(wanted, (wanted.preview as Preview.OpenApp).app)
                else if (message.spokenIn != null && reply.engine != "error" && user?.preferences?.voiceReplies == true) {
                    app.speaker.speak(reply.content, message.spokenIn)
                }
            } catch (e: ApiException) {
                _state.update { it.copy(error = e.message) }
            }
        }
    }

    private fun transcribe(audio: File) {
        val edit = editing.also { editing = false }
        _state.update { it.copy(transcribing = true) }
        work = scope.launch {
            try {
                val heard = live.finish() ?: app.api.transcribe(audio)
                _state.update { it.copy(transcribing = false) }
                if (edit) draft.value = heard.text else send(heard.text, heard.language ?: user?.preferences?.language)
            } catch (e: ApiException) {
                app.notify(e.message.orEmpty())
            } finally {
                audio.delete()
                _state.update { it.copy(transcribing = false) }
            }
        }
    }

    fun decide(execution: Execution, approve: Boolean) =
        app.change({ if (approve) approve(execution.id) else reject(execution.id) }, ::replace)

    /** One confirmation for several suggestions. */
    fun decideTogether(approve: List<Execution>, reject: List<Execution>) =
        app.change({ decide(body("approve" to approve.map { it.id }, "reject" to reject.map { it.id })) }) { it.forEach(::replace) }

    fun sendText(e: Execution, number: String, message: String) = act(e) {
        if (app.phone.canText && app.phone.may(Manifest.permission.SEND_SMS)) app.phone.sendText(number, message)
        else app.phone.openText(number, message)
    }

    fun openEmail(e: Execution, address: String, subject: String, text: String) = act(e) { app.phone.openEmail(address, subject, text) }

    fun addMeeting(e: Execution, meeting: Preview.Meeting) = act(e) { app.phone.addMeeting(meeting) }

    /** Does something on the phone once, then records it with the server. */
    private fun act(e: Execution, action: suspend () -> Unit) = app.change({
        if (!app.settings.hasFinished(e.id)) {
            action()
            app.settings.setFinished(e.id)
        }
        approve(e.id)
    }, ::replace)

    /** The server sends the email or adds the meeting, using the connected Google account. */
    fun withGoogle(e: Execution, to: String = "") =
        app.change({ approve(e.id, body("google" to true, "to" to to)) }, ::replace)

    fun openApp(e: Execution, name: String) = act(e) { app.phone.openApp(name) }

    fun sendIn(e: Execution, name: String, number: String, message: String) = act(e) { app.phone.sendIn(name, number, message) }

    fun edit(execution: Execution, tasks: List<TaskDraft>, minutes: Int, project: String, then: () -> Unit) = app.change({
        editExecution(execution.id, body("tasks" to tasks, "available_minutes" to minutes, "project" to project))
    }) {
        replace(it)
        then()
    }

    /** `message` is null when the user did not touch the text: with other dates, the server then writes it again. */
    fun editMessage(execution: Execution, dates: List<Instant?>, message: String?, then: () -> Unit) = app.change({
        editMessage(execution.id, body("dates" to dates, "message" to message))
    }) {
        replace(it)
        then()
    }

    private fun replace(updated: Execution) = _state.update { s ->
        s.copy(messages = s.messages.map { m -> m.copy(executions = m.executions.map { if (it.id == updated.id) updated else it }) })
    }
}
