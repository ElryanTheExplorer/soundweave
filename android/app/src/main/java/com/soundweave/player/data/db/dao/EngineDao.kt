package com.soundweave.player.data.db.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import com.soundweave.player.data.db.entity.ModelState
import com.soundweave.player.data.db.entity.PlaybackEvent
import com.soundweave.player.data.db.entity.Session
import com.soundweave.player.data.db.entity.TrackFeatures

@Dao
interface EngineDao {

    @Query("SELECT * FROM track_features WHERE trackUri = :uri")
    suspend fun getFeatures(uri: String): TrackFeatures?

    @Query("SELECT * FROM track_features")
    suspend fun getAllFeatures(): List<TrackFeatures>

    @Query("SELECT COUNT(*) FROM track_features")
    suspend fun featureCount(): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertFeatures(features: List<TrackFeatures>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertEvent(event: PlaybackEvent)

    @Query("SELECT * FROM model_state WHERE `key` = :key")
    suspend fun getModelState(key: String): ModelState?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveModelState(state: ModelState)

    @Insert
    suspend fun insertSession(session: Session): Long

    @Query("UPDATE sessions SET trackCount = trackCount + 1 WHERE id = :sessionId")
    suspend fun incrementSessionTrackCount(sessionId: Long)

    @Query("UPDATE sessions SET energyTarget = :target WHERE id = :sessionId")
    suspend fun updateSessionEnergy(sessionId: Long, target: Double)

    @Query("""
        SELECT trackUri, COUNT(*) as playCount
        FROM playback_events
        WHERE eventType IN ('full_play', 'like', 'replay')
        GROUP BY trackUri
    """)
    suspend fun playCountsByTrack(): List<TrackPlayCount>

    @Query("""
        SELECT trackUri, MAX(timestamp) as lastPlayed
        FROM playback_events
        GROUP BY trackUri
    """)
    suspend fun lastPlayedByTrack(): List<TrackLastPlayed>
}

data class TrackPlayCount(val trackUri: String, val playCount: Int)
data class TrackLastPlayed(val trackUri: String, val lastPlayed: String)
