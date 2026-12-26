package com.soundweave.player.data.engine

import com.soundweave.player.data.db.dao.EngineDao
import com.soundweave.player.data.db.entity.ModelState
import com.soundweave.player.data.db.entity.TrackFeatures
import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min

val FEATURE_COLS = listOf(
    "danceability", "energy", "loudness", "speechiness",
    "acousticness", "instrumentalness", "liveness", "valence",
    "tempo", "popularity",
)

private val SIGNAL_WEIGHTS = mapOf(
    "skip_early" to -1.0,
    "skip_late" to -0.3,
    "full_play" to 0.2,
    "like" to 1.0,
    "replay" to 1.5,
)

private const val LEARNING_RATE = 0.05

class PreferenceModel(private val dao: EngineDao) {

    private val n = FEATURE_COLS.size
    private var weights = DoubleArray(n)
    private var sigma = DoubleArray(n) { 1.0 }
    private var means = DoubleArray(n)
    private var stds = DoubleArray(n) { 1.0 }
    var interactionCount = 0
        private set

    private val rng = java.util.Random()

    suspend fun loadState() {
        val row = dao.getModelState("preference_model") ?: return
        val state = JSONObject(row.value)
        weights = state.getJSONArray("weights").toDoubleArray()
        means = state.getJSONArray("means").toDoubleArray()
        stds = state.getJSONArray("stds").toDoubleArray()
        interactionCount = state.optInt("interaction_count", 0)
        if (state.has("sigma")) {
            sigma = state.getJSONArray("sigma").toDoubleArray()
        } else {
            sigma = DoubleArray(n) { max(0.5, 1.0 - interactionCount * 0.01) }
        }
    }

    suspend fun saveState() {
        val state = JSONObject().apply {
            put("weights", JSONArray(weights.toList()))
            put("sigma", JSONArray(sigma.toList()))
            put("means", JSONArray(means.toList()))
            put("stds", JSONArray(stds.toList()))
            put("interaction_count", interactionCount)
        }
        dao.saveModelState(ModelState("preference_model", state.toString()))
    }

    private fun featureVector(features: TrackFeatures): DoubleArray = doubleArrayOf(
        features.danceability ?: 0.0,
        features.energy ?: 0.0,
        features.loudness ?: 0.0,
        features.speechiness ?: 0.0,
        features.acousticness ?: 0.0,
        features.instrumentalness ?: 0.0,
        features.liveness ?: 0.0,
        features.valence ?: 0.0,
        features.tempo ?: 0.0,
        (features.popularity ?: 0).toDouble(),
    )

    private fun normalize(features: TrackFeatures): DoubleArray {
        val raw = featureVector(features)
        return DoubleArray(n) { i ->
            if (stds[i] < 1e-6) 0.0 else (raw[i] - means[i]) / stds[i]
        }
    }

    private fun sigmoid(x: Double): Double = 1.0 / (1.0 + exp(-x.coerceIn(-500.0, 500.0)))

    fun scoreTrack(features: TrackFeatures): Double {
        val normed = normalize(features)
        val raw = dotProduct(weights, normed)
        return sigmoid(raw)
    }

    fun sampleScore(features: TrackFeatures): Double {
        val normed = normalize(features)
        val sampledWeights = DoubleArray(n) { i ->
            weights[i] + rng.nextGaussian() * sigma[i]
        }
        val raw = dotProduct(sampledWeights, normed)
        return sigmoid(raw)
    }

    fun explainScore(features: TrackFeatures): Map<String, Map<String, Double>> {
        val normed = normalize(features)
        val raw = featureVector(features)
        return FEATURE_COLS.withIndex().associate { (i, col) ->
            col to mapOf(
                "weight" to round4(weights[i]),
                "uncertainty" to round4(sigma[i]),
                "value" to round4(raw[i]),
                "normalized" to round4(normed[i]),
                "contribution" to round4(weights[i] * normed[i]),
            )
        }
    }

    suspend fun update(features: TrackFeatures, eventType: String) {
        val signal = SIGNAL_WEIGHTS[eventType] ?: return
        val normed = normalize(features)
        for (i in 0 until n) {
            weights[i] += LEARNING_RATE * signal * normed[i]
            val magnitude = abs(normed[i])
            val decay = (1.0 - 0.02 * magnitude).coerceIn(0.3, 1.0)
            sigma[i] *= decay
        }
        interactionCount++
        saveState()
    }

    fun weightSummary(): List<Map<String, Any>> {
        val ranked = FEATURE_COLS.indices
            .sortedByDescending { abs(weights[it]) }
        return ranked.map { i ->
            mapOf(
                "feature" to FEATURE_COLS[i],
                "weight" to round4(weights[i]),
                "uncertainty" to round4(sigma[i]),
                "direction" to if (weights[i] > 0) "+" else "-",
            )
        }
    }

    fun explorationStats(): Map<String, Any> {
        val avgSigma = sigma.average()
        return mapOf(
            "avg_uncertainty" to round4(avgSigma),
            "max_uncertainty" to round4(sigma.max()),
            "min_uncertainty" to round4(sigma.min()),
            "exploration_level" to when {
                avgSigma > 0.7 -> "high"
                avgSigma > 0.4 -> "medium"
                else -> "low"
            },
            "interactions" to interactionCount,
        )
    }

    fun fallbackScore(features: TrackFeatures): Double {
        val playCount = features.playCount.coerceAtMost(200)
        val playScore = min(playCount / 200.0, 1.0) * 0.3
        val recency = 0.2
        val exploration = rng.nextDouble() * 0.2
        return (playScore + recency + exploration).coerceIn(0.0, 1.0)
    }

    fun hasFeatures(features: TrackFeatures): Boolean =
        features.energy != null || features.valence != null || features.danceability != null
}

private fun dotProduct(a: DoubleArray, b: DoubleArray): Double {
    var sum = 0.0
    for (i in a.indices) sum += a[i] * b[i]
    return sum
}

private fun round4(v: Double): Double = (v * 10000).toLong() / 10000.0

private fun JSONArray.toDoubleArray(): DoubleArray =
    DoubleArray(length()) { getDouble(it) }
