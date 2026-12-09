package app.repoferry

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

@Composable
fun SettingsScreen(vm: MainViewModel, modifier: Modifier) {
    val ctx = LocalContext.current
    val status by vm.accountStatus.collectAsState()
    val theme by vm.theme.collectAsState(); val retries by vm.retries.collectAsState(); val confirm by vm.confirm.collectAsState()
    var srcToken by remember { mutableStateOf("") }; var dstToken by remember { mutableStateOf("") }
    var removeRole by remember { mutableStateOf<String?>(null) }
    val uri = LocalUriHandler.current
    val backup = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { out ->
        out?.let { u -> ctx.contentResolver.openOutputStream(u)?.use { os -> vm.db.databaseFile().inputStream().use { it.copyTo(os) } } }
    }
    val version = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrDefault("") }
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Header("Settings", "Everything is saved automatically.")
        Panel {
            Text("GitHub authentication", style = MaterialTheme.typography.titleMedium)
            Text("Use a personal access token with the repo scope (and read:org for organizations). Tokens are kept in encrypted storage.",
                color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            for ((role, label) in listOf("source" to "Source token", "dest" to "Destination token")) {
                val value = if (role == "source") srcToken else dstToken
                OutlinedTextField(value, { if (role == "source") srcToken = it else dstToken = it }, Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text(label) }, visualTransformation = PasswordVisualTransformation())
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Button(onClick = { if (value.isNotBlank()) { vm.connect(role, value.trim()); if (role == "source") srcToken = "" else dstToken = "" } }) { Text("Verify & save") }
                    OutlinedButton(onClick = { removeRole = role }) { Text("Remove") }
                }
                Text(status[role] ?: "Not connected", color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
            }
        }
        Panel {
            Text("Appearance", style = MaterialTheme.typography.titleMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("dark" to "Dark", "light" to "Light", "system" to "System").forEach { (k, v) -> FilterChip(theme == k, { vm.setTheme(k) }, { Text(v) }) }
            }
        }
        Panel {
            Text("Network and retries", style = MaterialTheme.typography.titleMedium)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Retries per request"); OutlinedButton(onClick = { vm.setRetries(retries - 1) }) { Text("−") }
                Text(retries.toString()); OutlinedButton(onClick = { vm.setRetries(retries + 1) }) { Text("+") }
            }
            Text("Applies the next time an account is verified.", color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
        }
        Panel {
            Text("Backup", style = MaterialTheme.typography.titleMedium)
            OutlinedButton(onClick = { backup.launch("repoferry-backup.db") }) { Text("Back up database") }
        }
        Panel {
            Text("Preferences", style = MaterialTheme.typography.titleMedium)
            Row(verticalAlignment = Alignment.CenterVertically) { Switch(confirm, { vm.setConfirm(it) }); Spacer(Modifier.width(8.dp)); Text("Confirm before cancelling a migration") }
        }
        Panel {
            Text("About", style = MaterialTheme.typography.titleMedium)
            Text("RepoFerry $version · MIT License"); Text("Migrate GitHub repositories and their data between accounts and organizations.")
            TextButton(onClick = { uri.openUri("https://docs.github.com/en/rest") }) { Text("GitHub REST API reference") }
        }
    }
    removeRole?.let { r -> Confirm("Remove token", "Remove the stored token and disconnect this account?", { vm.disconnect(r) }, { removeRole = null }) }
}
