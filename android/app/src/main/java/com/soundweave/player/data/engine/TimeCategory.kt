package com.soundweave.player.data.engine

fun timeCategory(hour: Int): String = when (hour) {
    in 5..8 -> "early_morning"
    in 9..11 -> "morning"
    in 12..16 -> "afternoon"
    in 17..20 -> "evening"
    in 21..23 -> "late_night"
    else -> "night"
}
