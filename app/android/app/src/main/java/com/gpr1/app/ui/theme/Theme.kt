package com.gpr1.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val DarkColors = darkColorScheme(
    primary = Color(0xFFFFB74D),
    onPrimary = Color(0xFF3E2600),
    primaryContainer = Color(0xFF5A3A00),
    onPrimaryContainer = Color(0xFFFFDDB3),
    secondary = Color(0xFF7FB8D8),
    onSecondary = Color(0xFF00344A),
    secondaryContainer = Color(0xFF1E4D66),
    onSecondaryContainer = Color(0xFFC6E7FF),
    background = Color(0xFF0F1418),
    onBackground = Color(0xFFE0E3E6),
    surface = Color(0xFF151B20),
    onSurface = Color(0xFFE0E3E6),
    surfaceVariant = Color(0xFF26313A),
    onSurfaceVariant = Color(0xFFBFC8D0),
    surfaceContainer = Color(0xFF1A2228),
    surfaceContainerHigh = Color(0xFF212A31),
    error = Color(0xFFFF8A80),
)

private val LightColors = lightColorScheme(
    primary = Color(0xFF8A5100),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFFFDDB3),
    onPrimaryContainer = Color(0xFF2C1600),
    secondary = Color(0xFF2E6C8E),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFC6E7FF),
    onSecondaryContainer = Color(0xFF001E2E),
)

/** Status colours used by chips and gauges, readable on both themes. */
object StatusColors {
    val Good = Color(0xFF4CAF50)
    val Warn = Color(0xFFFFA726)
    val Bad = Color(0xFFE53935)
}

@Composable
fun GprTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (darkTheme) DarkColors else LightColors, content = content)
}
