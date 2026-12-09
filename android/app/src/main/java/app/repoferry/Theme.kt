package app.repoferry

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

private val Dark = darkColorScheme(primary = Color(0xFF6C93FF), onPrimary = Color(0xFF0B1330), background = Color(0xFF0F1115),
    surface = Color(0xFF161A22), surfaceVariant = Color(0xFF1B2029), onSurface = Color(0xFFE8EBF2), onSurfaceVariant = Color(0xFFA3ADC2),
    outline = Color(0xFF2A3140), error = Color(0xFFFF7B7B))
private val Light = lightColorScheme(primary = Color(0xFF2F5FE0), onPrimary = Color.White, background = Color(0xFFF4F6FA),
    surface = Color.White, surfaceVariant = Color(0xFFEAEFFA), onSurface = Color(0xFF1A2030), onSurfaceVariant = Color(0xFF505A70),
    outline = Color(0xFFD4DAE8), error = Color(0xFFB42323))

val OkColor = Color(0xFF3ECF8E)
val WarnColor = Color(0xFFF5B73D)

@Composable
fun RepoFerryTheme(mode: String, content: @Composable () -> Unit) {
    val dark = when (mode) { "light" -> false; "system" -> isSystemInDarkTheme(); else -> true }
    MaterialTheme(colorScheme = if (dark) Dark else Light,
        typography = Typography(headlineSmall = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.Bold)), content = content)
}
