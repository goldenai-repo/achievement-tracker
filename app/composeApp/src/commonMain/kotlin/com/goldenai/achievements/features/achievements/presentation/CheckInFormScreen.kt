package com.goldenai.achievements.features.achievements.presentation

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.goldenai.achievements.core.formatDate
import com.goldenai.achievements.core.model.AchievementType
import com.goldenai.achievements.di.AppGraph
import com.goldenai.achievements.features.api.CatalogPlace
import com.goldenai.achievements.features.catalog.CatalogPickerField
import com.goldenai.achievements.ui.EmojiText
import com.goldenai.achievements.ui.components.BadgePill
import com.goldenai.achievements.ui.components.CategoryIcon
import com.goldenai.achievements.ui.theme.style

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CheckInFormScreen(onDone: () -> Unit) {
    val initialSelection = remember { AppGraph.consumePendingCheckInSelection() }
    val vm: CheckInFormViewModel = viewModel {
        CheckInFormViewModel(AppGraph.achievements, AppGraph.api, initialSelection)
    }
    val user by AppGraph.auth.authState.collectAsState(initial = AppGraph.auth.currentUser)
    var datePickerOpen by remember { mutableStateOf(false) }
    val type = vm.selectedType

    Column(
        Modifier
            .fillMaxSize()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = { if (type != null && initialSelection == null) vm.clearType() else onDone() }) {
                Text("‹ Back")
            }
        }

        if (type == null) {
            Text("What did you unlock?", style = MaterialTheme.typography.headlineMedium)
            Text(
                "Pick a collection, then search its catalog.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            AchievementType.trackable.chunked(2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    row.forEach { item ->
                        TypeTile(item, Modifier.weight(1f)) { vm.chooseType(item) }
                    }
                    if (row.size == 1) Spacer(Modifier.weight(1f))
                }
            }
            return@Column
        }

        SelectedTypeHeader(type, canChange = initialSelection == null, onChange = vm::clearType)

        if (vm.usesPlacePicker) {
            PlacePicker(vm)
        } else {
            GenericPicker(vm, type)
        }

        vm.selectedPlace?.let {
            SelectedPlaceCard(type, it, onPickAgain = vm::clearResult.takeUnless { vm.usesPlacePicker })
        }

        if (vm.selectedPlace != null) {
            OutlinedButton(
                onClick = { datePickerOpen = true },
                modifier = Modifier.fillMaxWidth().height(52.dp),
            ) {
                EmojiText("📅")
                Spacer(Modifier.width(8.dp))
                Text(if (type == AchievementType.WildlifeBird) "Seen on ${formatDate(vm.timestamp)}" else "Visited ${formatDate(vm.timestamp)}")
            }

            OutlinedTextField(
                value = vm.notes,
                onValueChange = { vm.notes = it },
                label = { Text("Note (optional)") },
                placeholder = { Text(notePlaceholder(type)) },
                modifier = Modifier.fillMaxWidth().heightIn(min = 110.dp),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Text),
            )
        }

        vm.error?.let {
            Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }

        if (vm.selectedPlace != null) {
            Button(
                onClick = { vm.submit(onDone) },
                enabled = !vm.saving,
                modifier = Modifier.fillMaxWidth().height(54.dp),
                shape = RoundedCornerShape(16.dp),
            ) { Text(if (vm.saving) "Saving…" else "Unlock ${type.emoji}", style = MaterialTheme.typography.titleMedium) }
            if (user == null) {
                Text(
                    "Saved on this device. Sign in later to back it up.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
        Spacer(Modifier.height(24.dp))
    }

    if (datePickerOpen) {
        val dateState = rememberDatePickerState(initialSelectedDateMillis = vm.timestamp)
        DatePickerDialog(
            onDismissRequest = { datePickerOpen = false },
            confirmButton = {
                TextButton(onClick = {
                    dateState.selectedDateMillis?.let { vm.timestamp = it + 12 * 60 * 60 * 1000 }
                    datePickerOpen = false
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { datePickerOpen = false }) { Text("Cancel") } },
        ) { DatePicker(state = dateState) }
    }
}

private fun notePlaceholder(type: AchievementType): String = when (type) {
    AchievementType.WildlifeBird -> "Where, behaviour, count…"
    AchievementType.CulinaryMichelin -> "Favourite dish, who you were with…"
    AchievementType.CultureMuseum -> "Exhibition, favourite piece…"
    else -> "A memory from this trip"
}

@Composable
private fun TypeTile(type: AchievementType, modifier: Modifier, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = modifier,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
    ) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            CategoryIcon(type, size = 40.dp)
            Spacer(Modifier.width(10.dp))
            Column {
                Text(type.shortLabel, style = MaterialTheme.typography.titleSmall, maxLines = 1)
                Text(
                    type.labelZh,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun SelectedTypeHeader(type: AchievementType, canChange: Boolean, onChange: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        CategoryIcon(type, size = 52.dp)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(type.label, style = MaterialTheme.typography.headlineSmall)
            Text(type.labelZh, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (canChange) TextButton(onClick = onChange) { Text("Change") }
    }
}

/** Country → first-level region flow kept from the geography MVP. */
@Composable
private fun PlacePicker(vm: CheckInFormViewModel) {
    val focus = LocalFocusManager.current
    if (vm.selectedCountry != null) {
        TextButton(onClick = vm::changeCountry) { Text("‹ Change country") }
    }
    CatalogPickerField(
        value = vm.countryQuery,
        label = "Country",
        open = vm.countryDropdownOpen,
        loading = vm.countryLoading,
        places = vm.countries,
        onValueChange = vm::updateCountryQuery,
        onFocus = vm::onCountryFocused,
        onClear = vm::clearCountryQuery,
        onDismiss = vm::dismissDropdowns,
        onSelect = vm::chooseCountry,
    )
    if (vm.selectedCountry != null && vm.countryHasRegions) {
        Text(
            "Pick the state or province you visited.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        CatalogPickerField(
            value = vm.regionQuery,
            label = "State or province",
            open = vm.regionDropdownOpen,
            loading = vm.regionLoading,
            places = vm.regions,
            onValueChange = vm::updateRegionQuery,
            onFocus = vm::onRegionFocused,
            onClear = vm::clearRegionQuery,
            onDismiss = vm::dismissDropdowns,
            onSelect = {
                vm.chooseRegion(it)
                focus.clearFocus()
            },
        )
    }
}

/** Search box plus result cards for birds, restaurants, sites, museums, cities… */
@Composable
private fun GenericPicker(vm: CheckInFormViewModel, type: AchievementType) {
    val focus = LocalFocusManager.current
    if (vm.selectedPlace != null) return
    if (type != AchievementType.WildlifeBird) {
        CatalogPickerField(
            value = vm.countryQuery,
            label = vm.countryFilter?.let { "Country" } ?: "Country (optional)",
            open = vm.countryDropdownOpen,
            loading = vm.countryLoading,
            places = vm.countries,
            onValueChange = vm::updateCountryQuery,
            onFocus = vm::onCountryFocused,
            onClear = vm::clearCountryQuery,
            onDismiss = vm::dismissDropdowns,
            onSelect = vm::chooseCountry,
        )
    }
    OutlinedTextField(
        value = vm.searchQuery,
        onValueChange = vm::updateSearchQuery,
        modifier = Modifier.fillMaxWidth(),
        singleLine = true,
        leadingIcon = { EmojiText("🔍") },
        trailingIcon = {
            if (vm.searchLoading) {
                CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            } else if (vm.searchQuery.isNotEmpty()) {
                IconButton(onClick = { vm.updateSearchQuery("") }) { Text("✕") }
            }
        },
        placeholder = { Text(searchHint(type)) },
        shape = RoundedCornerShape(16.dp),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
    )
    if (!vm.searchLoading && vm.searchResults.isEmpty()) {
        Text(
            if (vm.searchQuery.isBlank()) "Start typing to search." else "No matches. Try another spelling.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    } else if (vm.searchQuery.isBlank() && vm.searchResults.isNotEmpty()) {
        Text(
            when {
                type == AchievementType.WildlifeBird -> "Browse A–Z"
                vm.countryFilter != null -> "Top picks in ${vm.countryFilter?.name}"
                else -> "Popular picks"
            },
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        vm.searchResults.forEach { place ->
            ResultRow(type, place) {
                vm.chooseResult(place)
                focus.clearFocus()
            }
        }
    }
}

private fun searchHint(type: AchievementType): String = when (type) {
    AchievementType.WildlifeBird -> "English, 中文 or scientific name"
    AchievementType.CulinaryMichelin -> "Restaurant, city or cuisine"
    AchievementType.HeritageUnesco, AchievementType.HeritageUnescoTentative -> "Site name or country"
    AchievementType.CultureMuseum -> "Museum or city"
    AchievementType.GeographyCity -> "City name"
    AchievementType.GeographyAdmin2 -> "County, district or prefecture"
    else -> "Search"
}

@Composable
private fun ResultRow(type: AchievementType, place: CatalogPlace, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLowest),
    ) {
        Row(Modifier.padding(horizontal = 14.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            CategoryIcon(type, size = 36.dp)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        place.name,
                        style = MaterialTheme.typography.titleSmall,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f, fill = false),
                    )
                    place.badge?.let {
                        Spacer(Modifier.width(6.dp))
                        BadgePill(it, type.style().accent)
                    }
                }
                val secondary = listOfNotNull(place.localName, place.subtitle).joinToString(" · ")
                if (secondary.isNotBlank()) {
                    Text(
                        secondary,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

@Composable
private fun SelectedPlaceCard(type: AchievementType, place: CatalogPlace, onPickAgain: (() -> Unit)?) {
    val style = type.style()
    Surface(
        shape = RoundedCornerShape(20.dp),
        color = style.soft,
        border = BorderStroke(1.dp, style.accent.copy(alpha = 0.4f)),
    ) {
        Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            CategoryIcon(type, size = 48.dp)
            Spacer(Modifier.width(14.dp))
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("SELECTED", style = MaterialTheme.typography.labelSmall, color = style.accent, fontWeight = FontWeight.Bold)
                Text(place.name, style = MaterialTheme.typography.titleMedium)
                val secondary = listOfNotNull(place.localName, place.subtitle, place.badge).joinToString(" · ")
                if (secondary.isNotBlank()) {
                    Text(secondary, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
    }
    if (onPickAgain != null) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
            TextButton(onClick = onPickAgain, contentPadding = PaddingValues(horizontal = 8.dp)) {
                Text("Pick something else")
            }
        }
    }
}
