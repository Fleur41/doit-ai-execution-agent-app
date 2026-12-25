package com.fleur41.doit

import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.body
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.util.concurrent.atomic.AtomicInteger

internal const val USER = """{"id":"u","email":"a@b.co","full_name":"Asha","preferences":{"timezone":"Africa/Nairobi","language":"en-IN","work_start":"09:00:00",
    "work_end":"18:00:00","focus_minutes":25,"break_minutes":5,"voice_replies":true,"reminders_enabled":true,"onboarded":true}}"""

internal fun answer(json: String, code: Int = 200) = MockResponse.Builder().code(code).setHeader("Content-Type", "application/json").body(json).build()

@RunWith(RobolectricTestRunner::class)
class ApiTest {
    @get:Rule val folder = TemporaryFolder()
    private val server = MockWebServer()
    private lateinit var settings: LocalSettings
    private lateinit var api: Api

    @Before
    fun start() = runBlocking {
        server.start()
        settings = LocalSettings(PreferenceDataStoreFactory.create { folder.root.resolve("test.preferences_pb") })
        settings.setServer(server.url("/").toString())
        api = Api(settings)
    }

    @After
    fun stop() = server.close()

    private fun serve(reply: (RecordedRequest) -> MockResponse) {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest) = reply(request)
        }
    }

    private suspend fun failure(request: suspend () -> Unit): ApiException = try {
        request()
        throw AssertionError("should have failed")
    } catch (e: ApiException) {
        e
    }

    @Test
    fun anExpiredSignInIsRenewedOnceForAllRequests() = runBlocking {
        val renewals = AtomicInteger()
        serve { r ->
            when {
                r.url.encodedPath.endsWith("/auth/refresh") -> answer("""{"access_token":"new${renewals.incrementAndGet()}","user":$USER}""")
                r.headers["Authorization"] == "Bearer new1" -> answer("""{"ai_enabled":true}""")
                else -> answer("""{"error":{"message":"expired"}}""", 401)
            }
        }
        val replies = coroutineScope { List(12) { async { api.call { status() } } }.awaitAll() }
        assertTrue(replies.all { it.aiEnabled })
        assertEquals(1, renewals.get())
    }

    @Test
    fun theCookieIsKeptAndSentOnlyToTheSameServer() = runBlocking {
        val session = MockResponse.Builder().setHeader("Content-Type", "application/json").body("""{"access_token":"t","user":$USER}""")
        serve { r ->
            if (r.url.encodedPath.endsWith("/login")) session.addHeader("Set-Cookie", "doit_refresh=secret; Path=/api/v1/auth; Max-Age=900; HttpOnly").build()
            else answer("""{"access_token":"t2","user":$USER}""", if (r.headers["Cookie"] == "doit_refresh=secret") 200 else 401)
        }
        assertEquals("Asha", api.signIn { login(body("email" to "a@b.co", "password" to "x")) }.fullName)
        assertEquals("u", Api(settings).restore()?.id) // as after a restart
        settings.setCookie(null)
        assertNull(Api(settings).restore())
    }

    @Test
    fun failuresCarryTheServersMessage() = runBlocking {
        serve { answer("""{"error":{"code":"x","message":"That time has passed."}}""", 422) }
        val e = failure { api.call { propose(body("available_minutes" to 60)) } }
        assertEquals("That time has passed." to 422, e.message to e.status)
        serve { answer("<html>", 502) }
        assertEquals("Something went wrong.", failure { api.call { status() } }.message)
    }

    @Test
    fun answersThatMakeNoSenseAreReportedNotThrown() = runBlocking {
        serve { answer("""{"items":[{"id":1}],"total":1}""") }
        assertEquals(-1, failure { api.call { tasks("open", 50, 0) } }.status)
        serve { answer("not json") }
        assertEquals(-1, failure { api.call { status() } }.status)
    }

    @Test
    fun aServerThatIsGoneIsAConnectionProblem() = runBlocking {
        server.close()
        val e = failure { api.call { status() } }
        assertEquals(0, e.status)
        assertTrue(e.message, "Check your connection" in e.message.orEmpty())
        settings.setServer("not a server")
        assertTrue("not a valid server address" in failure { api.call { status() } }.message.orEmpty())
    }

    @Test
    fun emptyAnswersAndClearedFieldsWork() = runBlocking {
        serve { if (it.method == "GET") answer("null") else MockResponse.Builder().code(204).build() }
        assertNull(api.call { activeFocus() }.body())
        server.takeRequest()
        api.call { changeTask("t1", body("deadline" to null, "steps" to listOf("a"))) }
        val sent = server.takeRequest()
        assertEquals("""{"deadline":null,"steps":["a"]}""", sent.body?.utf8())
        assertEquals("/api/v1/tasks/t1", sent.url.encodedPath)
        api.call { deleteTask("t1") }
    }

    @Test
    fun serverAddressesMayBeTypedLoosely() = runBlocking {
        settings.setServer(" 192.168.1.20:8000/ ")
        assertEquals("http://192.168.1.20:8000", settings.server.first())
        settings.setServer("")
        assertEquals(BuildConfig.SERVER_URL, settings.server.first())
    }
}
