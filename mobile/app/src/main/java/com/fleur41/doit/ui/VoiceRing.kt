package com.fleur41.doit.ui

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp

private val BARS = listOf(0.45f, 0.8f, 1f, 0.65f, 0.4f)

/** The glowing voice button. It turns slowly while waiting and swells with the user's voice. `level` is null when idle. */
@Composable
fun VoiceRing(size: Dp, level: Float?, label: String, enabled: Boolean = true, onClick: () -> Unit) {
    val angle by rememberInfiniteTransition(label = "ring").animateFloat(0f, 360f, infiniteRepeatable(tween(12_000, easing = LinearEasing)), "angle")
    val swell by animateFloatAsState(level ?: 0f, tween(90), label = "swell")
    Canvas(
        Modifier.size(size).alpha(if (enabled) 1f else 0.5f).clip(CircleShape)
            .clickable(enabled, role = Role.Button, onClick = onClick).semantics { contentDescription = label },
    ) {
        val r = this.size.minDimension / 2
        scale(0.92f + swell * 0.08f) {
            rotate(angle) {
                drawCircle(Brush.radialGradient(0.62f to Color.Transparent, 0.72f to Palette.Pink.copy(alpha = 0.55f), 1f to Color.Transparent), r)
                drawCircle(
                    Brush.linearGradient(listOf(Color(0xFF5B21F0), Palette.Pink, Color(0xFFFFDDFF)), Offset(0f, r * 2), Offset(r * 2, 0f)),
                    r * 0.73f, Offset(center.x + r * 0.02f, center.y - r * 0.02f),
                )
                drawCircle(Palette.Background, r * 0.675f)
            }
        }
        val width = r * 0.055f
        BARS.forEachIndexed { i, tall ->
            val height = r * (0.1f + tall * (if (level == null) 0.26f else 0.08f + swell * 0.5f))
            drawRoundRect(
                Color(0xFFEDB4FF), Offset(center.x + (i - 2) * width * 2.1f - width / 2, center.y - height / 2),
                Size(width, height), CornerRadius(width),
            )
        }
    }
}
