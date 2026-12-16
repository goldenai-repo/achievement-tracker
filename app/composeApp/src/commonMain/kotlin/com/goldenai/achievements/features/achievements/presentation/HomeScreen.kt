package com.goldenai.achievements.features.achievements.presentation

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.goldenai.achievements.core.model.AchievementType
import com.goldenai.achievements.di.AppGraph
import com.goldenai.achievements.ui.EmojiText
import com.goldenai.achievements.ui.components.AchievementRow
import com.goldenai.achievements.ui.components.CategoryIcon
import com.goldenai.achievements.ui.components.SectionHeader
import com.goldenai.achievements.ui.components.SlimProgress
import com.goldenai.achievements.ui.theme.HeroGold
import com.goldenai.achievements.ui.theme.HeroGradient
import com.goldenai.achievements.ui.theme.style

@Composable
fun HomeScreen(
    onBackupClick: () -> Unit,
    onOpenLog: () -> Unit,
    onCategoryClick: (String) -> Unit,
) {
    val vm: HomeViewModel = viewModel { HomeViewModel(AppGraph.achievements) }
    val uniqueCounts by vm.uniqueCounts.collectAsState()
    val categories by vm.categories.collectAsState()
    val recent by vm.recent.collectAsState()
    val summary by vm.summary.collectAsState()
    val localCheckins by vm.checkinCount.collectAsState()
    val localCountries by vm.countryCount.collectAsState()
    val user by AppGraph.auth.authState.collectAsState(initial = AppGraph.auth.currentUser)
    val totals = categories.associate { it.typeKey to it.total }

    val unlocked = uniqueCounts.values.sum()
    val countries = maxOf(localCountries, (summary?.countryCount ?: 0).toLong())
    val checkins = maxOf(localCheckins, (summary?.checkinCount ?: 0).toLong())

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, top = 12.dp, end = 16.dp, bottom = 112.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            HeroCard(
                unlocked = unlocked,
                countries = countries,
                checkins = checkins,
                categoriesStarted = AchievementType.trackable.count { (uniqueCounts[it.key] ?: 0L) > 0 },
                onOpenLog = onOpenLog,
            )
        }

        if (AppGraph.cloudAvailable && user == null) {
            item {
                Card(
                    onClick = onBackupClick,
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer),
                ) {
                    Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                        EmojiText("☁️", style = MaterialTheme.typography.titleLarge)
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text("You're in guest mode", style = MaterialTheme.typography.titleSmall)
                            Text(
                                "Achievements stay on this device. Sign in to back them up and join rankings.",
                                style = MaterialTheme.typography.bodySmall,
                            )
                        }
                    }
                }
            }
        }

        item { SectionHeader("Collections", modifier = Modifier.padding(top = 4.dp)) }

        items(AchievementType.trackable.chunked(2)) { rowTypes ->
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                rowTypes.forEach { type ->
                    CollectionCard(
                        type = type,
                        count = uniqueCounts[type.key] ?: 0L,
                        total = totals[type.key],
                        onClick = { onCategoryClick(type.key) },
                        modifier = Modifier.weight(1f),
                    )
                }
                if (rowTypes.size == 1) Spacer(Modifier.weight(1f))
            }
        }

        item {
            SectionHeader(
                "Recent",
                modifier = Modifier.padding(top = 8.dp),
                actionLabel = if (recent.isNotEmpty()) "See all" else null,
                onAction = onOpenLog,
            )
        }
        if (recent.isNotEmpty()) {
            items(recent, key = { it.id }) { achievement -> AchievementRow(achievement) }
        } else {
            item { EmptyState() }
        }
    }
}

@Composable
private fun HeroCard(
    unlocked: Long,
    countries: Long,
    checkins: Long,
    categoriesStarted: Int,
    onOpenLog: () -> Unit,
) {
    Card(
        onClick = onOpenLog,
        shape = RoundedCornerShape(28.dp),
        colors = CardDefaults.cardColors(containerColor = Color.Transparent),
    ) {
        Box(
            Modifier
                .fillMaxWidth()
                .background(HeroGradient)
                .padding(20.dp),
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            "MY ATLAS",
                            style = MaterialTheme.typography.labelMedium,
                            color = HeroGold,
                            fontWeight = FontWeight.Bold,
                        )
                        Text(
                            "$unlocked",
                            style = MaterialTheme.typography.displaySmall,
                            color = Color.White,
                        )
                        Text(
                            if (unlocked == 1L) "achievement unlocked" else "achievements unlocked",
                            style = MaterialTheme.typography.bodyMedium,
                            color = Color.White.copy(alpha = 0.75f),
                        )
                    }
                    EmojiText("🧭", style = MaterialTheme.typography.displaySmall)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    HeroStat("$countries", "countries", Modifier.weight(1f))
                    HeroStat("$categoriesStarted/${AchievementType.trackable.size}", "collections", Modifier.weight(1f))
                    HeroStat("$checkins", "check-ins", Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun HeroStat(value: String, label: String, modifier: Modifier = Modifier) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        color = Color.White.copy(alpha = 0.10f),
    ) {
        Column(Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
            Text(value, style = MaterialTheme.typography.titleLarge, color = Color.White)
            Text(label, style = MaterialTheme.typography.labelSmall, color = Color.White.copy(alpha = 0.7f))
        }
    }
}

@Composable
private fun CollectionCard(
    type: AchievementType,
    count: Long,
    total: Int?,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val style = type.style()
    Card(
        onClick = onClick,
        modifier = modifier,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp),
    ) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CategoryIcon(type, size = 34.dp)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        type.shortLabel,
                        style = MaterialTheme.typography.titleSmall,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        type.labelZh,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            Row(verticalAlignment = Alignment.Bottom) {
                Text("$count", style = MaterialTheme.typography.titleLarge, color = style.accent)
                if (total != null && total > 0) {
                    Text(
                        " / ${formatThousands(total)}",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(bottom = 3.dp).weight(1f),
                    )
                    if (count > 0) {
                        Text(
                            percentLabel(count, total),
                            style = MaterialTheme.typography.labelSmall,
                            color = style.accent,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(bottom = 3.dp),
                        )
                    }
                }
            }
            SlimProgress(
                fraction = if (total != null && total > 0) count.toFloat() / total else 0f,
                color = style.accent,
                height = 5.dp,
            )
        }
    }
}

@Composable
private fun EmptyState() {
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
    ) {
        Column(
            Modifier.fillMaxWidth().padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            EmojiText("🗺️", style = MaterialTheme.typography.displaySmall)
            Text("Your atlas is empty", style = MaterialTheme.typography.titleMedium)
            Text(
                "Tap + to log a place, a bird, a starred meal or a heritage site.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

internal fun formatThousands(value: Int): String =
    value.toString().reversed().chunked(3).joinToString(",").reversed()

internal fun percentLabel(count: Long, total: Int): String {
    val tenths = (count * 1000 / total).toInt()
    return when {
        tenths >= 10 -> "${tenths / 10}%"
        tenths > 0 -> "0.${tenths}%"
        else -> "<0.1%"
    }
}
