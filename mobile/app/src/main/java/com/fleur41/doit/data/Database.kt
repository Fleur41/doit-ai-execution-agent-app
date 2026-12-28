package com.fleur41.doit.data

import androidx.paging.PagingSource
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Embedded
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Relation
import androidx.room.RoomDatabase
import androidx.room.Transaction
import androidx.room.TypeConverter
import androidx.room.TypeConverters
import androidx.room.Upsert
import java.time.Instant
import java.time.LocalDate

/** A task as this phone last saw it. `position` is its place in the server's order. */
@Entity(tableName = "tasks", indices = [Index("done", "position")])
data class TaskRow(
    @PrimaryKey val id: String,
    val title: String,
    val status: String,
    val done: Boolean,
    val priority: Priority,
    val estimatedMinutes: Int,
    val deadline: Instant?,
    val output: String,
    val category: String,
    val position: Int,
    val projectId: String?,
    val description: String,
    val link: String?,
    val repeat: String?,
    val remindAt: Instant?,
    val starred: Boolean,
    val doneDays: String, // dates with commas between them
)

@Entity(
    tableName = "steps", indices = [Index("taskId")],
    foreignKeys = [ForeignKey(TaskRow::class, parentColumns = ["id"], childColumns = ["taskId"], onDelete = ForeignKey.CASCADE)],
)
data class StepRow(@PrimaryKey val id: String, val taskId: String, val title: String, val isDone: Boolean, val position: Int)

data class TaskWithSteps(@Embedded val task: TaskRow, @Relation(parentColumn = "id", entityColumn = "taskId") val steps: List<StepRow>) {
    fun toTask() = Task(
        task.id, task.title, task.status, task.priority, task.estimatedMinutes, task.deadline,
        steps.sortedBy { it.position }.map { Step(it.id, it.title, it.isDone) }, task.output, task.category, projectId = task.projectId,
        description = task.description, link = task.link, repeat = task.repeat,
        remindAt = task.remindAt, starred = task.starred, doneDays = task.doneDays.split(',').filter { it.isNotEmpty() }.map(LocalDate::parse),
    )
}

/** One answer of the server, such as today's plan, for when it cannot be reached. */
@Entity(tableName = "snapshots")
data class Snapshot(@PrimaryKey val name: String, val json: String, val savedAt: Instant)

@Dao
interface TaskDao {
    @Transaction
    @Query("SELECT * FROM tasks WHERE done = :done ORDER BY position")
    fun paged(done: Boolean): PagingSource<Int, TaskWithSteps>

    @Transaction
    @Query("SELECT * FROM tasks WHERE done = :done ORDER BY position")
    suspend fun all(done: Boolean): List<TaskWithSteps>

    @Transaction
    @Query("SELECT * FROM tasks WHERE id = :id")
    suspend fun find(id: String): TaskWithSteps?

    @Query("SELECT COUNT(*) FROM tasks WHERE done = :done")
    suspend fun count(done: Boolean): Int

    /** Replacing a task also removes its old steps. */
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertTasks(tasks: List<TaskRow>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertSteps(steps: List<StepRow>)

    @Query("DELETE FROM tasks")
    suspend fun clear()

    @Transaction
    suspend fun add(tasks: List<Task>, from: Int) {
        insertTasks(tasks.mapIndexed { i, t -> TaskRow(t.id, t.title, t.status, t.done, t.priority, t.estimatedMinutes, t.deadline, t.output, t.category, from + i, t.projectId, t.description, t.link, t.repeat, t.remindAt, t.starred, t.doneDays.joinToString(",")) })
        insertSteps(tasks.flatMap { t -> t.steps.mapIndexed { i, s -> StepRow(s.id, t.id, s.title, s.isDone, i) } })
    }

    /** Both lists change together, so a task that was just finished is never in both or in neither. */
    @Transaction
    suspend fun replaceAll(open: List<Task>, done: List<Task>) {
        clear()
        add(open, 0)
        add(done, 0)
    }
}

@Dao
interface SnapshotDao {
    @Upsert
    suspend fun save(snapshot: Snapshot)

    @Query("SELECT * FROM snapshots WHERE name = :name")
    suspend fun find(name: String): Snapshot?
}

suspend inline fun <reified T> SnapshotDao.save(name: String, value: T) = save(Snapshot(name, value.toJson(), Instant.now()))

suspend inline fun <reified T> SnapshotDao.load(name: String): T? = find(name)?.let { fromJson<T>(it.json) }

class Converters {
    @TypeConverter fun toInstant(at: Long?): Instant? = at?.let(Instant::ofEpochMilli)
    @TypeConverter fun fromInstant(at: Instant?): Long? = at?.toEpochMilli()
}

/** What the phone can show without a connection. The server has the original of everything in it. */
@Database(entities = [TaskRow::class, StepRow::class, Snapshot::class], version = 6, exportSchema = false)
@TypeConverters(Converters::class)
abstract class DoitDatabase : RoomDatabase() {
    abstract fun tasks(): TaskDao
    abstract fun snapshots(): SnapshotDao
}
