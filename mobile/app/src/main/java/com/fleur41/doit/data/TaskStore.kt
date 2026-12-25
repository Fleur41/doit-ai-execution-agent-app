package com.fleur41.doit.data

import androidx.paging.ExperimentalPagingApi
import androidx.paging.LoadType
import androidx.paging.Pager
import androidx.paging.PagingConfig
import androidx.paging.PagingData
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

    suspend fun find(id: String): Task? = dao.find(id)?.toTask()

    suspend fun savedOpen(): List<Task> = dao.all(done = false).map { it.toTask() }

    /** Loads again what the phone has, so that a list does not shrink while someone is reading it. Returns the open tasks. */
    suspend fun refresh(): List<Task> = lock.withLock {
        coroutineScope {
            val finished = async { reload(done) }
            val unfinished = reload(open)
            dao.replaceAll(unfinished, finished.await())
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
