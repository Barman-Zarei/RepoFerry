package app.repoferry

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

private val STEPS = listOf("Source", "Destination", "Repositories", "Resources", "Review", "Start")
private const val PAGE = 25

@Composable
fun WizardScreen(vm: MainViewModel, modifier: Modifier, goMonitor: () -> Unit, goSettings: () -> Unit) {
    val step by vm.step.collectAsState()
    val src by vm.source.collectAsState(); val dst by vm.dest.collectAsState()
    val so by vm.srcOwner.collectAsState(); val dOwner by vm.dstOwner.collectAsState()
    val selected by vm.selected.collectAsState(); val options by vm.options.collectAsState()
    LaunchedEffect(src) { if (src != null && vm.srcOwner.value == null) vm.srcOwner.value = Owner(src!!.login, false) }
    LaunchedEffect(dst) { if (dst != null && vm.dstOwner.value == null) vm.dstOwner.value = Owner(dst!!.login, false) }
    LaunchedEffect(step) { if (step == 2) vm.prepareRepos() }
    val canNext = when (step) { 0 -> so != null && src != null; 1 -> dOwner != null && dst != null; 2 -> selected.isNotEmpty()
        3 -> validateOptions(options).isEmpty(); else -> true }
    Column(modifier.fillMaxSize().padding(16.dp)) {
        Header("Migration Wizard", "Move repositories between GitHub accounts in six steps.")
        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            itemsIndexed(STEPS) { i, t -> FilterChip(selected = i == step, onClick = {}, label = { Text("${i + 1} $t") }) }
        }
        Spacer(Modifier.height(12.dp))
        Box(Modifier.weight(1f)) {
            when (step) {
                0 -> OwnerStep("Select the source account", "Repositories are copied from here.", src, vm.owners(src), so, { vm.srcOwner.value = it }, goSettings)
                1 -> OwnerStep("Select the destination account or organization", "Repositories are created here.", dst, vm.owners(dst), dOwner, { vm.dstOwner.value = it }, goSettings)
                2 -> RepoStep(vm)
                3 -> ResourceStep(vm)
                4 -> ReviewStep(vm)
                else -> StartStep(vm, goMonitor)
            }
        }
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            OutlinedButton(onClick = { vm.step.value = step - 1 }, enabled = step > 0) { Text("Back") }
            if (step < STEPS.lastIndex) Button(onClick = { vm.step.value = step + 1 }, enabled = canNext) { Text("Next") }
        }
    }
}

@Composable
private fun OwnerStep(title: String, hint: String, account: Account?, owners: List<Owner>, current: Owner?, onPick: (Owner) -> Unit, goSettings: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(title, style = MaterialTheme.typography.titleMedium); Text(hint, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Panel {
            Text(if (account != null) "Connected as @${account.login}" else "No account connected. Add an access token in Settings.")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                items(owners) { o -> FilterChip(selected = o == current, onClick = { onPick(o) }, label = { Text(o.login + if (o.isOrg) " (org)" else "") }) }
            }
            OutlinedButton(onClick = goSettings) { Text("Manage accounts in Settings") }
        }
    }
}

@Composable
private fun RepoStep(vm: MainViewModel) {
    val load by vm.load.collectAsState(); val repos by vm.repos.collectAsState()
    val selected by vm.selected.collectAsState(); val conflicts by vm.conflicts.collectAsState()
    var query by rememberSaveable { mutableStateOf("") }; var vis by rememberSaveable { mutableIntStateOf(0) }; var page by rememberSaveable { mutableIntStateOf(0) }
    when (val l = load) {
        is Load.Loading, Load.Idle -> Centered { CircularProgressIndicator(); Text("Loading…") }
        is Load.Failed -> Centered { Text(l.message, color = MaterialTheme.colorScheme.error); Button(onClick = { vm.loadRepos() }) { Text("Retry") } }
        is Load.Ready -> {
            val filtered = repos.filter { r ->
                (vis == 0 || (vis == 1 && !r.private) || (vis == 2 && r.private)) &&
                    (query.isBlank() || r.name.contains(query, true) || r.description.contains(query, true))
            }
            val pages = maxOf(1, (filtered.size + PAGE - 1) / PAGE); val cur = page.coerceIn(0, pages - 1)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(query, { query = it; page = 0 }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Search repositories") })
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    listOf("All", "Public", "Private").forEachIndexed { i, t -> FilterChip(vis == i, { vis = i; page = 0 }, { Text(t) }) }
                    Spacer(Modifier.weight(1f)); IconButton(onClick = { vm.loadRepos() }) { Text("↻") }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { vm.selected.value = selected + filtered.map { it.fullName } }) { Text("Select all") }
                    OutlinedButton(onClick = { vm.selected.value = emptySet() }) { Text("Deselect all") }
                }
                if (filtered.isEmpty()) Text(if (repos.isEmpty()) "This account has no repositories." else "No repositories match.")
                LazyColumn(Modifier.weight(1f, fill = false)) {
                    items(filtered.drop(cur * PAGE).take(PAGE), key = { it.fullName }) { r ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(r.fullName in selected, { vm.toggle(r) })
                            Column(Modifier.weight(1f)) {
                                Text(r.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text((if (r.private) "Private" else "Public") + " · ${r.defaultBranch}" + if (r.description.isNotEmpty()) " · ${r.description}" else "",
                                    maxLines = 1, overflow = TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                            }
                            if (r.fullName in conflicts) Text("Exists", color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.labelMedium)
                        }
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = { page = cur - 1 }, enabled = cur > 0) { Text("‹") }
                    Text("Page ${cur + 1}/$pages · ${filtered.size} repos · ${selected.size} selected", style = MaterialTheme.typography.bodySmall)
                    TextButton(onClick = { page = cur + 1 }, enabled = cur < pages - 1) { Text("›") }
                }
            }
        }
    }
}

@Composable
private fun ResourceStep(vm: MainViewModel) {
    val options by vm.options.collectAsState()
    Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { vm.options.value = RECOMMENDED }) { Text("Recommended") }
            OutlinedButton(onClick = { vm.options.value = emptySet() }) { Text("Clear") }
        }
        RESOURCES.forEach { r ->
            val color = when (r.support) { Support.FULL -> OkColor; Support.PARTIAL -> WarnColor; Support.UNSUPPORTED -> MaterialTheme.colorScheme.error }
            Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(r.key in options, { vm.setOption(r.key, it) })
                Column(Modifier.weight(1f)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(r.label)
                        Text(when (r.support) { Support.FULL -> "Supported"; Support.PARTIAL -> "Partial"; Support.UNSUPPORTED -> "Not supported" }, color = color, style = MaterialTheme.typography.labelMedium)
                    }
                    if (r.note.isNotEmpty()) Text(r.note, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Switch("allow_existing" in options, { vm.setOption("allow_existing", it) }); Spacer(Modifier.width(8.dp)); Text("Reuse destination repositories that already exist")
        }
        validateOptions(options).forEach { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
private fun ReviewStep(vm: MainViewModel) {
    val so by vm.srcOwner.collectAsState(); val d by vm.dstOwner.collectAsState(); val repos by vm.repos.collectAsState()
    val selected by vm.selected.collectAsState(); val options by vm.options.collectAsState(); val conflicts by vm.conflicts.collectAsState()
    val chosen = repos.filter { it.fullName in selected }
    Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Panel {
            Text("Source: ${so?.login}"); Text("Destination: ${d?.login}")
            Text("Repositories (${chosen.size}): " + chosen.take(30).joinToString(", ") { it.name } + if (chosen.size > 30) " …" else "")
        }
        Panel {
            Text("Resources")
            RESOURCES.filter { it.key in options }.forEach { Text("• ${it.label}" + when (it.support) { Support.PARTIAL -> " — partial"; Support.UNSUPPORTED -> " — not supported"; else -> "" }) }
        }
        val c = chosen.map { it.fullName }.filter { it in conflicts }
        if (c.isNotEmpty() && "allow_existing" !in options)
            Text("Already exist at the destination and will fail unless reuse is allowed: ${c.joinToString(", ")}", color = MaterialTheme.colorScheme.error)
    }
}

@Composable
private fun StartStep(vm: MainViewModel, goMonitor: () -> Unit) {
    val err by vm.startError.collectAsState(); val p by vm.progress.collectAsState()
    var ask by remember { mutableStateOf(false) }
    val busy = p.status == "running" || p.status == "paused"
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Ready to migrate", style = MaterialTheme.typography.titleMedium)
        Text("The job keeps running in the background with a notification. Watch it live in the Monitor tab.", color = MaterialTheme.colorScheme.onSurfaceVariant)
        Button(onClick = { ask = true }, enabled = !busy, modifier = Modifier.fillMaxWidth()) { Text("Start migration") }
        if (busy) Text("A migration is already running.", color = MaterialTheme.colorScheme.error)
        err?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
    if (ask) Confirm("Start migration", "Start migrating the selected repositories?", { vm.startMigration(); if (vm.startError.value == null) goMonitor() }, { ask = false })
}
