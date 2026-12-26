package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "model_state")
data class ModelState(
    @PrimaryKey val key: String,
    val value: String,
)
