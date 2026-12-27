package com.fleur41.doit.ui

import androidx.compose.runtime.LaunchedEffect
import com.fleur41.doit.data.sentenceWith
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.geometry.Rect
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.relocation.BringIntoViewRequester
import java.io.IOException
import kotlinx.coroutines.launch
import com.fleur41.doit.data.write
import com.fleur41.doit.data.saveToDownloads
import com.fleur41.doit.data.fileName
import com.fleur41.doit.data.TEXT_FILE
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.material.icons.rounded.Download
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.rememberLauncherForActivityResult
import android.os.Build
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Share
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.body

fun copyText(app: AppModel, context: Context, text: String) {
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("DOIT", text))
    if (Build.VERSION.SDK_INT < 33) app.notify("Copied.") // newer versions of Android say so themselves
}

fun shareText(context: Context, text: String) {
    val (subject, message) = splitEmail(text)
    val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, message)
    if (subject != null) send.putExtra(Intent.EXTRA_SUBJECT, subject)
    context.startActivity(Intent.createChooser(send, null))
}

/** A text to read. With the `words` of a search, the sentence that has them is marked, and the page scrolls there once. */
@Composable
fun Reading(text: String, words: List<String>? = null) = SelectionContainer {
    val box = Modifier.fillMaxWidth().background(Palette.Raised, RoundedCornerShape(18.dp)).padding(16.dp)
    val part = remember(text, words) { words?.let { sentenceWith(text, it) } }
    if (part == null) return@SelectionContainer Txt(text, box, size = 14)
    val view = remember { BringIntoViewRequester() }
    var top by remember { mutableStateOf<Int?>(null) }
    var shown by rememberSaveable { mutableStateOf(false) }
    val margin = with(LocalDensity.current) { 160.dp.toPx() }
    LaunchedEffect(top) {
        val at = top ?: return@LaunchedEffect
        if (shown) return@LaunchedEffect
        view.bringIntoView(Rect(0f, at - margin, 1f, at + margin))
        shown = true
    }
    Marked(text, part, Palette.Violet.copy(alpha = 0.4f), box.bringIntoViewRequester(view), size = 14) { top = it }
}

/** Text that DOIT wrote, ready to copy or to pass to any other app, such as email or WhatsApp. */
@Composable
fun WorkText(app: AppModel, title: String, text: String, words: List<String>? = null) {
    val context = LocalContext.current
    Reading(text, words)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Copy", { copyText(app, context, text) }, Modifier.weight(1f), Kind.Soft, Icons.Rounded.ContentCopy, small = true)
        Btn("Send with…", { shareText(context, text) }, Modifier.weight(1f), Kind.Soft, Icons.Rounded.Share, small = true)
        val save = rememberSaving(app, TEXT_FILE)
        IconBtn(Icons.Rounded.Download, "Save on this phone") { save(fileName(title), text.toByteArray()) }
    }
}

/** An email starts with "Subject: …". Returns the subject, or null when it is not an email, and the message. */
fun splitEmail(text: String): Pair<String?, String> {
    val first = text.lineSequence().first()
    if (!first.startsWith("Subject:")) return null to text
    return first.removePrefix("Subject:").trim() to text.removePrefix(first).trim()
}

/** Lets DOIT do a task, shows what it wrote, and takes changes. */
@Composable
fun TaskWork(app: AppModel, task: Task, busy: Boolean) {
    var note by rememberSaveable { mutableStateOf("") }
    var questions by remember(task.id) { mutableStateOf(emptyList<String>()) }
    fun run(instructions: String, mayAsk: Boolean = true) =
        app.change({ doTask(task.id, body("instructions" to instructions, "may_ask" to mayAsk)) }) {
            questions = it.questions
            if (questions.isEmpty()) note = ""
        }
    if (questions.isNotEmpty() && !task.done) {
        var answers by remember(questions) { mutableStateOf(emptyMap<String, String>()) }
        val answered = questions.filter { !answers[it].isNullOrBlank() }
        Txt("DOIT needs to know this first, so that it can write the real thing.", color = Palette.Muted)
        for (q in questions) Labelled(q) { Field("Your answer", answers[q].orEmpty(), { answers = answers + (q to it.take(1000)) }) }
        return Btn(
            if (answered.isEmpty()) "Skip and write it anyway" else "Do it for me",
            { run("Do this task for me.\n\n" + answered.joinToString("\n\n") { "$it\n${answers[it]?.trim()}" }, mayAsk = false) },
            Modifier.fillMaxWidth(), icon = Icons.Rounded.AutoAwesome, working = busy,
        )
    }
    if (task.output.isNotEmpty()) WorkText(app, task.title, task.output)
    if (task.done) return
    val written = task.output.isNotEmpty()
    Field(if (written) "What should change?" else "Anything DOIT should know? (optional)", note, { note = it.take(2000) })
    Btn(if (written) "Do it again" else "Do it for me", { run(note.trim()) }, Modifier.fillMaxWidth(), icon = Icons.Rounded.AutoAwesome, working = busy)
}

/** Saves in Downloads/DOIT. Before Android 10, asks where to put the file. */
@Composable
fun rememberSaving(app: AppModel, type: String): (name: String, content: ByteArray) -> Unit {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    fun save(action: suspend () -> String) {
        scope.launch {
            app.notify(
                try {
                    action()
                } catch (_: IOException) {
                    "This phone could not save the file. Check that it has free space."
                },
            )
        }
    }
    var asked by remember { mutableStateOf<ByteArray?>(null) }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(type)) { file ->
        val content = asked
        if (file != null && content != null) save {
            write(context, file, content)
            "Saved."
        }
    }
    return { name, content ->
        if (Build.VERSION.SDK_INT >= 29) save { "Saved as ${saveToDownloads(context, name, type, content)} in Downloads, folder DOIT." }
        else {
            asked = content
            pick.launch(name)
        }
    }
}
