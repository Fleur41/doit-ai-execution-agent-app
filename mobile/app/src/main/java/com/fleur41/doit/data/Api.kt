package com.fleur41.doit.data

import android.util.Base64
import android.util.Log
import com.fleur41.doit.voice.MeetingFile
import com.squareup.moshi.JsonDataException
import com.squareup.moshi.JsonEncodingException
import java.io.File
import java.io.IOException
import java.lang.reflect.Type
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import okhttp3.Authenticator
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.Dispatcher
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.ResponseBody
import okhttp3.ResponseBody.Companion.toResponseBody
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import retrofit2.Converter
import retrofit2.Retrofit
import retrofit2.await
import retrofit2.converter.moshi.MoshiConverterFactory

/** `status` is 0 when the server could not be reached at all, and -1 when its answer made no sense. */
class ApiException(message: String, val status: Int) : IOException(message) {
    /** Trying again later may help. */
    val temporary get() = status == 0 || status >= 500 || status == 429
}

/** Signs requests, renews the sign-in when it runs out, and turns every failure into an [ApiException]. */
class Api(private val settings: LocalSettings) {
    @Volatile private var accessToken: String? = null
    @Volatile private var built: Pair<String, DoitService>? = null

    /** Keeps the refresh cookie between launches, in storage only this app can read. OkHttp calls this on its own threads. */
    private val cookies = object : CookieJar {
        override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
            val cookie = cookies.find { it.name == "doit_refresh" } ?: return
            val live = cookie.expiresAt > System.currentTimeMillis()
            runBlocking { settings.setCookie(if (live) SavedCookie(cookie.toString(), url.toString()) else null) }
        }

        override fun loadForRequest(url: HttpUrl): List<Cookie> {
            val saved = runBlocking { settings.cookie.first() } ?: return emptyList()
            val origin = saved.url.toHttpUrlOrNull() ?: return emptyList()
            val cookie = Cookie.parse(origin, saved.cookie) ?: return emptyList()
            return if (cookie.matches(url) && url.port == origin.port) listOf(cookie) else emptyList()
        }
    }

    private val signedAndChecked = Interceptor { chain ->
        val request = chain.request()
        val signed = accessToken?.let { request.newBuilder().header("Authorization", "Bearer $it").build() } ?: request
        try {
            chain.proceed(signed).use { response ->
                val bytes = response.body.bytes() // read here, so that a connection lost halfway is reported like any other
                if (!response.isSuccessful) throw ApiException(errorIn(bytes.decodeToString()), response.code)
                response.newBuilder().body(bytes.toResponseBody(response.body.contentType())).build()
            }
        } catch (e: ApiException) {
            throw e
        } catch (_: IOException) {
            val url = request.url
            throw ApiException("Can't reach DOIT at ${url.scheme}://${url.host}:${url.port}. Check your connection.", 0)
        }
    }

    private val plain = OkHttpClient.Builder().cookieJar(cookies).addInterceptor(signedAndChecked)
        .dispatcher(Dispatcher().apply { maxRequestsPerHost = 16 }) // one refresh of the screens makes ten requests
        .connectTimeout(8, TimeUnit.SECONDS)
        .callTimeout(120, TimeUnit.SECONDS).readTimeout(120, TimeUnit.SECONDS) // the assistant may think for a while
        .build()

    /** The access token lasts minutes. Requests that fail together renew it only once. */
    private val renewing = Authenticator { _, response ->
        if (response.priorResponse != null || "/auth/" in response.request.url.encodedPath) return@Authenticator null
        synchronized(this) {
            val used = response.request.header("Authorization")
            if (accessToken == null || "Bearer $accessToken" == used) try {
                keep(service(baseUrl(), plain).refresh().execute().body()!!)
            } catch (e: ApiException) {
                if (e.status == 401) return@Authenticator null
                throw e
            }
            response.request.newBuilder().header("Authorization", "Bearer $accessToken").build()
        }
    }
    private val http = plain.newBuilder().authenticator(renewing).build()

    /** Without the interceptor, which reads answers to their end. This one has none. */
    private val open = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).build()

    /** Starts to send what the microphone hears. The access token goes first, and has to be good: there is no second try. */
    suspend fun live(listener: WebSocketListener): WebSocket = withContext(Dispatchers.IO) {
        val url = "${baseUrl()}/api/v1/voice/live".toHttpUrlOrNull() ?: throw ApiException("The server address is not valid.", 0)
        val token = synchronized(this@Api) {
            if (expiresAt(accessToken) < System.currentTimeMillis() + 30_000) keep(service(baseUrl(), plain).refresh().execute().body()!!)
            accessToken.orEmpty()
        }
        open.newWebSocket(Request.Builder().url(url).build(), listener).apply { send(token) }
    }

    private fun expiresAt(token: String?): Long = try {
        val payload = String(Base64.decode(token.orEmpty().split('.')[1], Base64.URL_SAFE))
        (fromJson<Fields>(payload)?.get("exp") as Double).toLong() * 1000
    } catch (_: RuntimeException) { // not a token that can be read, so get a new one
        0
    }

    private fun baseUrl() = runBlocking { settings.server.first() }

    private fun service(server: String, client: OkHttpClient): DoitService {
        val url = "$server/api/v1/".toHttpUrlOrNull() ?: throw ApiException("$server is not a valid server address.", 0)
        return Retrofit.Builder().baseUrl(url).client(client).addConverterFactory(Readable).build().create(DoitService::class.java)
    }

    suspend fun <T> call(request: suspend DoitService.() -> T): T {
        val server = settings.server.first()
        val service = built?.takeIf { it.first == server }?.second ?: service(server, http).also { built = server to it }
        return service.request()
    }

    suspend fun signIn(request: suspend DoitService.() -> Session): User = keep(call(request))

    /** Null means nobody is signed in. */
    suspend fun restore(): User? = try {
        keep(call { refresh().await() })
    } catch (e: ApiException) {
        if (e.status == 401) null else throw e
    }

    suspend fun signOut() {
        try {
            call { logout() }
        } catch (_: ApiException) {
            // Signing out must work offline too.
        }
        accessToken = null
        settings.setCookie(null)
    }

    suspend fun transcribe(audio: File): Transcript =
        call { transcribe(MultipartBody.Part.createFormData("audio", "speech.wav", audio.asRequestBody("audio/wav".toMediaType()))) }

    /** Its id lets the server recognise a recording that is sent twice. */
    suspend fun sendMeeting(meeting: MeetingFile, audio: File): Recording {
        val about = mapOf("client_id" to meeting.id, "title" to meeting.title, "started_at" to meeting.startedAt, "seconds" to meeting.seconds)
        return call { sendRecording(about.mapValues { it.value.toString().toRequestBody() }, MultipartBody.Part.createFormData("audio", "meeting", audio.asRequestBody(meeting.mime.toMediaTypeOrNull()))) }
    }

    /** The id lets the server recognise a photo that is sent twice. */
    suspend fun sendPhoto(photo: Photo, id: String): Message =
        call { sendPhoto(id.toRequestBody(), MultipartBody.Part.createFormData("photo", "photo.jpg", photo.jpeg.toRequestBody("image/jpeg".toMediaType()))) }

    suspend fun sendPaper(paper: Paper, id: String): Message =
        call { sendDocument(id.toRequestBody(), MultipartBody.Part.createFormData("document", paper.name, paper.content.toRequestBody())) }

    suspend fun speech(text: String, language: String): ByteArray =
        call { speak(body("text" to text, "language" to language.takeIf(LANGUAGES::containsKey).orEmpty().ifEmpty { "en-IN" })) }.bytes()

    private fun keep(session: Session): User {
        accessToken = session.accessToken
        return session.user
    }

    private fun errorIn(text: String): String =
        (fromJson<Fields>(text)?.get("error") as? Map<*, *>)?.get("message") as? String ?: "Something went wrong."
}

/** Moshi, except that an answer it cannot read becomes an [ApiException] too. Nulls are sent: they clear a field. */
private object Readable : Converter.Factory() {
    private val json = MoshiConverterFactory.create(moshi).withNullSerialization()

    override fun requestBodyConverter(type: Type, parameters: Array<out Annotation>, method: Array<out Annotation>, retrofit: Retrofit) =
        json.requestBodyConverter(type, parameters, method, retrofit)

    override fun responseBodyConverter(type: Type, annotations: Array<out Annotation>, retrofit: Retrofit): Converter<ResponseBody, *>? {
        val read = json.responseBodyConverter(type, annotations, retrofit) ?: return null
        return Converter<ResponseBody, Any?> {
            try {
                read.convert(it)
            } catch (e: Exception) {
                if (e !is JsonDataException && e !is JsonEncodingException && e !is java.time.DateTimeException) throw e
                Log.e("DOIT", "unreadable reply", e)
                throw ApiException("DOIT sent something this version can't read. Please update the app.", -1)
            }
        }
    }
}
