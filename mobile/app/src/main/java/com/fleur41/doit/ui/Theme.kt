package com.fleur41.doit.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import com.fleur41.doit.R
import com.fleur41.doit.data.Priority
import com.fleur41.doit.data.ProjectColor

enum class Theme { Light, Dark, Automatic }

private class Colors(
    val background: Color, val card: Color, val raised: Color, val line: Color, val text: Color, val muted: Color,
    val violet: Color, val pink: Color, val lilac: Color, val blue: Color, val green: Color, val orange: Color, val red: Color,
    val bar: Color, val picked: Color, val praise: Color, val glow: List<Color>, val hero: List<Color>, val ringBars: Color,
)

private val Dark = Colors(
    background = Color(0xFF0B0812), card = Color(0xFF161021), raised = Color(0xFF231A34), line = Color(0x24BEA0FF),
    text = Color(0xFFF6F3FC), muted = Color(0xFFA9A0BD), violet = Color(0xFF8436F5), pink = Color(0xFFC75BFA), lilac = Color(0xFFCDAEFF),
    blue = Color(0xFF78AEFF), green = Color(0xFF55DD9E), orange = Color(0xFFF7B066), red = Color(0xFFFF7A88),
    bar = Color(0xFF1C1429), picked = Color(0xFF3A2A57), praise = Color(0xFF12241F),
    glow = listOf(Color(0xFF2C1257), Color(0xFF150C26)), hero = listOf(Color(0xFF34175F), Color(0xFF191029)), ringBars = Color(0xFFEDB4FF),
)

/** The same colours as the website's light theme. */
private val Light = Colors(
    background = Color(0xFFF8F6FD), card = Color(0xFFFFFFFF), raised = Color(0xFFEEE8FA), line = Color(0xFFE2DBF0),
    text = Color(0xFF1A1430), muted = Color(0xFF5F5875), violet = Color(0xFF7C2FEA), pink = Color(0xFFA93DF5), lilac = Color(0xFF6A26D9),
    blue = Color(0xFF2763CF), green = Color(0xFF0B7550), orange = Color(0xFF9A5206), red = Color(0xFFC3203B),
    bar = Color(0xFFFFFFFF), picked = Color(0xFFDCCFF6), praise = Color(0xFFE6F6EE),
    glow = listOf(Color(0xFFE6D8FF), Color(0xFFF1EAFE)), hero = listOf(Color(0xFFE4D3FF), Color(0xFFF4EDFF)), ringBars = Color(0xFF8B35EE),
)

/** The colours in use. Everything drawn with them is drawn again when the theme changes. */
object Palette {
    var light by mutableStateOf(false)
    private val now get() = if (light) Light else Dark
    val Background get() = now.background
    val Card get() = now.card
    val Raised get() = now.raised
    val Line get() = now.line
    val Text get() = now.text
    val Muted get() = now.muted
    val Violet get() = now.violet
    val Pink get() = now.pink
    val Lilac get() = now.lilac
    val Blue get() = now.blue
    val Green get() = now.green
    val Orange get() = now.orange
    val Red get() = now.red
    val Bar get() = now.bar
    val Picked get() = now.picked
    val Praise get() = now.praise
    val Glow get() = now.glow
    val Hero get() = now.hero
    val RingBars get() = now.ringBars
    val Accent = Brush.linearGradient(listOf(Color(0xFFA03AF0), Color(0xFF6A2BEA)))

    /** Text and icons on `Accent` and `Violet`, in both themes. */
    val OnAccent = Color(0xFFF6F3FC)
}

val Priority.color
    get() = when (this) {
        Priority.Urgent, Priority.High -> Palette.Red
        Priority.Medium -> Palette.Orange
        Priority.Low -> Palette.Green
    }

val ProjectColor.tint
    get() = when (this) {
        ProjectColor.Violet -> Palette.Violet
        ProjectColor.Blue -> Palette.Blue
        ProjectColor.Green -> Palette.Green
        ProjectColor.Orange -> Palette.Orange
        ProjectColor.Pink -> Palette.Pink
        ProjectColor.Red -> Palette.Red
    }

val Jakarta = FontFamily(
    Font(R.font.jakarta_regular, FontWeight.Normal),
    Font(R.font.jakarta_medium, FontWeight.Medium),
    Font(R.font.jakarta_semibold, FontWeight.SemiBold),
    Font(R.font.jakarta_bold, FontWeight.Bold),
)

@Composable
fun DoitTheme(theme: Theme, content: @Composable () -> Unit) {
    Palette.light = theme == Theme.Light || (theme == Theme.Automatic && !isSystemInDarkTheme())
    val base = Typography()
    MaterialTheme(
        colorScheme = (if (Palette.light) lightColorScheme() else darkColorScheme()).copy(
            primary = Palette.Violet, onPrimary = Palette.OnAccent, secondary = Palette.Lilac, background = Palette.Background,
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
