package com.soundweave.player.data.engine

import com.soundweave.player.data.db.dao.EngineDao
import com.soundweave.player.data.db.entity.PlaybackEvent
import com.soundweave.player.data.db.entity.Session
import com.soundweave.player.data.db.entity.TrackFeatures
import org.json.JSONObject
import java.time.Instant
import java.time.ZoneOffset
import kotlin.math.max
import kotlin.math.min

private const val RECENCY_WINDOW = 20
private const val DISCOVERY_BONUS = 0.1

class FlowEngine(private val dao: EngineDao) {

    val model = PreferenceModel(dao)

    private val recentlyPlayed = mutableListOf<String>()
    var sessionEnergyTarget = 0.0
        private set
    private var sessionTracksPlayed = 0
    private var currentSessionId: Long? = null

    private var featureCache: Map<String, TrackFeatures> = emptyMap()

    suspend fun initialize() {
        model.loadState()
        refreshCache()
        startSession()
    }

    suspend fun refreshCache() {
        featureCache = dao.getAllFeatures().associateBy { it.trackUri }
    }

    fun getCachedFeatures(uri: String): TrackFeatures? = featureCache[uri]

    fun addToRecent(uri: String) {
        if (recentlyPlayed.lastOrNull() != uri) {
            recentlyPlayed.add(uri)
            sessionTracksPlayed++
        }
    }

    private suspend fun startSession() {
        val now = Instant.now()
        val hour = now.atZone(ZoneOffset.systemDefault()).hour
        val context = JSONObject().apply {
            put("hour", hour)
            put("day_of_week", now.atZone(ZoneOffset.systemDefault()).dayOfWeek.value % 7)
            put("time_category", timeCategory(hour))
        }
        currentSessionId = dao.insertSession(
            Session(startedAt = now.toString(), context = context.toString())
        )
    }

    suspend fun setEnergySlope(slope: Double) {
        sessionEnergyTarget = slope
        currentSessionId?.let { dao.updateSessionEnergy(it, slope) }
    }

    suspend fun recordEvent(
        trackUri: String,
        eventType: String,
        positionMs: Long? = null,
        durationMs: Long? = null,
    ) {
        dao.insertEvent(
            PlaybackEvent(
                trackUri = trackUri,
                eventType = eventType,
                positionMs = positionMs,
                durationMs = durationMs,
                sessionId = currentSessionId,
                timestamp = Instant.now().toString(),
            )
        )
        currentSessionId?.let { dao.incrementSessionTrackCount(it) }
        featureCache[trackUri]?.let { model.update(it, eventType) }
    }

    fun pickNext(currentTrackUri: String? = null, nCandidates: Int = 50): PickResult? {
        val allFeatures = featureCache.values.toList()
        if (allFeatures.isEmpty()) return null

        val recentUris = recentlyPlayed.takeLast(RECENCY_WINDOW).toSet()
        val candidates = allFeatures.filter { it.trackUri !in recentUris }.ifEmpty { allFeatures }

        val currentFeatures = currentTrackUri?.let { featureCache[it] }

        val scored = candidates.map { features ->
            val prefScore = if (model.hasFeatures(features)) {
                model.sampleScore(features)
            } else {
                model.fallbackScore(features)
            }

            val (transTotal, transDetail) = if (currentFeatures != null) {
                val r = transitionScore(currentFeatures, features, sessionEnergyTarget)
                r.total to r.scores
            } else {
                0.5 to emptyMap()
            }

            val plays = features.playCount
            val fatigue = if (plays > 10) min(plays * 0.005, 0.15) else 0.0

            val combined = prefScore * 0.5 + transTotal * 0.4 + DISCOVERY_BONUS * 0.1 - fatigue

            ScoredTrack(combined, prefScore, transTotal, transDetail, fatigue, features)
        }.sortedByDescending { it.combined }.take(nCandidates)

        if (scored.isEmpty()) return null

        val weights = scored.map { max(it.combined, 0.001) }
        val totalW = weights.sum()
        val idx = weightedRandomIndex(weights, totalW)
        val pick = scored[idx]

        recentlyPlayed.add(pick.features.trackUri)
        sessionTracksPlayed++

        val exploitScore = model.scoreTrack(pick.features)

        val explanation = Explanation(
            combined = pick.combined,
            preference = pick.prefScore,
            preferenceExploit = exploitScore,
            transition = pick.transTotal,
            transitionDetail = pick.transDetail,
            fatigue = pick.fatigue,
            featureContributions = model.explainScore(pick.features),
            exploration = model.explorationStats(),
            rank = idx + 1,
            poolSize = candidates.size,
            sessionTrack = sessionTracksPlayed,
        )

        return PickResult(pick.features, explanation)
    }

    fun getQueue(currentTrackUri: String? = null, n: Int = 5): List<PickResult> {
        val savedRecent = recentlyPlayed.toList()
        val savedCount = sessionTracksPlayed

        val queue = mutableListOf<PickResult>()
        val playedInQueue = recentlyPlayed.takeLast(RECENCY_WINDOW).toMutableSet()
        var prev = currentTrackUri

        for (i in 0 until n) {
            val pick = pickNext(prev) ?: break
            if (pick.features.trackUri in playedInQueue) continue
            playedInQueue.add(pick.features.trackUri)
            queue.add(pick)
            prev = pick.features.trackUri
        }

        recentlyPlayed.clear()
        recentlyPlayed.addAll(savedRecent)
        sessionTracksPlayed = savedCount
        return queue
    }

    fun getModelState(): Map<String, Any> = mapOf(
        "weights" to model.weightSummary(),
        "exploration" to model.explorationStats(),
        "interaction_count" to model.interactionCount,
        "session_tracks" to sessionTracksPlayed,
        "recently_played" to recentlyPlayed.size,
    )
}

private fun weightedRandomIndex(weights: List<Double>, totalW: Double): Int {
    var r = Math.random() * totalW
    for (i in weights.indices) {
        r -= weights[i]
        if (r <= 0) return i
    }
    return weights.lastIndex
}

private data class ScoredTrack(
    val combined: Double,
    val prefScore: Double,
    val transTotal: Double,
    val transDetail: Map<String, Double>,
    val fatigue: Double,
    val features: TrackFeatures,
)

data class PickResult(
    val features: TrackFeatures,
    val explanation: Explanation,
)

data class Explanation(
    val combined: Double,
    val preference: Double,
    val preferenceExploit: Double,
    val transition: Double,
    val transitionDetail: Map<String, Double>,
    val fatigue: Double,
    val featureContributions: Map<String, Map<String, Double>>,
    val exploration: Map<String, Any>,
    val rank: Int,
    val poolSize: Int,
    val sessionTrack: Int,
) {
    fun briefWhy(): String {
        val topFeatures = featureContributions.entries
            .sortedByDescending { kotlin.math.abs(it.value["contribution"] ?: 0.0) }
            .take(2)
            .joinToString(", ") { it.key }
        return when {
            transition > 0.7 -> "smooth transition ($topFeatures)"
            preference > 0.6 -> "matches your taste ($topFeatures)"
            else -> "exploring ($topFeatures)"
        }
    }
}
