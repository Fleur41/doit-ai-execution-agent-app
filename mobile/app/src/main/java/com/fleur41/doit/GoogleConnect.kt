package com.fleur41.doit

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.core.net.toUri

/** Opens Google's page in the phone's browser, on top of DOIT. Google refuses to be shown inside an app. */
fun openInBrowser(activity: Context, url: String): Boolean = try {
    val tab = Bundle().apply { putBinder("android.support.customtabs.extra.SESSION", null) }
    activity.startActivity(Intent(Intent.ACTION_VIEW, url.toUri()).putExtras(tab))
    true
} catch (_: ActivityNotFoundException) {
    false
}

/** Passes Google's answer on to the main screen, which also closes the browser page above it. */
class GoogleReturn : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startActivity(
            Intent(this, MainActivity::class.java).setData(intent.data)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        )
        finish()
    }
}

/** Google's answer in a `doit://google?…` link, or null for anything else. */
fun googleAnswer(link: Uri?): Map<String, String>? {
    if (link?.scheme != "doit" || link.host != "google") return null
    return listOf("state", "code", "error").associateWith { link.getQueryParameter(it).orEmpty() }
}
