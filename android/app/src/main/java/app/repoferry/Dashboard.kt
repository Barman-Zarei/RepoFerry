package app.repoferry

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

@Composable
fun DashboardScreen(vm: MainViewModel, modifier: Modifier, goMigrate: () -> Unit, goMonitor: () -> Unit) {
    val tick by vm.ticker.collectAsState()
    val src by vm.source.collectAsState(); val dst by vm.dest.collectAsState()
    val p by vm.progress.collectAsState()
    val stats = remember(tick) { vm.db.stats() }; val migrated = remember(tick) { vm.db.reposMigrated() }
    val jobs = remember(tick) { vm.db.listJobs(10) }
    val busy = p.status == "running" || p.status == "paused"
    val err by vm.startError.collectAsState()
    LazyColumn(modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item { Header("RepoFerry", "Overview of your accounts and migration activity.") }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Stat("Repositories migrated", migrated.toString(), Modifier.weight(1f)); Stat("Successful", (stats["done"] ?: 0).toString(), Modifier.weight(1f))
            }
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Stat("Failed", (stats["failed"] ?: 0).toString(), Modifier.weight(1f))
                Stat("Skipped / unsupported", ((stats["skipped"] ?: 0) + (stats["unsupported"] ?: 0)).toString(), Modifier.weight(1f))
            }
        }
        item {
            Panel {
                Text("Connected GitHub accounts", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text("Source: " + (src?.let { "@${it.login}" } ?: "not connected")); Text("Destination: " + (dst?.let { "@${it.login}" } ?: "not connected"))
            }
        }
        item {
            Button(onClick = if (busy) goMonitor else goMigrate, modifier = Modifier.fillMaxWidth()) { Text(if (busy) "View running migration" else "Start a new migration") }
            err?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
        item { Text("Recent migrations", color = MaterialTheme.colorScheme.onSurfaceVariant) }
        if (jobs.isEmpty()) item { Text("No migrations yet. Start your first one above.") }
        items(jobs) { j ->
            Panel {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("#${j.id}  ${j.source} → ${j.dest}"); Text("${j.status} · ${fmt(j.created)}", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (j.status in RESUMABLE && !busy) OutlinedButton(onClick = { vm.resumeJob(j.id); goMonitor() }) { Text("Resume") }
                }
            }
        }
    }
}
