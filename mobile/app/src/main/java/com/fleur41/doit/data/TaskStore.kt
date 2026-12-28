package com.fleur41.doit.data

import androidx.paging.ExperimentalPagingApi
import androidx.paging.InvalidatingPagingSourceFactory
import androidx.paging.LoadType
import androidx.paging.Pager
import androidx.paging.PagingConfig
import androidx.paging.PagingData
import androidx.paging.PagingSource
import androidx.paging.PagingState
import androidx.paging.RemoteMediator
import androidx.paging.map
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

private const val PAGE = 50

private const val STARTED = "in_progress"

/** `started` keeps only the open tasks that were begun. */
data class TaskFilter(
    val finished: Boolean, val query: String = "", val priority: Priority? = null, val category: String? = null, val started: Boolean = false, val project: String? = null,
    val starred: Boolean = false,
) {
    val active get() = started || starred || query.isNotEmpty() || priority != null || category != null || project != null

    fun accepts(task: Task) = task.done == finished && (!started || task.status == STARTED) && (!starred || task.starred) && task.title.contains(query, ignoreCase = true) && (priority == null || task.priority == priority) &&
        (category == null || task.category.equals(category, ignoreCase = true)) && (project == null || task.projectId == project)
}

/** The user's tasks. Screens read them from the database, which is filled from the server, a page at a time while scrolling. */
class TaskStore(private val api: Api, private val dao: TaskDao) {
    /** How much of one list is on the phone. `complete` means that scrolling further finds nothing more. */
    private class Extent(val status: String) {
        var loaded = PAGE
        var complete = false
    }

    private val open = Extent("open")
    private val done = Extent("completed")
    private val lock = Mutex() // a page added during a refresh would land in the wrong place

    /** A search also finds tasks that this phone has not saved. */
    suspend fun find(id: String): Task? = dao.find(id)?.toTask() ?: try {
        api.call { task(id) }
    } catch (_: ApiException) {
        null
    }

    /** The categories in use, in lower case and most used first. Without a connection, those of the saved tasks. */
    suspend fun categories(finished: Boolean, started: Boolean = false): List<String> = try {
        api.call { categories(if (finished) done.status else if (started) STARTED else open.status) }
    } catch (_: ApiException) {
        dao.all(finished).filter { !started || it.task.status == STARTED }.groupingBy { it.task.category.lowercase() }.eachCount().entries.sortedByDescending { it.value }.map { it.key }
    }

    suspend fun savedOpen(): List<Task> = dao.all(done = false).map { it.toTask() }

    /** Loads again what the phone has, so that a list does not shrink while someone is reading it. Returns the open tasks. */
    suspend fun refresh(): List<Task> = lock.withLock {
        coroutineScope {
            val finished = async { reload(done) }
            val unfinished = reload(open)
            dao.replaceAll(unfinished, finished.await())
            results?.invalidate()
            unfinished
        }
    }

    private suspend fun reload(extent: Extent): List<Task> {
        val tasks = mutableListOf<Task>()
        do {
            val page = api.call { tasks(extent.status, PAGE, tasks.size) }
            tasks += page.items
            val all = page.items.isEmpty() || tasks.size >= page.total
        } while (!all && (extent.complete || tasks.size < extent.loaded))
        extent.complete = tasks.size < PAGE || extent.complete
        extent.loaded = maxOf(PAGE, tasks.size)
        return tasks.distinctBy { it.id }
    }

    /** Returns true when there is nothing left to load. */
    private suspend fun more(extent: Extent): Boolean = lock.withLock {
        val from = dao.count(done = extent === done)
        val page = api.call { tasks(extent.status, PAGE, from) }
        dao.add(page.items, from)
        extent.loaded = maxOf(PAGE, from + page.items.size)
        extent.complete = page.items.isEmpty() || from + page.items.size >= page.total
        extent.complete
    }

    fun forget() {
        for (extent in listOf(open, done)) {
            extent.loaded = PAGE
            extent.complete = false
        }
    }

    @OptIn(ExperimentalPagingApi::class)
    fun paged(finished: Boolean): Flow<PagingData<Task>> =
        Pager(PagingConfig(PAGE, enablePlaceholders = false), remoteMediator = Older(if (finished) done else open)) { dao.paged(finished) }
            .flow.map { page -> page.map { it.toTask() } }

    /** The search on screen. It is asked again when the tasks change. */
    private var results: InvalidatingPagingSourceFactory<Int, Task>? = null

    /** After a change that only this phone knows. */
    fun searchAgain() {
        results?.invalidate()
    }

    /** Searches all tasks on the server, not only those on the phone. */
    fun matching(filter: TaskFilter): Flow<PagingData<Task>> {
        val factory = InvalidatingPagingSourceFactory { Matching(filter) }
        results = factory
        return Pager(PagingConfig(PAGE, enablePlaceholders = false, initialLoadSize = PAGE), pagingSourceFactory = factory).flow
    }

    private inner class Matching(private val filter: TaskFilter) : PagingSource<Int, Task>() {
        private val seen = mutableSetOf<String>() // a task added meanwhile moves others to the next page

        override fun getRefreshKey(state: PagingState<Int, Task>): Int? =
            state.anchorPosition?.let(state::closestPageToPosition)?.let { it.prevKey?.plus(PAGE) ?: 0 }

        override suspend fun load(params: LoadParams<Int>): LoadResult<Int, Task> {
            val from = params.key ?: 0
            return try {
                val page = api.call {
                    tasks(
                        if (filter.finished) done.status else if (filter.started) STARTED else open.status, PAGE, from,
                        filter.query.ifEmpty { null }, filter.priority?.name?.lowercase(), filter.category, filter.project, filter.starred.takeIf { it },
                    )
                }
                val next = (from + PAGE).takeIf { page.items.isNotEmpty() && it < page.total }
                LoadResult.Page(page.items.filter { seen.add(it.id) }, if (from == 0) null else from - PAGE, next)
            } catch (e: ApiException) {
                // Without a connection, what is on the phone is better than nothing. Finding nothing there proves nothing, though.
                val saved = if (e.status == 0 && from == 0) dao.all(filter.finished).map { it.toTask() }.filter(filter::accepts) else emptyList()
                if (saved.isEmpty()) LoadResult.Error(e) else LoadResult.Page(saved, null, null)
            }
        }
    }

    /** Fetches the next page when the list reaches the end of what is saved. */
    @OptIn(ExperimentalPagingApi::class)
    private inner class Older(private val extent: Extent) : RemoteMediator<Int, TaskWithSteps>() {
        override suspend fun initialize() = InitializeAction.SKIP_INITIAL_REFRESH // the app refreshes by itself

        override suspend fun load(loadType: LoadType, state: PagingState<Int, TaskWithSteps>): MediatorResult = try {
            when (loadType) {
                LoadType.PREPEND -> MediatorResult.Success(endOfPaginationReached = true)
                LoadType.APPEND -> MediatorResult.Success(more(extent))
                LoadType.REFRESH -> {
                    this@TaskStore.refresh()
                    MediatorResult.Success(endOfPaginationReached = extent.complete)
                }
            }
        } catch (e: ApiException) {
            MediatorResult.Error(e)
        }
    }
}
