package com.goldenai.achievements.core.model

/**
 * Registry of the achievement types supported by the product. The [key] is the
 * canonical value stored in the local database and exchanged with the API.
 * [kind] is the server catalog kind that unlocks this type (`/v1/catalog?kind=`).
 */
enum class AchievementType(
    val key: String,
    val kind: String?,
    val group: AchievementGroupKey,
    val label: String,
    val shortLabel: String,
    val labelZh: String,
    val emoji: String,
    val visibleInMvp: Boolean = true,
) {
    GeographyCountry("geography.country", "country", AchievementGroupKey.Geography,
        "Countries & regions", "Countries", "国家与地区", "🌍"),
    GeographyState("geography.state", "admin1", AchievementGroupKey.Geography,
        "States & provinces", "Provinces", "省 / 州", "🗺️"),
    GeographyAdmin2("geography.admin2", "admin2", AchievementGroupKey.Geography,
        "Counties & districts", "Counties", "市县 / 区", "🏘️"),
    GeographyCity("geography.city", "city", AchievementGroupKey.Geography,
        "Cities", "Cities", "城市", "🏙️"),
    WildlifeBird("wildlife.bird", "bird", AchievementGroupKey.Wildlife,
        "Birds", "Birds", "鸟种", "🐦"),
    CulinaryMichelin("culinary.michelin", "michelin", AchievementGroupKey.Culinary,
        "Michelin stars", "Michelin", "米其林星级餐厅", "⭐"),
    HeritageUnesco("heritage.unesco", "unesco", AchievementGroupKey.Heritage,
        "World Heritage", "UNESCO", "世界遗产", "🏛️"),
    HeritageUnescoTentative("heritage.unesco_tentative", "unesco_tentative", AchievementGroupKey.Heritage,
        "UNESCO Tentative List", "Tentative", "世界遗产预备名录", "📜"),
    CultureMuseum("culture.museum", "museum", AchievementGroupKey.Culture,
        "Museums", "Museums", "博物馆", "🖼️"),

    // Kept for data compatibility; there is no catalog for these yet.
    WildlifeAnimal("wildlife.animal", null, AchievementGroupKey.Wildlife,
        "Animal species observed", "Animals", "动物", "🦁", visibleInMvp = false),
    WildlifePlant("wildlife.plant", null, AchievementGroupKey.Wildlife,
        "Wild plant species observed", "Plants", "植物", "🌿", visibleInMvp = false),
    EntertainmentMovie("entertainment.movie", null, AchievementGroupKey.Entertainment,
        "Movies watched", "Movies", "电影", "🎬", visibleInMvp = false);

    /** True when a check-in on this type also places the user in a country. */
    val isGeography: Boolean get() = group == AchievementGroupKey.Geography

    companion object {
        fun fromKey(key: String): AchievementType? = entries.firstOrNull { it.key == key }

        fun fromKind(kind: String): AchievementType? = entries.firstOrNull { it.kind == kind }

        /** Types that can be checked in from the catalog, in display order. */
        val trackable: List<AchievementType> get() = entries.filter { it.visibleInMvp && it.kind != null }
    }
}

/** Top-level groups used by filters and the home dashboard. */
enum class AchievementGroupKey(val key: String, val label: String, val emoji: String) {
    Geography("geography", "Places", "🌍"),
    Wildlife("wildlife", "Birds", "🐦"),
    Culinary("culinary", "Michelin", "⭐"),
    Heritage("heritage", "UNESCO", "🏛️"),
    Culture("culture", "Museums", "🖼️"),
    Entertainment("entertainment", "Movies", "🎬");

    companion object {
        fun fromKey(key: String): AchievementGroupKey? = entries.firstOrNull { it.key == key }
    }
}
