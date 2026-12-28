package com.fleur41.doit.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.OpenInNew
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.fleur41.doit.AppModel
import com.fleur41.doit.data.siteOf

/** Shows a shared or copied page before the server opens it: any app can hand one over. */
@Composable
fun PageSheet(app: AppModel, ready: Boolean) {
    val shown by app.chat.page.collectAsState()
    val page = shown ?: return
    Sheet("Save this page?", { app.chat.page.value = null }) {
        if (page.title.isNotEmpty()) Txt(page.title, size = 17, weight = FontWeight.SemiBold)
        Txt(page.url.take(200), size = 13, color = Palette.Muted)
        Txt("DOIT opens the page and suggests a task, to read it or to do what it is about.", size = 14, color = Palette.Muted)
        Btn("Make a task of it", app.chat::sendPage, Modifier.fillMaxWidth(), icon = Icons.Rounded.Bolt, enabled = ready)
        Btn("Cancel", { app.chat.page.value = null }, Modifier.fillMaxWidth(), Kind.Ghost, small = true)
    }
}

/** Opens a saved page in the browser. Shows the site, so that people see where they are going. */
@Composable
fun PageLink(app: AppModel, url: String) {
    val context = LocalContext.current
    Row(
        Modifier.clickable(role = Role.Button, onClickLabel = "Open the page") { openPage(app, context, url) }.heightIn(min = 40.dp),
        Arrangement.spacedBy(7.dp), Alignment.CenterVertically,
    ) {
        Icon(Icons.AutoMirrored.Rounded.OpenInNew, null, Modifier.size(16.dp), Palette.Lilac)
        Txt(siteOf(url), size = 14, weight = FontWeight.SemiBold, color = Palette.Lilac)
    }
}

/** Opens the video call of a meeting. */
@Composable
fun JoinButton(app: AppModel, link: String, title: String) {
    val context = LocalContext.current
    if (link.startsWith("https://")) Btn("Join", { openPage(app, context, link) }, Modifier.semantics { contentDescription = "Join $title" }, Kind.Soft, Icons.Rounded.Videocam, small = true)
}

private fun openPage(app: AppModel, context: Context, url: String) = try {
    context.startActivity(Intent(Intent.ACTION_VIEW, url.toUri()).addCategory(Intent.CATEGORY_BROWSABLE))
} catch (_: ActivityNotFoundException) {
    app.notify("No browser was found.")
}
