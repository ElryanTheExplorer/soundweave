package com.soundweave.player.data.db.entity

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "tracks")
data class Track(
    @PrimaryKey val uri: String,
    val title: String,
    val album: String? = null,
    val artists: String? = null,
    val releaseDate: String? = null,
    val durationMs: Int = 0,
    val trackNumber: Int = 0,
    val discNumber: Int = 0,
    val explicit: Boolean = false,
    val source: String = "local",
    val localPath: String? = null,
    val energy: Float? = null,
    val valence: Float? = null,
    val tempo: Float? = null,
    val danceability: Float? = null,
    val loudness: Float? = null,
    val genres: String? = null,
    val moodTags: String? = null,
) {
    fun individualArtists(): List<String> =
        artists?.split(";")?.map { it.trim() }?.filter { it.isNotEmpty() } ?: emptyList()
}
