package app.repoferry

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

@Composable
fun MonitorScreen(vm: MainViewModel, modifier: Modifier) {
    val p by vm.progress.collectAsState()
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var ask by remember { mutableStateOf(false) }
    val confirm by vm.confirm.collectAsState()
    LaunchedEffect(Unit) { while (true) { delay(1000); now = System.currentTimeMillis() } }
    val live = p.status == "running" || p.status == "paused"
    val elapsed = when {
        p.startedAt <= 0 -> 0L
        live -> now - p.startedAt
        else -> (vm.db.getJob(p.jobId)?.finished ?: 0L).let { if (it > 0) it - p.startedAt else 0L }
    }
    Column(modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Header("Live Monitor", "Progress is updated in real time; the job runs in the background.")
        Panel {
            Text(when (p.status) { "idle" -> "Idle"; "running" -> "Running"; "paused" -> "Paused"; "completed" -> "Completed"
                "failed" -> "Finished with errors"; "cancelled" -> "Cancelled"; else -> p.status }, style = MaterialTheme.typography.titleLarge)
            LinearProgressIndicator(progress = { if (p.total == 0) 0f else p.done.toFloat() / p.total }, modifier = Modifier.fillMaxWidth())
            Text("${p.done} / ${p.total} steps")
            Text("Repository: ${p.repo.ifEmpty { "—" }}"); Text("Stage: ${p.stage.ifEmpty { "—" }}")
            Text("Elapsed: ${clock(elapsed)}")
            Text("${p.completed} completed · ${p.failed} failed · ${p.skipped} skipped")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { vm.pause() }, enabled = p.status == "running") { Text("Pause") }
            OutlinedButton(onClick = { vm.resume() }, enabled = p.status == "paused") { Text("Resume") }
            OutlinedButton(onClick = { if (confirm) ask = true else vm.cancel() }, enabled = live) { Text("Cancel") }
        }
        LazyColumn(Modifier.weight(1f)) {
            items(p.items.reversed()) { i ->
                val color = when (i.status) { "done" -> OkColor; "failed" -> MaterialTheme.colorScheme.error; else -> WarnColor }
                Column(Modifier.padding(vertical = 4.dp)) {
                    Text("${i.repo} · ${i.stage}", style = MaterialTheme.typography.bodyMedium)
                    Text("${i.status}${if (i.detail.isNotEmpty()) " — ${i.detail}" else ""}", color = color, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
    if (ask) Confirm("Cancel migration", "Cancel the running migration? Completed steps are kept and the job can be resumed later.", { vm.cancel() }, { ask = false })
}
