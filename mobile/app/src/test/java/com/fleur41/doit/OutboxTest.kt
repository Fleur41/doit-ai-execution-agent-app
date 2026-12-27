package com.fleur41.doit

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.Block
import com.fleur41.doit.data.BlockStatus
import com.fleur41.doit.data.Change
import com.fleur41.doit.data.DoitDatabase
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.Outbox
import com.fleur41.doit.data.Plan
import com.fleur41.doit.data.PlanDay
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.Step
import com.fleur41.doit.data.Task
import com.fleur41.doit.data.User
import com.fleur41.doit.data.after
import com.fleur41.doit.data.apply
import com.fleur41.doit.data.body
import com.fleur41.doit.data.fromJson
import com.fleur41.doit.data.isNew
import com.fleur41.doit.data.load
import com.fleur41.doit.data.save
import com.fleur41.doit.work.SAVED_NEXT
import com.fleur41.doit.work.SAVED_TODAY
import com.fleur41.doit.work.SAVED_USER
import kotlinx.coroutines.runBlocking
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.time.Instant
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
class OutboxTest {
    @get:Rule val folder = TemporaryFolder()
    private val server = MockWebServer()
    private lateinit var database: DoitDatabase
    private lateinit var settings: LocalSettings
    private lateinit var outbox: Outbox
    private val refused = mutableListOf<String>()
    private val asked = mutableListOf<String>()
    private var answers: (String) -> Int = { 200 }
    private val noon = Instant.parse("2030-01-01T12:00:00Z")

    private fun task(id: String, deadline: Instant?, steps: List<Step> = emptyList()) = Task(id, "Task $id", "pending", Priority.Medium, 30, deadline, steps)

    @Before
    fun start() = runBlocking {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val what = "${request.method} ${request.url.encodedPath.removePrefix("/api/v1/")} ${request.body?.utf8()}"
                asked += what
                val code = answers(what)
                return answer(if (code < 300) "{}" else """{"error":{"message":"No."}}""", code)
            }
        }
        server.start()
        settings = LocalSettings(PreferenceDataStoreFactory.create { folder.root.resolve("test.preferences_pb") })
        settings.setServer(server.url("/").toString())
        database = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext<Context>(), DoitDatabase::class.java).build()
        database.snapshots().save(SAVED_USER, fromJson<User>(USER)!!)
        database.tasks().replaceAll(listOf(task("a", noon), task("b", null)), emptyList())
        outbox = Outbox(Api(settings), settings, database.tasks(), database.snapshots(), refused::add)
    }

    @After
    fun stop() {
        database.close()
        server.close()
    }

    @Test
    fun whatWasFoundShowsChangesThatStillWait() {
        val found = task("a", noon, listOf(Step("s", "Pack", false)))
        val changes = listOf(Change.add(body("title" to "Other")), Change.tick("a", "s", true), Change.finish("b"), Change.finish("a"))
        assertTrue(found.after(changes)!!.done)
        assertTrue(found.after(changes)!!.steps.single().isDone)
        assertFalse(found.after(changes + Change.finish("a", false))!!.done)
        assertEquals(task("c", null), task("c", null).after(changes))
        assertEquals("New", found.after(listOf(Change.edit("a", body("title" to "New"))))!!.title)
        assertNull(found.after(changes + Change.delete("a") + Change.finish("a")))
    }

    @Test
    fun changesWaitAndThenGoInOrder() = runBlocking {
        answers = { 503 }
        val add = Change.add(body("title" to "Buy stamps", "estimated_minutes" to 10, "priority" to "high", "deadline" to noon.minusSeconds(60), "category" to "Home", "steps" to listOf("Shop")))
        assertFalse(outbox.send(add))
        assertFalse(outbox.send(Change.finish("a")))
        assertEquals(listOf("Buy stamps", "Task b"), database.tasks().all(done = false).map { it.task.title })
        assertEquals(listOf("a"), database.tasks().all(done = true).map { it.task.id })
        assertEquals("Buy stamps", database.snapshots().load<Task>(SAVED_NEXT)!!.title)

        outbox = Outbox(Api(settings), settings, database.tasks(), database.snapshots(), refused::add) // DOIT was closed meanwhile
        asked.clear()
        answers = { 200 }
        assertTrue(outbox.flush())
        assertEquals(listOf("POST tasks", "PATCH tasks/a"), asked.map { it.substringBefore(" {") })
        assertTrue(asked[0], "\"estimated_minutes\":10," in asked[0] && add.task in asked[0] && "\"steps\":[\"Shop\"]" in asked[0])
        assertFalse(outbox.flush())
    }

    @Test
    fun aRefusedChangeDoesNotHoldUpTheOthers() = runBlocking {
        answers = { 503 }
        outbox.send(Change.finish("a"))
        answers = { if ("tasks/a" in it) 404 else 200 }
        assertTrue(outbox.send(Change.finish("b")))
        assertEquals(listOf("“Task a” could not be saved: No."), refused)
        try {
            outbox.send(Change.finish("a"))
            fail()
        } catch (e: ApiException) {
            assertEquals("No.", e.message)
        }
        answers = { 422 }
        try {
            outbox.send(Change.add(body("title" to "x", "estimated_minutes" to 5, "deadline" to noon)))
            fail()
        } catch (_: ApiException) {
        }
        assertEquals(1, refused.size) // the screen already said so
        assertTrue(settings.unsentNow().isEmpty())
    }

    @Test
    fun anotherPersonsChangesAreNotSent() = runBlocking {
        answers = { 503 }
        outbox.send(Change.finish("a"))
        outbox.keepOnly("u")
        assertEquals(1, settings.unsentNow().size)
        outbox.keepOnly("someone else")
        answers = { 200 }
        assertFalse(outbox.flush())
    }

    @Test
    fun todaysPlanFollowsWithoutAConnection() = runBlocking {
        val day = LocalDate.parse("2030-01-01")
        val block = Block("x", "a", "task", BlockStatus.Scheduled, "Task a", noon, noon.plusSeconds(1800))
        database.snapshots().save(SAVED_TODAY, PlanDay(day, Plan("p", day, 60, "", emptyList(), listOf(block, block.copy(taskId = "b"))), null, listOf(block)))
        server.close()
        outbox.send(Change.finish("a"))
        val saved = database.snapshots().load<PlanDay>(SAVED_TODAY)!!
        assertEquals(listOf(BlockStatus.Completed, BlockStatus.Scheduled), saved.active!!.blocks.map { it.status })
        assertTrue(saved.missed.isEmpty())
        outbox.send(Change.finish("a", done = false))
        assertEquals(BlockStatus.Scheduled, database.snapshots().load<PlanDay>(SAVED_TODAY)!!.active!!.blocks[0].status)
        assertEquals(listOf("a", "b"), database.tasks().all(done = false).map { it.task.id })
    }

    @Test
    fun aStepIsTickedInItsTask() {
        val open = listOf(task("a", null, listOf(Step("1", "One", false), Step("2", "Two", false))))
        val (after, done) = apply(Change.tick("a", "2", true), open, emptyList())
        assertEquals(listOf(false, true), after.single().steps.map { it.isDone })
        assertTrue(done.isEmpty())
        assertNull(apply(Change.finish("gone"), open, emptyList()).second.firstOrNull())
    }

    @Test
    fun anEditShowsAtOnceAndSendsOnlyWhatChanged() = runBlocking {
        answers = { 503 }
        database.tasks().replaceAll(listOf(task("a", noon, listOf(Step("1", "One", true), Step("2", "Two", false))), task("b", null)), emptyList())
        assertFalse(outbox.send(Change.edit("a", body("title" to "Better", "estimated_minutes" to 45, "deadline" to null, "steps" to listOf("Zero", "Two", "One")))))
        val open = database.tasks().all(done = false).map { it.toTask() }
        assertEquals(listOf("Task b", "Better"), open.map { it.title })
        val edited = open.last()
        assertEquals(45, edited.estimatedMinutes)
        assertNull(edited.deadline)
        assertEquals(listOf("Zero" to false, "Two" to false, "One" to true), edited.steps.map { it.title to it.isDone })
        assertEquals(listOf(true, false, false), edited.steps.map { it.isNew })
        assertEquals("2", edited.steps[1].id)
        asked.clear()
        answers = { 200 }
        assertTrue(outbox.flush())
        assertEquals("""PATCH tasks/a {"title":"Better","estimated_minutes":45,"deadline":null,"steps":["Zero","Two","One"]}""", asked.single())
    }

    @Test
    fun aTaskAddedOfflineCanBeEditedAndDeletedThere() = runBlocking {
        answers = { 503 }
        val add = Change.add(body("title" to "Buy stamps", "estimated_minutes" to 10, "priority" to "high", "deadline" to noon, "steps" to listOf("Shop")))
        outbox.send(add)
        assertEquals(listOf("Shop"), database.tasks().find(add.task)!!.toTask().steps.map { it.title })
        outbox.send(Change.edit(add.task, body("title" to "Buy ten stamps")))
        assertEquals("Buy ten stamps" to 1, database.tasks().find(add.task)!!.toTask().let { it.title to it.steps.size })
        outbox.send(Change.delete(add.task))
        assertNull(database.tasks().find(add.task))
        asked.clear()
        answers = { 200 }
        outbox.flush()
        assertEquals(listOf("POST tasks", "PATCH tasks/${add.task}", "DELETE tasks/${add.task}"), asked.map { it.split(" ").take(2).joinToString(" ") })
    }

    @Test
    fun deletingWhatIsAlreadyGoneIsFine() = runBlocking {
        answers = { 503 }
        outbox.send(Change.delete("a"))
        assertEquals(listOf("b"), database.tasks().all(done = false).map { it.task.id })
        answers = { 404 }
        assertTrue(outbox.flush())
        assertTrue(outbox.send(Change.delete("b")))
        assertTrue(refused.isEmpty() && settings.unsentNow().isEmpty())
    }

    @Test
    fun todaysPlanFollowsEditsAndDeletions() = runBlocking {
        val day = LocalDate.parse("2030-01-01")
        val block = Block("x", "a", "task", BlockStatus.Scheduled, "Task a", noon, noon.plusSeconds(1800))
        val plan = Plan("p", day, 60, "", emptyList(), listOf(block, block.copy(id = "y", taskId = "b", title = "Task b")))
        database.snapshots().save(SAVED_TODAY, PlanDay(day, plan, plan, listOf(block)))
        answers = { 503 }
        outbox.send(Change.edit("b", body("title" to "Better")))
        outbox.send(Change.delete("a"))
        val saved = database.snapshots().load<PlanDay>(SAVED_TODAY)!!
        assertEquals(listOf("Better"), saved.active!!.blocks.map { it.title })
        assertEquals(listOf("Better"), saved.proposal!!.blocks.map { it.title })
        assertTrue(saved.missed.isEmpty())
        assertEquals("Better", database.snapshots().load<Task>(SAVED_NEXT)!!.title)
    }
}
