package app.repoferry

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        setContent {
            val theme by vm.theme.collectAsState()
            RepoFerryTheme(theme) { Root(vm) }
        }
    }
}

private data class Tab(val title: String, val icon: ImageVector)

@Composable
private fun Root(vm: MainViewModel) {
    val tabs = listOf(Tab("Home", Icons.Default.Home), Tab("Migrate", Icons.Default.Add), Tab("Monitor", Icons.Default.PlayArrow),
        Tab("History", Icons.Default.List), Tab("Settings", Icons.Default.Settings))
    var tab by rememberSaveable { mutableIntStateOf(0) }
    Scaffold(bottomBar = {
        NavigationBar {
            tabs.forEachIndexed { i, t ->
                NavigationBarItem(selected = tab == i, onClick = { tab = i }, icon = { Icon(t.icon, t.title) }, label = { Text(t.title) })
            }
        }
    }) { pad ->
        val m = Modifier.padding(pad)
        when (tab) {
            0 -> DashboardScreen(vm, m, goMigrate = { tab = 1 }, goMonitor = { tab = 2 })
            1 -> WizardScreen(vm, m, goMonitor = { tab = 2 }, goSettings = { tab = 4 })
            2 -> MonitorScreen(vm, m)
            3 -> HistoryScreen(vm, m)
            else -> SettingsScreen(vm, m)
        }
    }
}
