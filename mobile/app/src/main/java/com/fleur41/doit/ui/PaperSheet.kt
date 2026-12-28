package com.fleur41.doit.ui

import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.PAPERS

/** Opens the phone's file picker for a document. */
@Composable
fun rememberPaperPicker(app: AppModel): () -> Unit {
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri -> uri?.let(app.chat::showPaper) }
    return {
        try {
            pick.launch(PAPERS)
        } catch (_: ActivityNotFoundException) {
            app.notify("This phone has no app to choose files with.")
        }
    }
}

/** Shows which document was chosen or shared before it is sent. With `choose`, the file picker opens at once. */
@Composable
fun PaperSheet(app: AppModel, choose: Boolean, ready: Boolean) {
    val pick = rememberPaperPicker(app)
    var asked by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        if (choose && !asked) pick()
        asked = true
    }
    val chosen by app.chat.paper.collectAsState()
    val paper = chosen ?: return
    val close = { app.chat.paper.value = null }
    Sheet("Read this document?", close) {
        Txt(paper.name, size = 17, weight = FontWeight.SemiBold)
        Txt("DOIT sums it up and suggests what to do because of it. Its text goes to Sarvam AI and stays in the conversation, so that you can ask about it.", size = 14, color = Palette.Muted)
        Btn("Sum it up", app.chat::sendPaper, Modifier.fillMaxWidth(), icon = Icons.Rounded.Bolt, enabled = ready)
        Btn("Cancel", close, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
    }
}
