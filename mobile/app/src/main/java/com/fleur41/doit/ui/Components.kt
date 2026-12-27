package com.fleur41.doit.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import java.time.Instant

@Composable
fun Txt(
    text: String,
    modifier: Modifier = Modifier,
    size: Int = 15,
    weight: FontWeight = FontWeight.Normal,
    color: Color = Palette.Text,
    align: TextAlign = TextAlign.Start,
    style: TextStyle = TextStyle.Default,
) = Text(text, modifier, color, fontSize = size.sp, lineHeight = (size * 1.38).sp, fontWeight = weight, fontFamily = Jakarta, textAlign = align, style = style)

/** With one part marked, such as what a search found. */
@Composable
fun Marked(text: String, part: IntRange?, mark: Color, modifier: Modifier = Modifier, size: Int = 15, weight: FontWeight = FontWeight.Normal, color: Color = Palette.Text, onPlaced: (top: Int) -> Unit) = Text(
    buildAnnotatedString {
        append(text)
        if (part != null) addStyle(SpanStyle(background = mark), part.first, part.last + 1)
    },
    modifier, color, fontSize = size.sp, lineHeight = (size * 1.38).sp, fontWeight = weight, fontFamily = Jakarta, style = TextStyle.Default,
    onTextLayout = { onPlaced(it.getLineTop(it.getLineForOffset(part?.first ?: 0)).toInt()) },
)

@Composable
fun Title(text: String, modifier: Modifier = Modifier, size: Int = 28, align: TextAlign = TextAlign.Start) =
    Txt(text, modifier.semantics { heading() }, size, FontWeight.Bold, align = align)

/** Page background with the soft violet glow at the top. */
@Composable
fun Backdrop(content: @Composable BoxScope.() -> Unit) = Box(
    Modifier.fillMaxSize().background(Palette.Background)
        .background(Brush.verticalGradient(0f to Palette.Glow[0], 0.2f to Palette.Glow[1], 0.45f to Palette.Background)),
    content = content,
)

/** A scrolling page. `tabs` leaves room for the floating bottom bar. */
@Composable
fun Page(title: String? = null, onBack: (() -> Unit)? = null, tabs: Boolean = false, action: @Composable () -> Unit = {}, content: @Composable ColumnScope.() -> Unit) = Backdrop {
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().imePadding().verticalScroll(rememberScrollState())
            .padding(start = 20.dp, end = 20.dp, top = 12.dp, bottom = if (tabs) 116.dp else 28.dp),
        verticalArrangement = Arrangement.spacedBy(18.dp),
    ) {
        if (title != null || onBack != null) TopBar(title.orEmpty(), onBack, action)
        content()
    }
}

@Composable
fun TopBar(title: String, onBack: (() -> Unit)?, action: @Composable () -> Unit = {}) =
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        if (onBack != null) IconBtn(Icons.AutoMirrored.Rounded.ArrowBack, "Back", onClick = onBack)
        Title(title, Modifier.weight(1f), if (onBack == null) 28 else 20)
        action()
    }

@Composable
fun Panel(modifier: Modifier = Modifier, line: Color = Palette.Line, fill: Color = Palette.Card, content: @Composable ColumnScope.() -> Unit) = Column(
    modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(fill).border(1.dp, line, RoundedCornerShape(24.dp)).padding(18.dp),
    Arrangement.spacedBy(14.dp), content = content,
)

enum class Kind { Primary, Soft, Ghost, Danger }

@Composable
fun Btn(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    kind: Kind = Kind.Primary,
    icon: ImageVector? = null,
    enabled: Boolean = true,
    small: Boolean = false,
    working: Boolean = false,
) {
    val shape = RoundedCornerShape(if (small) 14.dp else 18.dp)
    val color = when (kind) { Kind.Primary -> Palette.OnAccent; Kind.Soft -> Palette.Text; Kind.Ghost -> Palette.Lilac; Kind.Danger -> Palette.Red }
    val fill = when (kind) {
        Kind.Primary -> Modifier.background(Palette.Accent)
        Kind.Soft -> Modifier.background(Palette.Raised)
        Kind.Ghost -> Modifier
        Kind.Danger -> Modifier.background(Palette.Red.copy(alpha = 0.14f))
    }
    Row(
        modifier.alpha(if (enabled) 1f else 0.5f).clip(shape).then(fill)
            .clickable(enabled = enabled && !working, role = Role.Button, onClick = onClick)
            .defaultMinSize(minHeight = if (small) 44.dp else 52.dp).padding(horizontal = if (small) 14.dp else 20.dp, vertical = 8.dp),
        Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), Alignment.CenterVertically,
    ) {
        if (working) CircularProgressIndicator(Modifier.size(18.dp), color, 2.dp)
        else if (icon != null) Icon(icon, null, Modifier.size(20.dp), color)
        Txt(label, size = if (small) 14 else 16, weight = FontWeight.SemiBold, color = color, align = TextAlign.Center)
    }
}

@Composable
fun IconBtn(icon: ImageVector, label: String, modifier: Modifier = Modifier, tint: Color = Palette.Text, fill: Color = Palette.Raised, enabled: Boolean = true, onClick: () -> Unit) = Box(
    modifier.alpha(if (enabled) 1f else 0.5f).size(46.dp).clip(CircleShape).background(fill).clickable(enabled, role = Role.Button, onClick = onClick),
    Alignment.Center,
) { Icon(icon, label, Modifier.size(22.dp), tint) }

/** A row of choices where one is selected. */
@Composable
fun <T> Choice(options: List<Pair<T, String>>, value: T, onChange: (T) -> Unit) =
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        for ((option, label) in options) {
            val on = option == value
            Box(
                Modifier.clip(CircleShape).background(if (on) Palette.Violet else Palette.Card)
                    .border(BorderStroke(1.dp, if (on) Palette.Violet else Palette.Line), CircleShape)
                    .selectable(on, role = Role.RadioButton) { onChange(option) }.heightIn(min = 44.dp).padding(horizontal = 16.dp),
                Alignment.Center,
            ) { Txt(label, size = 14, weight = FontWeight.SemiBold, color = if (on) Palette.OnAccent else Palette.Muted) }
        }
    }

@Composable
fun Labelled(label: String, content: @Composable () -> Unit) = Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
    Txt(label, weight = FontWeight.SemiBold)
    content()
}

@Composable
fun Field(
    label: String,
    value: String,
    onChange: (String) -> Unit,
    modifier: Modifier = Modifier,
    hint: String? = null,
    lines: Int = 1,
    keyboard: KeyboardOptions = KeyboardOptions.Default,
    onDone: KeyboardActions = KeyboardActions.Default,
    mask: VisualTransformation = VisualTransformation.None,
) = OutlinedTextField(
    value, onChange, modifier.fillMaxWidth(),
    textStyle = TextStyle(fontFamily = Jakarta, fontSize = 16.sp, color = Palette.Text),
    label = { Text(label) }, supportingText = hint?.let { { Txt(it, size = 13, color = Palette.Muted) } },
    singleLine = lines == 1, minLines = lines, keyboardOptions = keyboard, keyboardActions = onDone, visualTransformation = mask,
    shape = RoundedCornerShape(16.dp),
    colors = OutlinedTextFieldDefaults.colors(
        unfocusedContainerColor = Palette.Card, focusedContainerColor = Palette.Card,
        unfocusedBorderColor = Palette.Line, focusedBorderColor = Palette.Violet, focusedLabelColor = Palette.Lilac, cursorColor = Palette.Pink,
    ),
)

@Composable
fun Stepper(label: String, value: Int, range: IntRange, step: Int, show: (Int) -> String, onChange: (Int) -> Unit) =
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Txt(label, Modifier.weight(1f), weight = FontWeight.Medium)
        IconBtn(Icons.Rounded.Remove, "Less: $label", enabled = value > range.first) { onChange((value - step).coerceIn(range)) }
        Txt(show(value), Modifier.widthIn(min = 72.dp), weight = FontWeight.Bold, align = TextAlign.Center)
        IconBtn(Icons.Rounded.Add, "More: $label", enabled = value < range.last) { onChange((value + step).coerceIn(range)) }
    }

/** Progress ring. `value` runs from 0 to 1. */
@Composable
fun Ring(size: Dp, value: Float, stroke: Dp = 10.dp, content: @Composable ColumnScope.() -> Unit) = Box(Modifier.size(size), Alignment.Center) {
    Canvas(Modifier.fillMaxSize()) {
        val width = stroke.toPx()
        val at = Offset(width / 2, width / 2)
        val box = Size(this.size.width - width, this.size.height - width)
        drawArc(Palette.Raised, 0f, 360f, false, at, box, style = Stroke(width))
        if (value > 0) rotate(-90f) {
            val colors = Brush.sweepGradient(listOf(Palette.Violet, Palette.Pink, Palette.Blue, Palette.Violet))
            drawArc(colors, 0f, 360f * value.coerceAtMost(1f), false, at, box, style = Stroke(width, cap = StrokeCap.Round))
        }
    }
    Column(horizontalAlignment = Alignment.CenterHorizontally, content = content)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Sheet(title: String, onClose: () -> Unit, content: @Composable ColumnScope.() -> Unit) = ModalBottomSheet(
    onClose, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.Card, // all of it shows above the keyboard
) {
    Column(Modifier.padding(horizontal = 24.dp).imePadding().navigationBarsPadding().padding(bottom = 24.dp), Arrangement.spacedBy(16.dp)) {
        Title(title, size = 20)
        content()
    }
}

@Composable
fun Loading() = Box(Modifier.fillMaxWidth().padding(40.dp).semantics { contentDescription = "Loading" }, Alignment.Center) {
    CircularProgressIndicator(color = Palette.Pink)
}

/** Shown when a page has nothing to display because loading failed. */
@Composable
fun LoadingOr(error: String?, retry: () -> Unit) {
    if (error == null) Loading() else Panel {
        Txt(error)
        Btn("Try again", retry, small = true)
    }
}

@Composable
fun rememberNow(everyMs: Long): Instant {
    val now by produceState(Instant.now(), everyMs) {
        while (true) {
            delay(everyMs)
            value = Instant.now()
        }
    }
    return now
}
