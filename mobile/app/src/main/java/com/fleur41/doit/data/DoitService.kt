package com.fleur41.doit.data

import okhttp3.MultipartBody
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.Call
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.PartMap
import retrofit2.http.Path
import retrofit2.http.Query
import java.time.LocalDate

/** Every request the app can make. Failures arrive as an [ApiException] with a message for the user. */
@JvmSuppressWildcards // Retrofit does not accept `Map<String, ?>`, which is what Kotlin makes of [Fields]
interface DoitService {
    // Account
    @POST("auth/register") suspend fun register(@Body body: Fields): Session
    @POST("auth/login") suspend fun login(@Body body: Fields): Session
    @POST("auth/refresh") fun refresh(): Call<Session>
    @POST("auth/logout") suspend fun logout()
    @PATCH("users/me") suspend fun saveProfile(@Body body: Fields): User
    @PATCH("users/me/preferences") suspend fun savePreferences(@Body body: Fields): User
    @POST("users/me/password") suspend fun changePassword(@Body body: Fields)
    @POST("users/me/delete") suspend fun deleteAccount(@Body body: Fields)
    @GET("system/status") suspend fun status(): SystemStatus

    // Tasks
    @GET("tasks") suspend fun tasks(
        @Query("status") status: String, @Query("limit") limit: Int, @Query("offset") offset: Int,
        @Query("q") q: String? = null, @Query("priority") priority: String? = null, @Query("category") category: String? = null,
        @Query("project_id") project: String? = null, @Query("starred") starred: Boolean? = null,
    ): Page<Task>
    @GET("tasks/counts") suspend fun counts(@Query("project_id") project: String? = null): TaskCounts
    @GET("tasks/prioritized") suspend fun prioritized(): List<Task>
    @GET("tasks/categories") suspend fun categories(@Query("status") status: String): List<String>
    @GET("tasks/{id}") suspend fun task(@Path("id") id: String): Task
    @POST("tasks") suspend fun addTask(@Body body: Fields)
    @PATCH("tasks/{id}") suspend fun changeTask(@Path("id") id: String, @Body body: Fields)
    @PATCH("tasks/{id}/steps/{step}") suspend fun changeStep(@Path("id") id: String, @Path("step") step: String, @Body body: Fields)
    @POST("tasks/{id}/skip") suspend fun skipTask(@Path("id") id: String)
    @POST("tasks/{id}/do") suspend fun doTask(@Path("id") id: String, @Body body: Fields): Task
    @DELETE("tasks/{id}") suspend fun deleteTask(@Path("id") id: String)

    @GET("search") suspend fun search(@Query("q") q: String): Found

    // Projects
    @GET("projects") suspend fun projects(): List<Project>
    @POST("projects") suspend fun addProject(@Body body: Fields): Project
    @PATCH("projects/{id}") suspend fun changeProject(@Path("id") id: String, @Body body: Fields): Project
    @DELETE("projects/{id}") suspend fun deleteProject(@Path("id") id: String)

    // Plans. Without a day, the server answers for today in the user's time zone.
    @GET("planner/day") suspend fun planDay(@Query("day") day: LocalDate? = null): PlanDay
    @GET("planner/days") suspend fun planDays(@Query("start") start: LocalDate, @Query("end") end: LocalDate): List<DayMark>
    @GET("planner/week") suspend fun plannerWeek(@Query("start") start: LocalDate): List<WeekDay>
    @POST("planner/proposals") suspend fun propose(@Body body: Fields)
    @POST("planner/plans/{id}/{action}") suspend fun decidePlan(@Path("id") id: String, @Path("action") action: String)
    @POST("planner/blocks/{id}/missed") suspend fun skipBlock(@Path("id") id: String)
    @POST("planner/recover") suspend fun recover(@Body body: Fields): Plan
    @POST("planner/review") suspend fun review(@Body body: Fields): Review
    @POST("planner/week") suspend fun planWeek(@Body body: Fields): List<Plan>

    // Focus. The body of `focus/active` is `null` when no session runs, which only a Response can carry.
    @GET("focus/active") suspend fun activeFocus(): Response<FocusSession?>
    @GET("focus/sessions") suspend fun focusSessions(@Query("limit") limit: Int): Page<FocusSession>
    @POST("focus/sessions") suspend fun startFocus(@Body body: Fields): FocusSession
    @POST("focus/sessions/{id}/{action}") suspend fun changeFocus(@Path("id") id: String, @Path("action") action: String, @Body body: Fields = emptyMap()): FocusSession

    // Progress and reminders
    @GET("analytics/summary") suspend fun summary(@Query("days") days: Int): Summary
    @GET("reminders") suspend fun reminders(): Reminders
    @POST("reminders/read") suspend fun readReminders()
    @POST("reminders/{id}/snooze") suspend fun snooze(@Path("id") id: String, @Body body: Fields)
    @DELETE("reminders/{id}") suspend fun removeReminder(@Path("id") id: String)
    @GET("commitments") suspend fun commitments(): List<Commitment>
    @PATCH("commitments/{id}") suspend fun changeCommitment(@Path("id") id: String, @Body body: Fields)
    @POST("commitments/{id}/nudge") suspend fun nudge(@Path("id") id: String): Message

    // The agent
    @GET("agent/conversations") suspend fun conversations(): Page<Conversation>
    @GET("agent/conversations/{id}/messages") suspend fun messages(@Path("id") id: String, @Query("before") before: String? = null): List<Message>
    @POST("agent/messages") suspend fun sendMessage(@Body body: Fields): Message
    @PATCH("agent/executions/{id}") suspend fun editExecution(@Path("id") id: String, @Body body: Fields): Execution
    @PATCH("agent/executions/{id}/message") suspend fun editMessage(@Path("id") id: String, @Body body: Fields): Execution
    @POST("agent/executions/{id}/approve") suspend fun approve(@Path("id") id: String, @Body body: Fields = emptyMap()): Execution
    @POST("agent/executions/{id}/reject") suspend fun reject(@Path("id") id: String): Execution

    @POST("agent/executions/decide") suspend fun decide(@Body body: Fields): List<Execution>
    @Multipart @POST("agent/document") suspend fun sendDocument(@Part("client_id") id: RequestBody, @Part document: MultipartBody.Part): Message

    // Voice and meetings
    @GET("voice/briefing") suspend fun briefing(): Briefing
    @Multipart @POST("voice/transcribe") suspend fun transcribe(@Part audio: MultipartBody.Part): Transcript
    @POST("voice/speak") suspend fun speak(@Body body: Fields): ResponseBody
    @POST("agent/link") suspend fun sendLink(@Body body: Fields): Message
    @Multipart @POST("agent/photo") suspend fun sendPhoto(@Part("client_id") id: RequestBody, @Part photo: MultipartBody.Part): Message
    @GET("recordings") suspend fun recordings(): List<Recording>
    @GET("recordings/{id}") suspend fun recording(@Path("id") id: String): Recording
    @Multipart @POST("recordings") suspend fun sendRecording(@PartMap about: Map<String, RequestBody>, @Part audio: MultipartBody.Part): Recording
    @PATCH("recordings/{id}") suspend fun editRecording(@Path("id") id: String, @Body body: Fields): Recording
    @POST("recordings/{id}/speakers") suspend fun nameSpeaker(@Path("id") id: String, @Body body: Fields): Recording
    @POST("recordings/{id}/follow-up") suspend fun followUp(@Path("id") id: String): Message
    @DELETE("recordings/{id}") suspend fun deleteRecording(@Path("id") id: String)

    @POST("backup") suspend fun backup(): ResponseBody
    @Multipart @POST("backup/{how}") suspend fun restore(@Path("how") how: String, @Part backup: MultipartBody.Part): Restored

    // Google
    @GET("google") suspend fun google(): GoogleStatus
    @GET("google/events") suspend fun googleEvents(): List<CalendarEvent>
    @POST("google/connect?app=true") suspend fun connectGoogle(): GoogleStart
    @POST("google/finish") suspend fun finishGoogle(@Body body: Fields): GoogleResult
    @DELETE("google") suspend fun disconnectGoogle()
}
