package app.repoferry

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.withContext
import org.eclipse.jgit.api.Git
import org.eclipse.jgit.lib.ProgressMonitor
import org.eclipse.jgit.transport.RefSpec
import org.eclipse.jgit.transport.RemoteRefUpdate
import org.eclipse.jgit.transport.UsernamePasswordCredentialsProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ItemEvent(val repo: String, val stage: String, val status: String, val detail: String)

data class Progress(
    val status: String = "idle", val done: Int = 0, val total: Int = 0, val repo: String = "", val stage: String = "",
    val completed: Int = 0, val failed: Int = 0, val skipped: Int = 0, val items: List<ItemEvent> = emptyList(),
    val startedAt: Long = 0L, val jobId: Long = 0L,
)

private val STAGES = listOf("repo", "git", "labels", "milestones", "issues", "pulls", "releases", "wiki")

/** Same stage model as the desktop engine: resumable, pausable, cancellable, never duplicates issues. */
class MigrationEngine(private val src: GitHubApi, private val dst: GitHubApi, private val db: Db, private val cacheDir: File) {
    private val _progress = MutableStateFlow(Progress())
    val progress: StateFlow<Progress> = _progress
    private val paused = MutableStateFlow(false)
    private var jobId = 0L
    private val web = "https://github.com"

    fun pause() { paused.value = true; _progress.update { it.copy(status = "paused") } }
    fun resume() { paused.value = false; _progress.update { it.copy(status = "running") } }

    private suspend fun checkpoint() {
        currentCoroutineContext().ensureActive()
        if (paused.value) paused.first { !it }
        currentCoroutineContext().ensureActive()
    }

    private fun enabled(o: Set<String>) = STAGES.filter {
        it == "repo" || (it == "git" && "git_history" in o) || (it != "git" && it in o)
    }

    suspend fun run(job: Long, repos: List<RepoRef>, destOwner: String, destIsOrg: Boolean, options: Set<String>) = withContext(Dispatchers.IO) {
        jobId = job; paused.value = false
        val stages = enabled(options)
        _progress.value = Progress(status = "running", total = repos.size * stages.size, startedAt = System.currentTimeMillis(), jobId = job)
        db.setJobStatus(job, "running")
        var status = "completed"
        try {
            var failed = false
            for (r in repos) {
                _progress.update { it.copy(repo = r.fullName) }
                var repoOk = true
                for (st in stages) {
                    checkpoint()
                    if (!repoOk) { record(r.fullName, st, "skipped", "repository creation failed"); advance(); continue }
                    val ok = runStage(r.fullName, st) { stage(st, r, destOwner, destIsOrg, options) }
                    if (!ok) { failed = true; if (st == "repo") repoOk = false }
                    advance()
                }
                for (k in options.sorted()) RESOURCE_BY_KEY[k]?.takeIf { it.support == Support.UNSUPPORTED }
                    ?.let { db.setItem(job, r.fullName, k, "unsupported", it.note) }
            }
            if (failed) status = "failed"
        } catch (e: CancellationException) {
            log("WARNING", "Migration cancelled by user.")
            db.setJobStatus(job, "cancelled"); _progress.update { it.copy(status = "cancelled") }
            throw e
        } catch (e: Exception) {
            status = "failed"; log("ERROR", "Unexpected error: ${e.message}")
        }
        db.setJobStatus(job, status); _progress.update { it.copy(status = status) }
    }

    private fun advance() = _progress.update { it.copy(done = it.done + 1) }

    private fun log(level: String, msg: String) {
        db.addLog(jobId, level, msg.replace(src.token, "***").replace(dst.token, "***"))
    }

    private fun record(repo: String, stage: String, status: String, detail: String) {
        db.setItem(jobId, repo, stage, status, detail)
        _progress.update {
            it.copy(completed = it.completed + if (status == "done") 1 else 0, failed = it.failed + if (status == "failed") 1 else 0,
                skipped = it.skipped + if (status == "skipped") 1 else 0, items = (it.items + ItemEvent(repo, stage, status, detail)).takeLast(300))
        }
    }

    private suspend fun runStage(repo: String, stage: String, fn: suspend () -> String): Boolean {
        if (db.itemStatus(jobId, repo, stage) == "done") { log("INFO", "$repo: $stage already done, skipping (resume)."); return true }
        db.setItem(jobId, repo, stage, "running", "")
        _progress.update { it.copy(stage = stage) }
        return try {
            val detail = fn()
            val status = if (detail.startsWith("skipped")) "skipped" else "done"
            record(repo, stage, status, detail); log("INFO", "$repo: $stage $status. $detail"); true
        } catch (e: CancellationException) {
            db.setItem(jobId, repo, stage, "pending", "cancelled"); throw e
        } catch (e: Exception) {
            currentCoroutineContext().ensureActive()   // a cancelled git operation surfaces as cancellation, not failure
            record(repo, stage, "failed", e.message ?: e.toString()); log("ERROR", "$repo: $stage failed: ${e.message}"); false
        }
    }

    private suspend fun stage(st: String, r: RepoRef, dOwner: String, dOrg: Boolean, o: Set<String>): String = when (st) {
        "repo" -> {
            if (dst.repoExists(dOwner, r.name)) {
                if ("allow_existing" !in o) throw GitHubException("Destination $dOwner/${r.name} already exists")
                "reused existing destination"
            } else { dst.createRepo(dOwner, dOrg, r.name, r.private, r.description); "created" }
        }
        "git" -> {
            val specs = mutableListOf<RefSpec>()
            if ("branches" in o) specs += RefSpec("+refs/heads/*:refs/heads/*")
            if ("tags" in o) specs += RefSpec("+refs/tags/*:refs/tags/*")
            if (specs.isEmpty()) specs += RefSpec("+refs/heads/${r.defaultBranch}:refs/heads/${r.defaultBranch}")
            mirror("$web/${r.owner}/${r.name}.git", "$web/$dOwner/${r.name}.git", specs); "history pushed"
        }
        "labels" -> labels(r, dOwner)
        "milestones" -> milestones(r, dOwner)
        "issues" -> copyIssues(r, dOwner, o, false)
        "pulls" -> copyIssues(r, dOwner, o, true)
        "releases" -> releases(r, dOwner)
        "wiki" -> if (!r.hasWiki) "skipped: source has no wiki" else {
            mirror("$web/${r.owner}/${r.name}.wiki.git", "$web/$dOwner/${r.name}.wiki.git", listOf(RefSpec("+refs/heads/*:refs/heads/*"))); "wiki pushed"
        }
        else -> "skipped: unknown stage"
    }

    private suspend fun mirror(srcUrl: String, dstUrl: String, specs: List<RefSpec>) {
        val dir = File(cacheDir, "ghm-${System.nanoTime()}")
        val job: Job? = currentCoroutineContext()[Job]
        val monitor = object : ProgressMonitor {
            override fun start(totalTasks: Int) {}
            override fun beginTask(title: String?, totalWork: Int) {}
            override fun update(completed: Int) {}
            override fun endTask() {}
            override fun isCancelled(): Boolean = job?.isActive == false
        }
        try {
            Git.cloneRepository().setURI(srcUrl).setDirectory(dir).setBare(true).setCloneAllBranches(true).setProgressMonitor(monitor)
                .setCredentialsProvider(UsernamePasswordCredentialsProvider("x-access-token", src.token)).call().use { git ->
                    val results = git.push().setRemote(dstUrl).setRefSpecs(specs).setProgressMonitor(monitor)
                        .setCredentialsProvider(UsernamePasswordCredentialsProvider("x-access-token", dst.token)).call()
                    for (pr in results) for (u in pr.remoteUpdates) {
                        if (u.status != RemoteRefUpdate.Status.OK && u.status != RemoteRefUpdate.Status.UP_TO_DATE)
                            throw GitHubException("push ${u.remoteName}: ${u.status} ${u.message ?: ""}")
                    }
                }
        } finally { dir.deleteRecursively() }
    }

    private suspend fun labels(r: RepoRef, d: String): String {
        val have = dst.paginate("/repos/$d/${r.name}/labels").map { it.getString("name").lowercase() }.toSet()
        var n = 0
        for (l in src.paginate("/repos/${r.owner}/${r.name}/labels")) {
            checkpoint()
            if (l.getString("name").lowercase() in have) continue
            dst.postJson("/repos/$d/${r.name}/labels", JSONObject().put("name", l.getString("name")).put("color", l.getString("color")).put("description", l.str("description")))
            n++
        }
        return "$n labels created"
    }

    private suspend fun milestones(r: RepoRef, d: String): String {
        val have = dst.paginate("/repos/$d/${r.name}/milestones", "state=all").map { it.getString("title") }.toSet()
        var n = 0
        for (m in src.paginate("/repos/${r.owner}/${r.name}/milestones", "state=all")) {
            checkpoint()
            if (m.getString("title") in have) continue
            val body = JSONObject().put("title", m.getString("title")).put("state", m.getString("state")).put("description", m.str("description"))
            if (!m.isNull("due_on")) body.put("due_on", m.getString("due_on"))
            dst.postJson("/repos/$d/${r.name}/milestones", body); n++
        }
        return "$n milestones created"
    }

    private suspend fun copyIssues(r: RepoRef, d: String, o: Set<String>, pulls: Boolean): String {
        val kind = if (pulls) "pull" else "issue"
        val ms = dst.paginate("/repos/$d/${r.name}/milestones", "state=all").associate { it.getString("title") to it.getInt("number") }
        val items = src.paginate("/repos/${r.owner}/${r.name}/" + if (pulls) "pulls" else "issues", "state=all&sort=created&direction=asc")
        var n = 0
        for (item in items) {
            if (!pulls && item.has("pull_request")) continue
            checkpoint()
            val num = item.getInt("number")
            if (db.mapGet(jobId, r.fullName, kind, num) != null) continue
            val user = item.optJSONObject("user")?.str("login", "unknown") ?: "unknown"
            var head = "_Originally ${if (pulls) "PR" else "issue"} #$num by @$user on ${item.str("created_at")}_\n\n"
            if (pulls) head += "_Branches: `${item.getJSONObject("head").getString("ref")}` → `${item.getJSONObject("base").getString("ref")}`" +
                (if (!item.isNull("merged_at")) ", merged" else "") + "_\n\n"
            val labels = JSONArray(); item.optJSONArray("labels")?.let { a -> for (i in 0 until a.length()) labels.put(a.getJSONObject(i).getString("name")) }
            val body = JSONObject().put("title", (if (pulls) "[PR] " else "") + item.getString("title")).put("body", head + item.str("body")).put("labels", labels)
            item.optJSONObject("milestone")?.str("title")?.let { t -> ms[t]?.let { body.put("milestone", it) } }
            val created = dst.postJson("/repos/$d/${r.name}/issues", body)
            if ("issue_comments" in o) for (c in src.paginate("/repos/${r.owner}/${r.name}/issues/$num/comments")) {
                checkpoint()
                val cu = c.optJSONObject("user")?.str("login", "unknown") ?: "unknown"
                dst.postJson("/repos/$d/${r.name}/issues/${created.getInt("number")}/comments",
                    JSONObject().put("body", "_Comment by @$cu on ${c.str("created_at")}_\n\n${c.str("body")}"))
            }
            if (item.str("state") == "closed") dst.patchJson("/repos/$d/${r.name}/issues/${created.getInt("number")}", JSONObject().put("state", "closed"))
            db.mapSet(jobId, r.fullName, kind, num, created.getInt("number")); n++
        }
        return "$n ${kind}s migrated"
    }

    private suspend fun releases(r: RepoRef, d: String): String {
        val have = dst.paginate("/repos/$d/${r.name}/releases").map { it.getString("tag_name") }.toSet()
        var n = 0
        for (x in src.paginate("/repos/${r.owner}/${r.name}/releases").sortedBy { it.str("created_at") }) {
            checkpoint()
            if (x.getString("tag_name") in have) continue
            dst.postJson("/repos/$d/${r.name}/releases", JSONObject().put("tag_name", x.getString("tag_name"))
                .put("name", x.str("name", x.getString("tag_name"))).put("body", x.str("body"))
                .put("draft", x.optBoolean("draft")).put("prerelease", x.optBoolean("prerelease")))
            n++
        }
        return "$n releases created (assets not copied)"
    }
}
