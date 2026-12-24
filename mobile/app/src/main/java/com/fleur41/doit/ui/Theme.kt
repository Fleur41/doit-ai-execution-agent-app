package com.fleur41.doit.ui

import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import com.fleur41.doit.R
import com.fleur41.doit.data.Priority

object Palette {
    val Background = Color(0xFF0B0812)
    val Card = Color(0xFF161021)
    val Raised = Color(0xFF231A34)
    val Line = Color(0x24BEA0FF)
    val Text = Color(0xFFF6F3FC)
    val Muted = Color(0xFFA9A0BD)
    val Violet = Color(0xFF8436F5)
    val Pink = Color(0xFFC75BFA)
    val Lilac = Color(0xFFCDAEFF)
    val Blue = Color(0xFF78AEFF)
    val Green = Color(0xFF55DD9E)
    val Orange = Color(0xFFF7B066)
    val Red = Color(0xFFFF7A88)
    val Accent = Brush.linearGradient(listOf(Color(0xFFA03AF0), Color(0xFF6A2BEA)))
}

val Priority.color
    get() = when (this) {
        Priority.Urgent, Priority.High -> Palette.Red
        Priority.Medium -> Palette.Orange
        Priority.Low -> Palette.Green
    }

val Jakarta = FontFamily(
    Font(R.font.jakarta_regular, FontWeight.Normal),
    Font(R.font.jakarta_medium, FontWeight.Medium),
    Font(R.font.jakarta_semibold, FontWeight.SemiBold),
    Font(R.font.jakarta_bold, FontWeight.Bold),
)

@Composable
fun DoitTheme(content: @Composable () -> Unit) {
    val base = Typography()
    MaterialTheme(
        colorScheme = darkColorScheme(
            primary = Palette.Violet, onPrimary = Palette.Text, secondary = Palette.Lilac, background = Palette.Background,
            onBackground = Palette.Text, surface = Palette.Card, onSurface = Palette.Text, surfaceContainerLow = Palette.Card,
            surfaceContainerHigh = Palette.Card, surfaceContainerHighest = Palette.Raised, onSurfaceVariant = Palette.Muted,
            outline = Palette.Line, error = Palette.Red,
        ),
        typography = base.copy(
            bodyLarge = base.bodyLarge.copy(fontFamily = Jakarta),
            bodyMedium = base.bodyMedium.copy(fontFamily = Jakarta),
            labelLarge = base.labelLarge.copy(fontFamily = Jakarta),
            headlineSmall = base.headlineSmall.copy(fontFamily = Jakarta, fontWeight = FontWeight.Bold),
        ),
    ) {
        CompositionLocalProvider(LocalContentColor provides Palette.Text, content = content)
    }
}
