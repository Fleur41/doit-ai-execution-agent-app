package com.fleur41.doit.ui

import android.content.ActivityNotFoundException
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.PhotoCamera
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.cameraTarget

/** Takes or chooses a photo, then shows it before anything is sent. `asking` is set while there is none yet. */
@Composable
fun PhotoSheet(app: AppModel, asking: Boolean, ready: Boolean, stopAsking: () -> Unit) {
    val context = LocalContext.current
    val photo by app.chat.photo.collectAsState()
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicture()) { taken -> if (taken) app.chat.show(null) }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri -> uri?.let(app.chat::show) }
    val choosePaper = rememberPaperPicker(app)
    val chosen = photo
    if (chosen != null) Sheet("Find the tasks in this photo?", { app.chat.photo.value = null }) {
        Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(14.dp)) {
            Image(
                remember(chosen) { chosen.image.asImageBitmap() }, "Your photo",
                Modifier.fillMaxWidth().heightIn(max = 380.dp).clip(RoundedCornerShape(18.dp)), contentScale = ContentScale.Fit,
            )
            Txt("Sarvam AI reads it once. DOIT does not keep the photo.", size = 13, color = Palette.Muted)
            Btn("Find the tasks", app.chat::sendPhoto, Modifier.fillMaxWidth(), icon = Icons.Rounded.Bolt, enabled = ready)
            Btn("Cancel", { app.chat.photo.value = null }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
        }
    } else if (asking) Sheet("A photo or a document", stopAsking) {
        Txt("DOIT finds the tasks on a photo of a list, a whiteboard or a letter. It sums up a document and answers questions about it.", color = Palette.Muted)
        Btn("Take a photo", {
            stopAsking()
            try {
                camera.launch(cameraTarget(context))
            } catch (_: ActivityNotFoundException) {
                app.notify("No camera app was found.")
            }
        }, Modifier.fillMaxWidth(), icon = Icons.Rounded.PhotoCamera)
        Btn("Choose a photo", {
            stopAsking()
            gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.PhotoLibrary)
        Btn("Choose a document", {
            stopAsking()
            choosePaper()
        }, Modifier.fillMaxWidth(), Kind.Soft, Icons.Rounded.Description)
    }
}
