package com.soundweave.player.data.db.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import com.soundweave.player.data.db.entity.Playlist
import com.soundweave.player.data.db.entity.PlaylistTrack
import com.soundweave.player.data.db.entity.Track
import kotlinx.coroutines.flow.Flow

@Dao
interface PlaylistDao {
    @Query("SELECT * FROM playlists ORDER BY name")
    fun all(): Flow<List<Playlist>>

    @Query("""
        SELECT t.* FROM tracks t
        INNER JOIN playlist_tracks pt ON t.uri = pt.trackUri
        WHERE pt.playlistId = :playlistId
        ORDER BY pt.position
    """)
    fun tracksInPlaylist(playlistId: String): Flow<List<Track>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertPlaylists(playlists: List<Playlist>)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertPlaylistTracks(tracks: List<PlaylistTrack>)
}
