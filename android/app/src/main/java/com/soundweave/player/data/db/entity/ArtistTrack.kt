package com.soundweave.player.data.db.entity

import androidx.room.Entity

@Entity(
    tableName = "artist_tracks",
    primaryKeys = ["artistName", "trackUri"],
)
data class ArtistTrack(
    val artistName: String,
    val trackUri: String,
)
