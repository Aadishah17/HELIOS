package dev.helios.walk.ui

import androidx.annotation.FontRes
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.*
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.helios.walk.R
import dev.helios.walk.domain.Exposure
import dev.helios.walk.domain.Preference

val Ink = Color.Black
val Panel = Color(0xFF080A0D)
val Raised = Color(0xFF14181E)
val Elevated = Color(0xFF1C222A)
val Edge = Color(0xFF2D343F)
val ControlOutline = Color(0xFF667588)
val Muted = Color(0xFFABB6C6)
val White = Color(0xFFF8FAFC)
val Gold = Color(0xFFFFB547)
val Dawn = Color(0xFFFFD580)
val Blue = Color(0xFF78A3FF)
val Cyan = Color(0xFF53D8FF)
val Mint = Color(0xFF34D399)
val Coral = Color(0xFFFF8462)
val Warning = Color(0xFFFFA798)

fun Preference.color() = when (this) {
    Preference.Fastest -> Blue
    Preference.Sunniest -> Gold
    Preference.Shaded -> Cyan
    Preference.Balanced -> Mint
}

fun Exposure.color() = when (this) {
    Exposure.Sun -> Gold
    Exposure.Shade -> Blue
    Exposure.Unknown -> Muted
    Exposure.Night -> Color(0xFFA9A0F8)
}

private fun variable(@FontRes id: Int) = FontFamily(
    Font(id, FontWeight.Normal, variationSettings = FontVariation.Settings(FontVariation.weight(400))),
    Font(id, FontWeight.Medium, variationSettings = FontVariation.Settings(FontVariation.weight(500))),
    Font(id, FontWeight.SemiBold, variationSettings = FontVariation.Settings(FontVariation.weight(600))),
    Font(id, FontWeight.Bold, variationSettings = FontVariation.Settings(FontVariation.weight(700))),
)
val Heading = variable(R.font.spacegrotesk)
val Body = variable(R.font.inter)
val Measure = variable(R.font.jetbrainsmono)

private val type = Typography(
    headlineMedium = TextStyle(fontFamily = Heading, fontSize = 28.sp, lineHeight = 34.sp, fontWeight = FontWeight.Bold),
    headlineSmall = TextStyle(fontFamily = Heading, fontSize = 23.sp, lineHeight = 29.sp, fontWeight = FontWeight.Bold),
    titleLarge = TextStyle(fontFamily = Heading, fontSize = 20.sp, lineHeight = 26.sp, fontWeight = FontWeight.Bold),
    titleMedium = TextStyle(fontFamily = Body, fontSize = 16.sp, lineHeight = 22.sp, fontWeight = FontWeight.SemiBold),
    titleSmall = TextStyle(fontFamily = Body, fontSize = 14.sp, lineHeight = 19.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontFamily = Body, fontSize = 16.sp, lineHeight = 24.sp),
    bodyMedium = TextStyle(fontFamily = Body, fontSize = 14.sp, lineHeight = 21.sp),
    bodySmall = TextStyle(fontFamily = Body, fontSize = 12.sp, lineHeight = 17.sp),
    labelLarge = TextStyle(fontFamily = Body, fontSize = 15.sp, lineHeight = 20.sp, fontWeight = FontWeight.SemiBold),
    labelMedium = TextStyle(fontFamily = Body, fontSize = 13.sp, lineHeight = 18.sp, fontWeight = FontWeight.Medium),
    labelSmall = TextStyle(fontFamily = Body, fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium),
)

private val colors = darkColorScheme(
    primary = Gold, onPrimary = Ink, primaryContainer = Color(0xFF36240E), onPrimaryContainer = Dawn,
    secondary = Blue, onSecondary = Ink, secondaryContainer = Color(0xFF192C49), onSecondaryContainer = White,
    tertiary = Mint, onTertiary = Ink, background = Ink, onBackground = White, surface = Panel,
    onSurface = White, surfaceVariant = Raised, onSurfaceVariant = Muted,
    surfaceContainerLowest = Ink, surfaceContainerLow = Panel, surfaceContainer = Raised,
    surfaceContainerHigh = Elevated, surfaceContainerHighest = Elevated,
    outline = Muted, outlineVariant = ControlOutline, error = Warning,
)

@Composable
fun HeliosTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colors, typography = type, content = content)
}

enum class Glyph(val path: String) {
    Search("M10 3A7 7 0 1 1 9.99 3M15 15L21 21"),
    Explore("M12 2A10 10 0 1 1 11.99 2 M16 8L13.8 13.8L8 16L10.2 10.2Z"),
    Route("M5 4A3 3 0 1 1 4.99 4 M19 14A3 3 0 1 1 18.99 14 M8 7H18Q22 7 22 10Q22 13 18 13H6Q2 13 2 16Q2 19 6 19H15"),
    Lens("M3 7V4Q3 3 4 3H8M16 3H20Q21 3 21 4V8M21 16V20Q21 21 20 21H16M8 21H4Q3 21 3 20V16M12 7A5 5 0 1 1 11.99 7"),
    Thermal("M3 16C5 14 5 12 3 10C1 8 1 6 3 4M11 20C15 16 15 14 11 10C9 8 9 6 11 4M19 20C22 17 22 14 19 11C17 9 17 6 19 4"),
    Share("M18 2A3 3 0 1 1 17.99 2M5 9A3 3 0 1 1 4.99 9M18 16A3 3 0 1 1 17.99 16M8 11L15 6M8 13L15 18"),
    Qr("M3 3H9V9H3ZM15 3H21V9H15ZM3 15H9V21H3ZM14 14H17V17H21M14 21V19M21 14V13M20 21H19"),
    Menu("M5 11A1 1 0 1 1 4.99 11M12 11A1 1 0 1 1 11.99 11M19 11A1 1 0 1 1 18.99 11"),
    Pin("M12 22Q3 13 4 9A8 8 0 1 1 20 9Q20 14 12 22ZM12 6A3 3 0 1 1 11.99 6"),
    Location("M12 4A8 8 0 1 1 11.99 4M12 9A3 3 0 1 1 11.99 9M12 1V4M23 12H20M12 23V20M1 12H4"),
    Close("M5 5L19 19M5 19L19 5"),
    Plus("M4 12H20M12 4V20"),
    Minus("M4 12H20"),
    Back("M15 5L8 12L15 19"),
    Next("M9 5L16 12L9 19"),
    Swap("M7 3V21M3 7L7 3L11 7M17 21V3M13 17L17 21L21 17"),
    Rotate("M4 4V10H10M4 10A8 8 0 1 1 6 18"),
    Camera("M3 7H7L9 4H15L17 7H21Q22 7 22 8V19Q22 20 21 20H3Q2 20 2 19V8Q2 7 3 7ZM12 9A4 4 0 1 1 11.99 9"),
    Gallery("M4 3H20Q21 3 21 4V20Q21 21 20 21H4Q3 21 3 20V4Q3 3 4 3ZM4 17L10 11L15 16L18 13L21 16M16 6A2 2 0 1 1 15.99 6"),
    Sun("M12 7A5 5 0 1 1 11.99 7 M12 1V3M12 21V23M1 12H3M21 12H23M4 4L6 6M18 18L20 20M4 20L6 18M18 6L20 4"),
    Layers("M12 2L22 8L12 14L2 8ZM2 12L12 18L22 12M2 16L12 22L22 16"),
    Copy("M9 9H21V21H9ZM15 6V3H3V15H6"),
    Clock("M12 2A10 10 0 1 1 11.99 2M12 6V12L16 14"),
    Calendar("M3 5H21V21H3ZM7 3V7M17 3V7M3 10H21M8 15H12"),
    Check("M3 13L9 19L21 6"),
    Crosshair("M12 1V7M12 17V23M1 12H7M17 12H23M12 5A7 7 0 1 1 11.99 5"),
}

@Composable
fun Mark(glyph: Glyph, modifier: Modifier = Modifier, color: Color = LocalContentColor.current) {
    val path = remember(glyph) { PathParser().parsePathString(glyph.path).toPath() }
    Canvas(modifier.size(22.dp)) {
        scale(size.minDimension / 24f, pivot = androidx.compose.ui.geometry.Offset.Zero) {
            drawPath(path, color, style = Stroke(1.9f, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
    }
}

@Composable
fun Tool(glyph: Glyph, name: String, modifier: Modifier = Modifier, color: Color = White, onClick: () -> Unit) {
    IconButton(onClick, modifier.size(48.dp).semantics { contentDescription = name }) { Mark(glyph, color = color) }
}

@Composable
fun Primary(
    label: String,
    glyph: Glyph? = null,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    Button(
        onClick = onClick, enabled = enabled,
        modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
        shape = RoundedCornerShape(15.dp),
    ) {
        if (glyph != null) {
            Mark(glyph)
            Spacer(Modifier.width(10.dp))
        }
        Text(label)
    }
}

@Composable
fun Section(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 14.dp), Arrangement.spacedBy(10.dp), content = content)
}

@Composable
fun Heading(label: String) = Text(label, style = type.headlineSmall)

@Composable
fun Note(label: String, modifier: Modifier = Modifier) = Note(label, Muted, modifier)

@Composable
fun Note(label: String, color: Color, modifier: Modifier = Modifier) =
    Text(label, modifier, color, style = type.bodyMedium)

@Composable
fun Tiny(label: String, modifier: Modifier = Modifier) = Tiny(label, Muted, modifier)

@Composable
fun Tiny(label: String, color: Color, modifier: Modifier = Modifier) =
    Text(label, modifier, color, style = type.bodySmall)

@Composable
fun LineItem(label: String, value: String, color: Color = White) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
        Note(label, modifier = Modifier.weight(1f))
        Text(value, Modifier.weight(1f, fill = false), color, style = type.labelMedium, fontFamily = Measure)
    }
}

@Composable
fun Choice(text: String, chosen: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    FilterChip(
        chosen, onClick, label = { Text(text, style = type.labelMedium, textAlign = TextAlign.Center) },
        modifier = modifier.heightIn(min = 48.dp),
        colors = FilterChipDefaults.filterChipColors(
            selectedContainerColor = MaterialTheme.colorScheme.primaryContainer, selectedLabelColor = Dawn, labelColor = White,
        ),
        border = FilterChipDefaults.filterChipBorder(true, chosen, borderColor = ControlOutline, selectedBorderColor = Gold),
        shape = RoundedCornerShape(12.dp),
    )
}

@Composable
fun SwitchRow(label: String, checked: Boolean, onChecked: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(checked, role = Role.Switch, onValueChange = onChecked),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(label, Modifier.weight(1f), style = type.bodyMedium)
        Switch(checked, null)
    }
}

@Composable
fun Field(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    type: KeyboardType = KeyboardType.Decimal,
    onChange: (String) -> Unit,
) {
    OutlinedTextField(
        value, { if (it.length <= 30) onChange(it) }, modifier,
        label = { Text(label, style = MaterialTheme.typography.labelMedium) },
        keyboardOptions = KeyboardOptions(keyboardType = type),
        singleLine = true, shape = RoundedCornerShape(12.dp),
    )
}

@Composable
fun Dot(color: Color) = Spacer(Modifier.clip(CircleShape).background(color).size(8.dp))
