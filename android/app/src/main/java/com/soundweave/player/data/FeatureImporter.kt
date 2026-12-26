package com.soundweave.player.data

import android.content.Context
import android.util.Log
import com.soundweave.player.data.db.SoundWeaveDatabase
import com.soundweave.player.data.db.entity.ModelState
import com.soundweave.player.data.db.entity.TrackFeatures
import org.json.JSONObject
import java.io.File

object FeatureImporter {

    private const val TAG = "FeatureImporter"

    suspend fun importIfNeeded(context: Context, db: SoundWeaveDatabase) {
        val dao = db.engineDao()
        if (dao.featureCount() > 0) return

        importFeatures(context, db)
        importModelState(context, db)
        importPlayCounts(context, db)
    }

    private suspend fun importFeatures(context: Context, db: SoundWeaveDatabase) {
        val file = File(context.filesDir, "features.json")
        if (!file.exists()) {
            Log.w(TAG, "No features.json found in filesDir")
            return
        }

        val json = JSONObject(file.readText())
        val features = mutableListOf<TrackFeatures>()

        for (uri in json.keys()) {
            val obj = json.getJSONObject(uri)
            features.add(
                TrackFeatures(
                    trackUri = uri,
                    energy = obj.optDoubleOrNull("energy"),
                    valence = obj.optDoubleOrNull("valence"),
                    danceability = obj.optDoubleOrNull("danceability"),
                    speechiness = obj.optDoubleOrNull("speechiness"),
                    acousticness = obj.optDoubleOrNull("acousticness"),
                    instrumentalness = obj.optDoubleOrNull("instrumentalness"),
                    liveness = obj.optDoubleOrNull("liveness"),
                    tempo = obj.optDoubleOrNull("tempo"),
                    loudness = obj.optDoubleOrNull("loudness"),
                    popularity = if (obj.has("popularity")) obj.getInt("popularity") else null,
                    camelot = obj.optString("camelot", null),
                    effectiveBpm = obj.optDoubleOrNull("effectiveBpm"),
                )
            )

            if (features.size >= 500) {
                db.engineDao().insertFeatures(features.toList())
                features.clear()
            }
        }
        if (features.isNotEmpty()) {
            db.engineDao().insertFeatures(features)
        }

        Log.i(TAG, "Imported ${json.length()} track features")
        file.delete()
    }

    private suspend fun importModelState(context: Context, db: SoundWeaveDatabase) {
        val file = File(context.filesDir, "model_state.json")
        if (!file.exists()) return

        db.engineDao().saveModelState(
            ModelState(key = "preference_model", value = file.readText())
        )
        Log.i(TAG, "Imported model state")
        file.delete()
    }

    private suspend fun importPlayCounts(context: Context, db: SoundWeaveDatabase) {
        val file = File(context.filesDir, "play_counts.json")
        if (!file.exists()) return

        val json = JSONObject(file.readText())
        val dao = db.engineDao()
        val batch = mutableListOf<TrackFeatures>()

        for (uri in json.keys()) {
            val obj = json.getJSONObject(uri)
            val existing = dao.getFeatures(uri)
            if (existing != null) {
                batch.add(
                    existing.copy(
                        playCount = obj.optInt("playCount", 0),
                        lastPlayedAt = if (obj.has("lastPlayedAt")) obj.getString("lastPlayedAt") else null,
                    )
                )
            } else {
                batch.add(
                    TrackFeatures(
                        trackUri = uri,
                        playCount = obj.optInt("playCount", 0),
                        lastPlayedAt = if (obj.has("lastPlayedAt")) obj.getString("lastPlayedAt") else null,
                    )
                )
            }
            if (batch.size >= 500) {
                dao.insertFeatures(batch.toList())
                batch.clear()
            }
        }
        if (batch.isNotEmpty()) {
            dao.insertFeatures(batch)
        }

        Log.i(TAG, "Imported ${json.length()} play counts")
        file.delete()
    }

    private fun JSONObject.optDoubleOrNull(key: String): Double? =
        if (has(key) && !isNull(key)) getDouble(key) else null
}
