package com.fleur41.doit

import com.fleur41.doit.data.WebPage
import com.fleur41.doit.data.pageIn
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class WebPageTest {
    @Test
    fun aBrowserSendsTheAddressAndTheTitle() {
        val page = pageIn("https://www.bread.example/a?b=1#c", "Sourdough")!!
        assertEquals(WebPage("https://www.bread.example/a?b=1#c", "Sourdough"), page)
        assertEquals("bread.example", page.site)
    }

    @Test
    fun otherAppsPutWordsAroundIt() {
        assertEquals(WebPage("https://a.example/x", "Look at this"), pageIn("Look at this:\nhttps://a.example/x."))
        assertEquals("https://a.example/x", pageIn("(see https://a.example/x)")!!.url)
        assertEquals("https://a.example/Bread_(food)", pageIn("https://a.example/Bread_(food)")!!.url)
    }

    @Test
    fun textWithoutAnAddressIsNoPage() {
        for (text in listOf("", "hello", "javascript:alert(1)", "https://", "file:///etc/passwd", "https://a.example/" + "x".repeat(2000)))
            assertNull(text.take(20), pageIn(text))
    }
}
