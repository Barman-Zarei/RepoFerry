package app.repoferry

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

class Account(val login: String, val orgs: List<String>, val api: GitHubApi)
data class Owner(val login: String, val isOrg: Boolean)

sealed class Load {
    object Idle : Load()
    object Loading : Load()
    data class Failed(val message: String) : Load()
    object Ready : Load()
}

@OptIn(ExperimentalCoroutinesApi::class)
class MainViewModel(app: Application) : AndroidViewModel(app) {
    val db = Db(app)
    private val secrets = Secrets(app)
    private val prefs = app.getSharedPreferences("settings", Context.MODE_PRIVATE)

    val source = MutableStateFlow<Account?>(null)
    val dest = MutableStateFlow<Account?>(null)
    val accountStatus = MutableStateFlow(mapOf<String, String>())

    // wizard state
    val step = MutableStateFlow(0)
    val srcOwner = MutableStateFlow<Owner?>(null)
    val dstOwner = MutableStateFlow<Owner?>(null)
    val repos = MutableStateFlow<List<RepoRef>>(emptyList())
    val conflicts = MutableStateFlow<Set<String>>(emptySet())
    val selected = MutableStateFlow<Set<String>>(emptySet())
    val load = MutableStateFlow<Load>(Load.Idle)
    val options = MutableStateFlow(RECOMMENDED)
    val startError = MutableStateFlow<String?>(null)

    // settings
    val theme = MutableStateFlow(prefs.getString("theme", "dark") ?: "dark")
    val retries = MutableStateFlow(prefs.getInt("retries", 3))
    val confirm = MutableStateFlow(prefs.getBoolean("confirm", true))

    // progress + a counter screens use to re-query the database
    val progress = MutableStateFlow(Progress())
    val ticker = MutableStateFlow(0)
    private var loadedKey: Pair<Owner?, Owner?>? = null

    init {
        db.markInterrupted()
        for (role in listOf("source", "dest")) secrets.load(role)?.let { connect(role, it, persist = false) }
        viewModelScope.launch {
            Migrations.engine.flatMapLatest { it?.progress ?: flowOf(Progress()) }.collect { p -> progress.value = p; ticker.value++ }
        }
    }

    // accounts -----------------------------------------------------------
    fun connect(role: String, token: String, persist: Boolean = true) {
        setStatus(role, "Verifying…")
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val api = GitHubApi(token, retries = retries.value)
                val acc = Account(api.me().getString("login"), api.orgs().map { it.getString("login") }, api)
                if (persist) secrets.save(role, token)
                (if (role == "source") source else dest).value = acc
                setStatus(role, "Connected as @${acc.login}")
            } catch (e: Exception) { setStatus(role, "Failed: ${e.message}") }
        }
    }

    fun disconnect(role: String) {
        secrets.remove(role); (if (role == "source") source else dest).value = null; setStatus(role, "Not connected")
    }

    private fun setStatus(role: String, msg: String) { accountStatus.value = accountStatus.value + (role to msg) }

    fun owners(a: Account?): List<Owner> = if (a == null) emptyList() else listOf(Owner(a.login, false)) + a.orgs.map { Owner(it, true) }

    // repositories -------------------------------------------------------
    fun prepareRepos() {
        val key = srcOwner.value to dstOwner.value
        if (key != loadedKey) { loadedKey = key; selected.value = emptySet(); loadRepos() }
    }

    fun loadRepos() {
        val s = source.value ?: run { load.value = Load.Failed("Connect your source account in Settings first."); return }
        val so = srcOwner.value ?: return
        val d = dest.value; val dOwner = dstOwner.value
        load.value = Load.Loading
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val list = s.api.listRepos(so.login, so.isOrg).map { RepoRef.fromApi(it) }
                val names = try { if (d != null && dOwner != null) d.api.listRepos(dOwner.login, dOwner.isOrg).map { it.getString("name").lowercase() }.toSet() else null }
                catch (e: Exception) { null }   // conflict detection is best-effort
                repos.value = list
                conflicts.value = if (names == null) emptySet() else list.filter { it.name.lowercase() in names }.map { it.fullName }.toSet()
                selected.value = selected.value.intersect(list.map { it.fullName }.toSet())
                load.value = Load.Ready
            } catch (e: Exception) { load.value = Load.Failed(e.message ?: "Failed to load repositories") }
        }
    }

    fun toggle(r: RepoRef) { selected.value = if (r.fullName in selected.value) selected.value - r.fullName else selected.value + r.fullName }
    fun setOption(key: String, on: Boolean) { options.value = if (on) options.value + key else options.value - key }

    // jobs ---------------------------------------------------------------
    fun startMigration() {
        startError.value = null
        val so = srcOwner.value; val dOwner = dstOwner.value
        val chosen = repos.value.filter { it.fullName in selected.value }
        val problems = validateOptions(options.value)
        when {
            Migrations.running -> startError.value = "A migration is already running."
            source.value == null || dest.value == null || so == null || dOwner == null -> startError.value = "Connect both accounts in Settings first."
            chosen.isEmpty() -> startError.value = "Select at least one repository."
            problems.isNotEmpty() -> startError.value = problems.joinToString("; ")
            else -> {
                val cfg = JSONObject().put("options", JSONArray(options.value.sorted())).put("repos", JSONArray(chosen.map { it.toJson() }))
                    .put("src_owner", so.login).put("src_is_org", so.isOrg).put("dest_owner", dOwner.login).put("dest_is_org", dOwner.isOrg)
                startService(db.createJob(so.login, dOwner.login, cfg))
            }
        }
    }

    fun resumeJob(id: Long) {
        if (Migrations.running) { startError.value = "A migration is already running."; return }
        startService(id)
    }

    private fun startService(jobId: Long) {
        val app = getApplication<Application>()
        ContextCompat.startForegroundService(app, Intent(app, MigrationService::class.java).putExtra("job", jobId))
    }

    fun pause() { Migrations.engine.value?.pause() }
    fun resume() { Migrations.engine.value?.resume() }
    fun cancel() { Migrations.cancel() }

    // settings -----------------------------------------------------------
    fun setTheme(t: String) { theme.value = t; prefs.edit().putString("theme", t).apply() }
    fun setRetries(n: Int) { retries.value = n.coerceIn(0, 10); prefs.edit().putInt("retries", retries.value).apply() }
    fun setConfirm(b: Boolean) { confirm.value = b; prefs.edit().putBoolean("confirm", b).apply() }
}
