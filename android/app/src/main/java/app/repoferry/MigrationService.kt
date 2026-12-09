package app.repoferry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import org.json.JSONArray

/** Process-wide handle to the running engine so the UI can observe and control it. */
object Migrations {
    val engine = MutableStateFlow<MigrationEngine?>(null)
    @Volatile var running = false
    @Volatile internal var job: Job? = null

    fun cancel() { job?.cancel() }
}

/** Foreground service: keeps migrations alive while the app is in the background. */
class MigrationService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val channel = "migration"
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(channel, "Migration", NotificationManager.IMPORTANCE_LOW))
        fun note(text: String, done: Int = 0, total: Int = 0): Notification = NotificationCompat.Builder(this, channel)
            .setSmallIcon(android.R.drawable.stat_sys_download).setContentTitle("RepoFerry").setContentText(text).setOngoing(true)
            .setOnlyAlertOnce(true).apply { if (total > 0) setProgress(total, done, false) }.build()
        ServiceCompat.startForeground(this, 1, note("Starting migration…"), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)

        val jobId = intent?.getLongExtra("job", -1L) ?: -1L
        if (Migrations.running || jobId < 0) { stopSelf(); return START_NOT_STICKY }   // duplicate jobs are refused
        Migrations.running = true
        val db = Db(applicationContext); val secrets = Secrets(applicationContext)
        Migrations.job = scope.launch {
            try {
                val job = db.getJob(jobId) ?: return@launch
                val cfg = job.config
                val retries = getSharedPreferences("settings", MODE_PRIVATE).getInt("retries", 3)
                val engine = MigrationEngine(GitHubApi(secrets.load("source") ?: error("Source account not connected"), retries = retries),
                    GitHubApi(secrets.load("dest") ?: error("Destination account not connected"), retries = retries), db, cacheDir)
                Migrations.engine.value = engine
                val watcher = launch {
                    engine.progress.collect { p -> if (p.status == "running" || p.status == "paused")
                        nm.notify(1, note("${p.repo} — ${p.stage}", p.done, p.total)) }
                }
                val arr: JSONArray = cfg.getJSONArray("repos")
                val repos = (0 until arr.length()).map { RepoRef.fromJson(arr.getJSONObject(it)) }
                val opts = cfg.getJSONArray("options").let { a -> (0 until a.length()).map { a.getString(it) }.toSet() }
                try { engine.run(jobId, repos, cfg.getString("dest_owner"), cfg.getBoolean("dest_is_org"), opts) } finally { watcher.cancel() }
            } catch (e: CancellationException) {
                // cancelled by the user; engine already recorded the state
            } catch (e: Exception) {
                db.addLog(jobId, "ERROR", "Migration could not start: ${e.message}"); db.setJobStatus(jobId, "failed")
            } finally {
                Migrations.running = false
                nm.cancel(1); stopSelf()
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() { scope.coroutineContext[Job]?.cancel(); Migrations.running = false; super.onDestroy() }
}
