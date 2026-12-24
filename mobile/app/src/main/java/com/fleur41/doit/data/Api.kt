package com.fleur41.doit.data

import android.content.Context
import android.util.Log
import androidx.core.content.edit
import com.fleur41.doit.BuildConfig
import com.fleur41.doit.voice.MeetingFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/** `status` is 0 when the server could not be reached at all. */
class ApiException(message: String, val status: Int) : Exception(message)

private val JSON_TYPE = "application/json".toMediaType()

class Api(context: Context) {
    private val prefs = context.getSharedPreferences("doit", Context.MODE_PRIVATE)

    /** Keeps the refresh cookie between launches, in storage only this app can read. */
    private val cookies = object : CookieJar {
        override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
            val cookie = cookies.find { it.name == "doit_refresh" } ?: return
            prefs.edit(commit = true) {
                if (cookie.expiresAt > System.currentTimeMillis()) putString("cookie", cookie.toString()).putString("cookie_url", url.toString())
                else remove("cookie").remove("cookie_url")
            }
        }

        override fun loadForRequest(url: HttpUrl): List<Cookie> {
            val origin = prefs.getString("cookie_url", null)?.toHttpUrlOrNull() ?: return emptyList()
            val cookie = Cookie.parse(origin, prefs.getString("cookie", null) ?: return emptyList()) ?: return emptyList()
            return if (cookie.matches(url) && url.port == origin.port) listOf(cookie) else emptyList()
        }
    }
    private val http = OkHttpClient.Builder().cookieJar(cookies)
        .connectTimeout(8, TimeUnit.SECONDS)
        .callTimeout(120, TimeUnit.SECONDS).readTimeout(120, TimeUnit.SECONDS) // the assistant may think for a while
        .build()
    private val refreshLock = Mutex()

    @Volatile private var accessToken: String? = null

    var server: String
        get() = prefs.getString("server", null) ?: BuildConfig.SERVER_URL
        set(value) {
            val url = value.trim().trimEnd('/')
            prefs.edit { if (url.isEmpty()) remove("server") else putString("server", if ("://" in url) url else "http://$url") }
        }

    suspend fun signIn(path: String, body: JsonObject): User = keep(parse(call("POST", path, body.toBody())))

    /** Null means nobody is signed in. */
    suspend fun restore(): User? = try {
        keep(parse(call("POST", "/auth/refresh", emptyBody())))
    } catch (e: ApiException) {
        if (e.status == 401) null else throw e
    }

    suspend fun signOut() {
        try {
            call("POST", "/auth/logout", emptyBody())
        } catch (_: ApiException) {
            // Signing out must work offline too.
        }
        accessToken = null
        prefs.edit { remove("cookie").remove("cookie_url") }
    }

    suspend inline fun <reified T> get(path: String): T = parse(request("GET", path, null))
    suspend inline fun <reified T> post(path: String, body: JsonObject? = null): T = parse(request("POST", path, body))
    suspend inline fun <reified T> patch(path: String, body: JsonObject): T = parse(request("PATCH", path, body))
    suspend fun send(method: String, path: String, body: JsonObject? = null) {
        request(method, path, body)
    }

    suspend fun transcribe(audio: File): Transcript {
        val part = audio.asRequestBody("audio/mp4".toMediaType())
        val form = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart("audio", "speech.m4a", part).build()
        return parse(authorized("POST", "/voice/transcribe", form))
    }

    /** Its id lets the server recognise a recording that is sent twice. */
    suspend fun sendMeeting(meeting: MeetingFile, audio: File): Recording {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart("client_id", meeting.id).addFormDataPart("title", meeting.title)
            .addFormDataPart("started_at", meeting.startedAt.toString()).addFormDataPart("seconds", meeting.seconds.toString())
            .addFormDataPart("audio", "meeting.aac", audio.asRequestBody("audio/aac".toMediaType())).build()
        return parse(authorized("POST", "/recordings", form))
    }

    suspend fun speech(text: String, language: String): ByteArray = request(
        "POST", "/voice/speak", body("text" to text, "language" to language.takeIf(LANGUAGES::containsKey).orEmpty().ifEmpty { "en-IN" }),
    )

    @PublishedApi
    internal suspend fun request(method: String, path: String, body: JsonObject?): ByteArray =
        authorized(method, path, body?.toBody() ?: if (method == "GET" || method == "DELETE") null else emptyBody())

    private suspend fun authorized(method: String, path: String, body: RequestBody?): ByteArray {
        val used = accessToken
        return try {
            call(method, path, body)
        } catch (e: ApiException) {
            if (e.status != 401) throw e
            refreshLock.withLock { if (accessToken == used) keep(parse(call("POST", "/auth/refresh", emptyBody()))) }
            call(method, path, body)
        }
    }

    private fun keep(session: Session): User {
        accessToken = session.accessToken
        return session.user
    }

    private suspend fun call(method: String, path: String, body: RequestBody?): ByteArray = withContext(Dispatchers.IO) {
        val url = "$server/api/v1$path".toHttpUrlOrNull() ?: throw ApiException("$server is not a valid server address.", 0)
        val request = Request.Builder().url(url).method(method, body)
        accessToken?.let { request.header("Authorization", "Bearer $it") }
        try {
            http.newCall(request.build()).execute().use { response ->
                val bytes = response.body.bytes()
                if (!response.isSuccessful) throw ApiException(errorIn(bytes), response.code)
                bytes
            }
        } catch (_: IOException) {
            throw ApiException("Can't reach DOIT at $server. Check your connection.", 0)
        }
    }

    private fun errorIn(bytes: ByteArray): String = runCatching {
        json.parseToJsonElement(bytes.decodeToString()).jsonObject["error"]!!.jsonObject["message"]!!.jsonPrimitive.content
    }.getOrDefault("Something went wrong.")

    private fun emptyBody() = ByteArray(0).toRequestBody()
    private fun JsonObject.toBody() = toString().toRequestBody(JSON_TYPE)
}

inline fun <reified T> parse(bytes: ByteArray): T = try {
    json.decodeFromString(bytes.decodeToString())
} catch (e: IllegalArgumentException) { // also covers SerializationException
    Log.e("DOIT", "unreadable reply", e)
    throw ApiException("DOIT sent something this version can't read. Please update the app.", -1)
}

/** Builds a JSON object. Property names are written exactly as the backend expects them. */
fun body(vararg fields: Pair<String, Any?>): JsonObject = buildJsonObject {
    for ((name, value) in fields) put(name, value.toJson())
}

private fun Any?.toJson(): JsonElement = when (this) {
    null -> JsonNull
    is JsonElement -> this
    is Boolean -> JsonPrimitive(this)
    is Number -> JsonPrimitive(this)
    is List<*> -> JsonArray(map { it.toJson() })
    else -> JsonPrimitive(toString())
}
