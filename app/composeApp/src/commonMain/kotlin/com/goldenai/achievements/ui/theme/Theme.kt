package com.goldenai.achievements.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldenai.achievements.ui.EnsurePlatformEmojiFontFallback

// "Field atlas": deep ink navy, a warm passport-gold accent and paper surfaces.
private val Ink = Color(0xFF16324F)
private val Gold = Color(0xFFE0A526)

private val LightColors = lightColorScheme(
    primary = Ink,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFD6E4F5),
    onPrimaryContainer = Color(0xFF0A1C2F),
    secondary = Color(0xFF9A6B00),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFFFE7B3),
    onSecondaryContainer = Color(0xFF2E2000),
    tertiary = Color(0xFF0E8C7E),
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFC9F1EA),
    onTertiaryContainer = Color(0xFF00201C),
    background = Color(0xFFF6F4EF),
    onBackground = Color(0xFF1A1C20),
    surface = Color(0xFFF6F4EF),
    onSurface = Color(0xFF1A1C20),
    surfaceVariant = Color(0xFFE6E3DB),
    onSurfaceVariant = Color(0xFF5A5D66),
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color(0xFFFCFBF8),
    surfaceContainer = Color(0xFFF0EEE8),
    surfaceContainerHigh = Color(0xFFEAE7E0),
    surfaceContainerHighest = Color(0xFFE3E0D8),
    outline = Color(0xFF8D9099),
    outlineVariant = Color(0xFFD3D0C8),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFFA8C8F0),
    onPrimary = Color(0xFF0B2540),
    primaryContainer = Color(0xFF213F60),
    onPrimaryContainer = Color(0xFFD6E4F5),
    secondary = Gold,
    onSecondary = Color(0xFF2E2000),
    secondaryContainer = Color(0xFF4F3A00),
    onSecondaryContainer = Color(0xFFFFE7B3),
    tertiary = Color(0xFF6FD8C8),
    onTertiary = Color(0xFF003731),
    tertiaryContainer = Color(0xFF005048),
    onTertiaryContainer = Color(0xFFC9F1EA),
    background = Color(0xFF0F1216),
    onBackground = Color(0xFFE3E2DF),
    surface = Color(0xFF0F1216),
    onSurface = Color(0xFFE3E2DF),
    surfaceVariant = Color(0xFF2A2E35),
    onSurfaceVariant = Color(0xFFB9BCC4),
    surfaceContainerLowest = Color(0xFF0A0D10),
    surfaceContainerLow = Color(0xFF15191E),
    surfaceContainer = Color(0xFF1A1E24),
    surfaceContainerHigh = Color(0xFF22272E),
    surfaceContainerHighest = Color(0xFF2B3038),
    outline = Color(0xFF8A8E97),
    outlineVariant = Color(0xFF3A3F47),
)

private val AppShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp),
    small = RoundedCornerShape(12.dp),
    medium = RoundedCornerShape(18.dp),
    large = RoundedCornerShape(24.dp),
    extraLarge = RoundedCornerShape(32.dp),
)

private fun appTypography(): Typography {
    val base = Typography()
    return base.copy(
        displaySmall = base.displaySmall.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp),
        headlineLarge = base.headlineLarge.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.5).sp),
        headlineMedium = base.headlineMedium.copy(fontWeight = FontWeight.Bold, letterSpacing = (-0.25).sp),
        headlineSmall = base.headlineSmall.copy(fontWeight = FontWeight.SemiBold),
        titleLarge = base.titleLarge.copy(fontWeight = FontWeight.SemiBold),
        titleMedium = base.titleMedium.copy(fontWeight = FontWeight.SemiBold),
        titleSmall = base.titleSmall.copy(fontWeight = FontWeight.SemiBold),
        labelLarge = base.labelLarge.copy(fontWeight = FontWeight.SemiBold),
    )
}

@Composable
fun AppTheme(content: @Composable () -> Unit) {
    // iOS: register Apple Color Emoji with Skia so emoji in Text (and mixed
    // emoji+Latin labels) do not render as □. Android no-op.
    EnsurePlatformEmojiFontFallback()
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) DarkColors else LightColors,
        shapes = AppShapes,
        typography = appTypography(),
        content = content,
    )
}
