package com.soundweave.player.data.engine

import com.soundweave.player.data.db.entity.TrackFeatures
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

private val CAMELOT_COMPATIBLE: Map<String, Set<String>> = buildMap {
    for (num in 1..12) {
        for (letter in listOf("A", "B")) {
            val key = "$num$letter"
            val prev = if (num == 1) 12 else num - 1
            val next = if (num == 12) 1 else num + 1
            val other = if (letter == "A") "B" else "A"
            put(key, setOf(key, "$prev$letter", "$next$letter", "$num$other"))
        }
    }
}

fun keyScore(camelotA: String?, camelotB: String?): Double {
    if (camelotA.isNullOrEmpty() || camelotB.isNullOrEmpty() ||
        camelotA == "?" || camelotB == "?") return 0.5
    if (camelotB in (CAMELOT_COMPATIBLE[camelotA] ?: emptySet())) return 1.0
    val numA = camelotA.dropLast(1).toIntOrNull() ?: return 0.5
    val numB = camelotB.dropLast(1).toIntOrNull() ?: return 0.5
    val dist = min(abs(numA - numB), 12 - abs(numA - numB))
    return max(0.0, 1.0 - dist * 0.15)
}

fun bpmScore(bpmA: Double?, bpmB: Double?): Double {
    if (bpmA == null || bpmB == null || bpmA <= 0 || bpmB <= 0) return 0.5
    val delta = abs(bpmA - bpmB)
    val halfDelta = abs(bpmA - bpmB * 2)
    val doubleDelta = abs(bpmA - bpmB / 2)
    val bestDelta = min(delta, min(halfDelta, doubleDelta))
    return when {
        bestDelta <= 3 -> 1.0
        bestDelta <= 8 -> 0.85
        bestDelta <= 15 -> 0.6
        else -> max(0.0, 1.0 - bestDelta * 0.02)
    }
}

fun energyScore(energyA: Double?, energyB: Double?, targetSlope: Double = 0.0): Double {
    if (energyA == null || energyB == null) return 0.5
    val actualSlope = energyB - energyA
    val diff = abs(actualSlope - targetSlope)
    return max(0.0, 1.0 - diff * 2.0)
}

fun valenceScore(valenceA: Double?, valenceB: Double?): Double {
    if (valenceA == null || valenceB == null) return 0.5
    val diff = abs(valenceA - valenceB)
    return when {
        diff <= 0.15 -> 1.0
        diff <= 0.3 -> 0.7
        else -> max(0.0, 1.0 - diff)
    }
}

data class TransitionResult(val total: Double, val scores: Map<String, Double>)

fun transitionScore(
    trackA: TrackFeatures,
    trackB: TrackFeatures,
    energyTargetSlope: Double = 0.0,
): TransitionResult {
    val scores = mapOf(
        "key" to keyScore(trackA.camelot, trackB.camelot),
        "bpm" to bpmScore(trackA.effectiveBpm, trackB.effectiveBpm),
        "energy" to energyScore(trackA.energy, trackB.energy, energyTargetSlope),
        "valence" to valenceScore(trackA.valence, trackB.valence),
    )
    val weights = mapOf("key" to 0.35, "bpm" to 0.30, "energy" to 0.20, "valence" to 0.15)
    val total = scores.entries.sumOf { (k, v) -> v * (weights[k] ?: 0.0) }
    return TransitionResult(total, scores)
}
