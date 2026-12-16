package com.goldenai.achievements.ui.theme

import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import com.goldenai.achievements.core.model.AchievementType

/** Accent colors per category; each pair renders as a diagonal gradient. */
data class CategoryStyle(val start: Color, val end: Color) {
    val accent: Color get() = start
    val gradient: Brush get() = Brush.linearGradient(listOf(start, end))
    val soft: Color get() = start.copy(alpha = 0.14f)
}

private val Fallback = CategoryStyle(Color(0xFF16324F), Color(0xFF2E5A88))

fun AchievementType?.style(): CategoryStyle = when (this) {
    AchievementType.GeographyCountry -> CategoryStyle(Color(0xFF0E8C7E), Color(0xFF34B5A0))
    AchievementType.GeographyState -> CategoryStyle(Color(0xFF1F7A8C), Color(0xFF3FA7B8))
    AchievementType.GeographyAdmin2 -> CategoryStyle(Color(0xFF2F6E9E), Color(0xFF5594C7))
    AchievementType.GeographyCity -> CategoryStyle(Color(0xFF3A4FA0), Color(0xFF6577D1))
    AchievementType.WildlifeBird -> CategoryStyle(Color(0xFF2E8B3E), Color(0xFF7BC251))
    AchievementType.CulinaryMichelin -> CategoryStyle(Color(0xFFC1272D), Color(0xFFE85D4A))
    AchievementType.HeritageUnesco -> CategoryStyle(Color(0xFFB07415), Color(0xFFE0A526))
    AchievementType.HeritageUnescoTentative -> CategoryStyle(Color(0xFF8A5A2B), Color(0xFFBF8A50))
    AchievementType.CultureMuseum -> CategoryStyle(Color(0xFF6A3FB5), Color(0xFF9B6FE0))
    else -> Fallback
}

/** Hero gradient used on the dashboard header. */
val HeroGradient: Brush = Brush.linearGradient(
    listOf(Color(0xFF0F2740), Color(0xFF16324F), Color(0xFF1E4A6E)),
)

val HeroGold = Color(0xFFF2C14E)
