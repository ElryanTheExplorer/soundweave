package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "track_features")
data class TrackFeatures(
    @PrimaryKey val trackUri: String,
    val energy: Double? = null,
    val valence: Double? = null,
    val danceability: Double? = null,
    val speechiness: Double? = null,
    val acousticness: Double? = null,
    val instrumentalness: Double? = null,
    val liveness: Double? = null,
    val tempo: Double? = null,
    val loudness: Double? = null,
    val popularity: Int? = null,
    val camelot: String? = null,
    val effectiveBpm: Double? = null,
    val playCount: Int = 0,
    val lastPlayedAt: String? = null,
)
