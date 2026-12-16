package com.goldenai.achievements

import com.goldenai.achievements.core.model.AchievementType
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class AchievementTypeTest {

    @Test
    fun `every trackable type maps to a unique server catalog kind`() {
        val kinds = AchievementType.trackable.map { it.kind }
        assertEquals(
            listOf("country", "admin1", "admin2", "city", "bird", "michelin", "unesco", "unesco_tentative", "museum"),
            kinds,
        )
        assertEquals(kinds.size, kinds.toSet().size)
    }

    @Test
    fun `fromKey resolves canonical keys`() {
        assertEquals(AchievementType.GeographyCountry, AchievementType.fromKey("geography.country"))
        assertEquals(AchievementType.HeritageUnesco, AchievementType.fromKey("heritage.unesco"))
        assertEquals(AchievementType.CulinaryMichelin, AchievementType.fromKey("culinary.michelin"))
        assertEquals(AchievementType.WildlifeBird, AchievementType.fromKey("wildlife.bird"))
    }

    @Test
    fun `fromKind resolves catalog kinds`() {
        assertEquals(AchievementType.GeographyState, AchievementType.fromKind("admin1"))
        assertEquals(AchievementType.HeritageUnescoTentative, AchievementType.fromKind("unesco_tentative"))
        assertNull(AchievementType.fromKind("planet"))
    }

    @Test
    fun `fromKey returns null for unknown keys`() {
        assertNull(AchievementType.fromKey("geography.planet"))
        assertNull(AchievementType.fromKey(""))
    }

    @Test
    fun `keys are unique and hidden types have no catalog`() {
        val keys = AchievementType.entries.map { it.key }
        assertEquals(keys.size, keys.toSet().size)
        assertTrue(AchievementType.entries.filter { !it.visibleInMvp }.all { it.kind == null })
    }
}
