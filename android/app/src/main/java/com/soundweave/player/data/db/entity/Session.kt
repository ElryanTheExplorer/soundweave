package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "sessions")
data class Session(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val startedAt: String,
    val context: String? = null,
    val trackCount: Int = 0,
    val energyTarget: Double = 0.0,
)
