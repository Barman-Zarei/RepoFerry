package app.repoferry

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import org.json.JSONObject

@Composable
fun HistoryScreen(vm: MainViewModel, modifier: Modifier) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    Column(modifier.fillMaxSize()) {
        TabRow(selectedTabIndex = tab) {
            Tab(selected = tab == 0, onClick = { tab = 0 }, text = { Text("Logs") })
            Tab(selected = tab == 1, onClick = { tab = 1 }, text = { Text("Reports") })
        }
        if (tab == 0) LogsTab(vm) else ReportsTab(vm)
    }
}

@Composable
private fun LogsTab(vm: MainViewModel) {
    val ctx = LocalContext.current
    val tick by vm.ticker.collectAsState()
    var query by rememberSaveable { mutableStateOf("") }; var level by rememberSaveable { mutableStateOf<String?>(null) }
    var open by remember { mutableStateOf<Int?>(null) }
    val rows = remember(tick, query, level) { vm.db.logs(level, query) }
    fun text() = rows.reversed().joinToString("\n") { "${fmt(it.ts)} [${it.level}] #${it.jobId} ${it.message}" }
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        uri?.let { ctx.contentResolver.openOutputStream(it)?.use { os -> os.write(text().toByteArray()) } }
    }
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Search logs") })
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(level == null, { level = null }, { Text("All") })
            listOf("INFO", "WARNING", "ERROR").forEach { l -> FilterChip(level == l, { level = l }, { Text(l) }) }
            Spacer(Modifier.weight(1f)); OutlinedButton(onClick = { export.launch("repoferry.log") }) { Text("Export") }
        }
        if (rows.isEmpty()) Text("No log entries.")
        LazyColumn(Modifier.weight(1f)) {
            items(rows.size) { i ->
                val r = rows[i]
                val c = when (r.level) { "ERROR" -> MaterialTheme.colorScheme.error; "WARNING" -> WarnColor; else -> MaterialTheme.colorScheme.onSurface }
                Column(Modifier.fillMaxWidth().clickable { open = if (open == i) null else i }.padding(vertical = 4.dp)) {
                    Text("${fmt(r.ts)} · ${r.level} · #${r.jobId}", color = c, style = MaterialTheme.typography.labelSmall)
                    Text(r.message, maxLines = if (open == i) Int.MAX_VALUE else 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun ReportsTab(vm: MainViewModel) {
    val ctx = LocalContext.current
    val tick by vm.ticker.collectAsState()
    val jobs = remember(tick) { vm.db.listJobs(100) }
    var sel by rememberSaveable { mutableStateOf<Long?>(null) }
    val id = sel ?: jobs.firstOrNull()?.id
    val report: JSONObject? = remember(id, tick) { id?.let { runCatching { Reports.build(vm.db, it) }.getOrNull() } }
    fun write(uri: android.net.Uri?, text: String) { uri?.let { ctx.contentResolver.openOutputStream(it)?.use { os -> os.write(text.toByteArray()) } } }
    val saveJson = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { write(it, report?.toString(2) ?: "") }
    val saveHtml = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/html")) { write(it, report?.let { r -> Reports.html(r) } ?: "") }
    if (jobs.isEmpty() || report == null) { Centered { Text("No reports yet. Run a migration first.") }; return }
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            items(jobs) { j -> FilterChip(j.id == id, { sel = j.id }, { Text("#${j.id} ${j.status}") }) }
        }
        val s = report.getJSONObject("summary")
        Panel {
            Text("${report.getJSONObject("job").getString("source")} → ${report.getJSONObject("job").getString("dest")}")
            Text("Succeeded ${s.getInt("done")} · Failed ${s.getInt("failed")} · Skipped ${s.getInt("skipped")} · Unsupported ${s.getInt("unsupported")}")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { saveJson.launch("report-$id.json") }) { Text("Save JSON") }
            OutlinedButton(onClick = { saveHtml.launch("report-$id.html") }) { Text("Save HTML") }
        }
        LazyColumn(Modifier.weight(1f)) {
            for ((key, title) in listOf("failed" to "Failed", "unsupported" to "Unsupported", "skipped" to "Skipped")) {
                val a = report.getJSONArray(key)
                if (a.length() > 0) item { Text("$title (${a.length()})", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp)) }
                items(a.length()) { i ->
                    val o = a.getJSONObject(i)
                    Text("${o.getString("repo")} · ${o.getString("stage")} — ${o.str("detail").ifEmpty { o.str("note") }}", style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}
