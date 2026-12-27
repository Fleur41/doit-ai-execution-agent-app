package com.fleur41.doit.data

import androidx.core.net.toUri

/** A page that was shared from another app or copied. `title` is what that app calls it, if it said so. */
data class WebPage(val url: String, val title: String) {
    val site get() = siteOf(url)
}

fun siteOf(url: String): String = url.toUri().host?.removePrefix("www.") ?: url

private val ADDRESS = Regex("""https?://[^\s<>"]+""", RegexOption.IGNORE_CASE)

/** Browsers share the address alone. Other apps put words around it, such as "Look at this: https://…". */
fun pageIn(text: String, subject: String = ""): WebPage? {
    val found = ADDRESS.find(text) ?: return null
    var url = found.value.trimEnd('.', ',', ';', ':', '!', '?', '\'', '»', '”', '’', ']')
    if (url.endsWith(')') && '(' !in url) url = url.trimEnd(')')
    if (url.length > 2000 || url.toUri().host.isNullOrEmpty()) return null
    val words = text.replace(found.value, " ").trim().replace(Regex("\\s+"), " ").trimEnd(':', '-', ' ')
    return WebPage(url, subject.trim().ifEmpty { words }.take(200))
}
