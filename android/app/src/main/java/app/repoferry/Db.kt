package app.repoferry

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONObject

data class Job(val id: Long, val source: String, val dest: String, val config: JSONObject, val status: String, val created: Long, val finished: Long)
data class Item(val repo: String, val stage: String, val status: String, val detail: String)
data class LogRow(val ts: Long, val level: String, val jobId: Long, val message: String)

class Db(private val ctx: Context) : SQLiteOpenHelper(ctx, NAME, null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, dest TEXT, config TEXT, status TEXT, created INTEGER, finished INTEGER DEFAULT 0)")
        db.execSQL("CREATE TABLE items(job_id INTEGER, repo TEXT, stage TEXT, status TEXT, detail TEXT, updated INTEGER, PRIMARY KEY(job_id, repo, stage))")
        db.execSQL("CREATE TABLE logs(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, ts INTEGER, level TEXT, message TEXT)")
        db.execSQL("CREATE TABLE mapping(job_id INTEGER, repo TEXT, kind TEXT, src_id TEXT, dst_id TEXT, PRIMARY KEY(job_id, repo, kind, src_id))")
    }

    override fun onUpgrade(db: SQLiteDatabase, o: Int, n: Int) {}

    @Synchronized fun createJob(source: String, dest: String, config: JSONObject): Long =
        writableDatabase.insert("jobs", null, ContentValues().apply {
            put("source", source); put("dest", dest); put("config", config.toString()); put("status", "pending"); put("created", now())
        })

    @Synchronized fun getJob(id: Long): Job? =
        readableDatabase.rawQuery("SELECT * FROM jobs WHERE id=?", arrayOf(id.toString())).use { if (it.moveToFirst()) job(it) else null }

    @Synchronized fun listJobs(limit: Int = 50): List<Job> =
        readableDatabase.rawQuery("SELECT * FROM jobs ORDER BY id DESC LIMIT $limit", null).use { c -> buildList { while (c.moveToNext()) add(job(c)) } }

    private fun job(c: android.database.Cursor) = Job(c.getLong(c.getColumnIndexOrThrow("id")), c.getString(c.getColumnIndexOrThrow("source")),
        c.getString(c.getColumnIndexOrThrow("dest")), JSONObject(c.getString(c.getColumnIndexOrThrow("config"))),
        c.getString(c.getColumnIndexOrThrow("status")), c.getLong(c.getColumnIndexOrThrow("created")), c.getLong(c.getColumnIndexOrThrow("finished")))

    @Synchronized fun setJobStatus(id: Long, status: String) {
        val done = status in setOf("completed", "failed", "cancelled")
        writableDatabase.update("jobs", ContentValues().apply { put("status", status); if (done) put("finished", now()) }, "id=?", arrayOf(id.toString()))
    }

    @Synchronized fun markInterrupted() {
        writableDatabase.execSQL("UPDATE jobs SET status='interrupted' WHERE status IN ('running','paused','pending')")
    }

    @Synchronized fun setItem(job: Long, repo: String, stage: String, status: String, detail: String) {
        writableDatabase.insertWithOnConflict("items", null, ContentValues().apply {
            put("job_id", job); put("repo", repo); put("stage", stage); put("status", status); put("detail", detail); put("updated", now())
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

    @Synchronized fun itemStatus(job: Long, repo: String, stage: String): String? =
        readableDatabase.rawQuery("SELECT status FROM items WHERE job_id=? AND repo=? AND stage=?", arrayOf(job.toString(), repo, stage))
            .use { if (it.moveToFirst()) it.getString(0) else null }

    @Synchronized fun items(job: Long): List<Item> =
        readableDatabase.rawQuery("SELECT repo,stage,status,detail FROM items WHERE job_id=? ORDER BY updated", arrayOf(job.toString()))
            .use { c -> buildList { while (c.moveToNext()) add(Item(c.getString(0), c.getString(1), c.getString(2), c.getString(3) ?: "")) } }

    @Synchronized fun mapGet(job: Long, repo: String, kind: String, src: Any): String? =
        readableDatabase.rawQuery("SELECT dst_id FROM mapping WHERE job_id=? AND repo=? AND kind=? AND src_id=?",
            arrayOf(job.toString(), repo, kind, src.toString())).use { if (it.moveToFirst()) it.getString(0) else null }

    @Synchronized fun mapSet(job: Long, repo: String, kind: String, src: Any, dst: Any) {
        writableDatabase.insertWithOnConflict("mapping", null, ContentValues().apply {
            put("job_id", job); put("repo", repo); put("kind", kind); put("src_id", src.toString()); put("dst_id", dst.toString())
        }, SQLiteDatabase.CONFLICT_REPLACE)
    }

    @Synchronized fun addLog(job: Long, level: String, message: String) {
        writableDatabase.insert("logs", null, ContentValues().apply { put("job_id", job); put("ts", now()); put("level", level); put("message", message) })
    }

    @Synchronized fun logs(level: String? = null, text: String? = null, limit: Int = 3000): List<LogRow> {
        val args = mutableListOf<String>(); var sql = "SELECT ts,level,job_id,message FROM logs WHERE 1=1"
        if (level != null) { sql += " AND level=?"; args += level }
        if (!text.isNullOrBlank()) { sql += " AND message LIKE ?"; args += "%$text%" }
        return readableDatabase.rawQuery("$sql ORDER BY id DESC LIMIT $limit", args.toTypedArray())
            .use { c -> buildList { while (c.moveToNext()) add(LogRow(c.getLong(0), c.getString(1), c.getLong(2), c.getString(3))) } }
    }

    @Synchronized fun stats(): Map<String, Int> =
        readableDatabase.rawQuery("SELECT status, COUNT(*) FROM items GROUP BY status", null)
            .use { c -> buildMap { while (c.moveToNext()) put(c.getString(0), c.getInt(1)) } }

    @Synchronized fun reposMigrated(): Int =
        readableDatabase.rawQuery("SELECT COUNT(*) FROM items WHERE stage='repo' AND status='done'", null).use { it.moveToFirst(); it.getInt(0) }

    fun databaseFile() = ctx.getDatabasePath(NAME)

    private fun now() = System.currentTimeMillis()

    companion object { const val NAME = "repoferry.db" }
}
