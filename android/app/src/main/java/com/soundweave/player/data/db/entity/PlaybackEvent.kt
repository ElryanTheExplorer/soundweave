package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "playback_events")
data class PlaybackEvent(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val trackUri: String,
    val eventType: String,
    val positionMs: Long? = null,
    val durationMs: Long? = null,
    val sessionId: Long? = null,
    val timestamp: String,
)
