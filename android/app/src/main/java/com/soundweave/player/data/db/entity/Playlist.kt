package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "playlists")
data class Playlist(
    @PrimaryKey val id: String,
    val name: String,
    val trackCount: Int = 0,
    val lastModified: String? = null,
)

@Entity(
    tableName = "playlist_tracks",
    primaryKeys = ["playlistId", "trackUri"],
)
data class PlaylistTrack(
    val playlistId: String,
    val trackUri: String,
    val position: Int = 0,
    val addedAt: String? = null,
)
