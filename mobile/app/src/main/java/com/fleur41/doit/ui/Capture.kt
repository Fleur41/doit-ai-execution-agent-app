package com.fleur41.doit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountTree
import androidx.compose.material.icons.rounded.Checklist
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.PhotoCamera
import androidx.compose.material.icons.rounded.RecordVoiceOver
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.fleur41.doit.AppModel
import com.fleur41.doit.Opening

private class Way(val icon: ImageVector, val tint: Color, val title: String, val what: String, val screen: String, val opening: Opening? = null)

/** Every way to hand something to DOIT, in one place. */
@Composable
fun Capture(app: AppModel, onClose: () -> Unit, open: (String) -> Unit) = Sheet("What's on your mind?", onClose) {
    val ways = listOf(
        Way(Icons.Rounded.Mic, Palette.Pink, "Say it", "DOIT listens and sorts it out", "assistant", Opening(listen = true)),
        Way(Icons.Rounded.PhotoCamera, Palette.Violet, "Use a photo", "Of a list or a whiteboard", "assistant", Opening(photo = true)),
        Way(Icons.Rounded.Checklist, Palette.Green, "Add a task", "Type it in yourself", "task"),
        Way(Icons.Rounded.AccountTree, Palette.Lilac, "Break down a goal", "Into small steps with times", "assistant", Opening("Break this down into small tasks: ")),
        Way(Icons.Rounded.Email, Palette.Blue, "Write an email", "Say who and what about", "assistant", Opening("Write an email to ")),
        Way(Icons.Rounded.Groups, Palette.Orange, "Plan a meeting", "Finds time that is free", "assistant", Opening("Plan a 30 minute meeting with ")),
        Way(Icons.Rounded.RecordVoiceOver, Palette.Red, "Record a meeting", "Get minutes and tasks", "meetings"),
    )
    Column(Modifier.verticalScroll(rememberScrollState()), Arrangement.spacedBy(10.dp)) {
        for (row in ways.chunked(2)) Row(Modifier.height(IntrinsicSize.Min), Arrangement.spacedBy(10.dp)) {
            for (way in row) Column(
                Modifier.weight(1f).fillMaxHeight().clip(RoundedCornerShape(20.dp)).background(way.tint.copy(alpha = 0.12f)).clickable(role = Role.Button) {
                    onClose()
                    way.opening?.let(app.chat::begin)
                    open(way.screen)
                }.padding(16.dp),
                Arrangement.spacedBy(6.dp),
            ) {
                Icon(way.icon, null, tint = way.tint)
                Txt(way.title, weight = FontWeight.SemiBold)
                Txt(way.what, size = 13, color = Palette.Muted)
            }
        }
    }
}
