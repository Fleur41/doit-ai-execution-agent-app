package com.fleur41.doit

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.paging.testing.asSnapshot
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.fleur41.doit.data.Api
import com.fleur41.doit.data.ApiException
import com.fleur41.doit.data.DoitDatabase
import com.fleur41.doit.data.LocalSettings
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.TaskFilter
import com.fleur41.doit.data.TaskStore
import com.fleur41.doit.data.load
import com.fleur41.doit.data.save
import kotlinx.coroutines.runBlocking
import mockwebserver3.Dispatcher
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class StoreTest {
    @get:Rule val folder = TemporaryFolder()
    private val server = MockWebServer()
    private lateinit var database: DoitDatabase
    private lateinit var tasks: TaskStore

    /** What the server has, by status. */
    private val lists = mutableMapOf("open" to (1..3).map { "o$it" }, "in_progress" to listOf("o2"), "completed" to (1..120).map { "d$it" })

    @Before
    fun start() = runBlocking {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest) = run {
                val status = request.url.queryParameter("status") ?: return@run answer("""{"id":"far","title":"Far","status":"pending","priority":"low","estimated_minutes":5,"deadline":null,"steps":[],"output":""}""", if (request.url.encodedPath.endsWith("/far")) 200 else 404)
                if (request.url.encodedPath.endsWith("/categories")) return@run answer("""["work","home"]""")
                val from = request.url.queryParameter("offset")!!.toInt()
                val all = lists.getValue(status).filter { "Task $it".contains(request.url.queryParameter("q").orEmpty(), true) && request.url.queryParameter("priority") in listOf(null, "high") && request.url.queryParameter("category") in listOf(null, if (it.endsWith("2")) "home" else "work") && request.url.queryParameter("project_id") in listOf(null, if (it == "o3") "p1" else "") }
                val page = all.drop(from).take(request.url.queryParameter("limit")!!.toInt())
                val items = page.joinToString { """{"id":"$it","title":"Task $it","status":"${if (status == "completed") status else if (it == "o2") "in_progress" else "pending"}","priority":"high","estimated_minutes":30,"deadline":"2026-12-24T17:00:00+03:00","steps":[{"id":"$it-b","title":"first","is_done":true},{"id":"$it-a","title":"second","is_done":false}],"output":"","category":"${if (it.endsWith("2")) "Home" else "Work"}","project_id":${if (it == "o3") "\"p1\"" else "null"}}""" }
                answer("""{"items":[$items],"total":${all.size},"limit":50,"offset":$from}""")
            }
        }
        server.start()
        val settings = LocalSettings(PreferenceDataStoreFactory.create { folder.root.resolve("test.preferences_pb") })
        settings.setServer(server.url("/").toString())
        database = Room.inMemoryDatabaseBuilder(ApplicationProvider.getApplicationContext<Context>(), DoitDatabase::class.java).build()
        tasks = TaskStore(Api(settings), database.tasks())
    }

    @After
    fun stop() {
        database.close()
        server.close()
    }

    @Test
    fun tasksStayReadableWithoutAConnection() = runBlocking {
        assertEquals(3, tasks.refresh().size)
        server.close()
        try {
            tasks.refresh()
            fail()
        } catch (_: ApiException) {
        }
        assertEquals(listOf("o1", "o2", "o3"), tasks.savedOpen().map { it.id })
        assertEquals(listOf("first", "second"), tasks.find("o2")!!.steps.map { it.title }) // in the server's order
    }

    @Test
    fun aFinishedTaskMovesToTheOtherList() = runBlocking {
        tasks.refresh()
        lists["open"] = listOf("o1", "o3")
        lists["completed"] = listOf("o2") + lists.getValue("completed")
        tasks.refresh()
        assertEquals(listOf("o1", "o3"), tasks.savedOpen().map { it.id })
        assertTrue(tasks.find("o2")!!.done)
        assertNull(tasks.find("gone"))
    }

    @Test
    fun olderTasksLoadWhileScrolling() = runBlocking {
        tasks.refresh()
        assertEquals(50, database.tasks().count(done = true))
        val all = tasks.paged(finished = true).asSnapshot { appendScrollWhile { it.id != "d120" } }
        assertEquals((1..120).map { "d$it" }, all.map { it.id })
        tasks.refresh() // keeps what was scrolled to
        assertEquals(120, database.tasks().count(done = true))
    }

    @Test
    fun answersAreSavedByName() = runBlocking {
        val saved = database.snapshots()
        saved.save("numbers", listOf("a", "b"))
        assertEquals(listOf("a", "b"), saved.load<List<String>>("numbers"))
        assertNull(saved.load<List<String>>("nothing"))
    }

    @Test
    fun searchingReachesTasksThatAreNotOnThePhone() = runBlocking {
        tasks.refresh()
        val found = tasks.matching(TaskFilter(finished = true, query = "D1")).asSnapshot()
        assertEquals(32, found.size) // d1, d10 to d19 and d100 to d120
        assertTrue(found.any { it.id == "d120" } && tasks.savedOpen().none { it.id == "d120" })
        val all = tasks.matching(TaskFilter(finished = true, priority = Priority.High)).asSnapshot { appendScrollWhile { it.id != "d120" } }
        assertEquals((1..120).map { "d$it" }, all.map { it.id })
        assertTrue(tasks.matching(TaskFilter(finished = false, priority = Priority.Low)).asSnapshot().isEmpty())
        assertEquals("Far", tasks.find("far")!!.title) // found by a search, and now being edited
    }

    @Test
    fun searchingWithoutAConnectionUsesWhatIsSaved() = runBlocking {
        tasks.refresh()
        server.close()
        assertEquals(listOf("o2"), tasks.matching(TaskFilter(finished = false, query = "o2", priority = Priority.High)).asSnapshot().map { it.id })
    }

    @Test
    fun startedTasksAreFoundWithAndWithoutAConnection() = runBlocking {
        val started = TaskFilter(finished = false, started = true)
        tasks.refresh()
        assertEquals(listOf("o2"), tasks.matching(started).asSnapshot().map { it.id })
        server.close()
        assertEquals(listOf("o2"), tasks.matching(started).asSnapshot().map { it.id })
        assertEquals(listOf("home"), tasks.categories(finished = false, started = true))
    }

    @Test
    fun aProjectShowsItsTasksWithAndWithoutAConnection() = runBlocking {
        val project = TaskFilter(finished = false, project = "p1")
        tasks.refresh()
        assertEquals(listOf("o3"), tasks.matching(project).asSnapshot().map { it.id })
        server.close()
        assertEquals(listOf("o3" to "p1"), tasks.matching(project).asSnapshot().map { it.id to it.projectId })
    }

    @Test
    fun categoriesWorkWithAndWithoutAConnection() = runBlocking {
        val home = TaskFilter(finished = false, category = "home")
        tasks.refresh()
        assertEquals(listOf("work", "home"), tasks.categories(finished = false))
        assertEquals(listOf("o2"), tasks.matching(home).asSnapshot().map { it.id })
        server.close()
        assertEquals(listOf("work", "home"), tasks.categories(finished = false)) // two tasks, then one
        assertEquals(listOf("o2"), tasks.matching(home).asSnapshot().map { it.id })
    }
}
