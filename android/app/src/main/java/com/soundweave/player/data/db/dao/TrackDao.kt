package com.soundweave.player.data.db.dao

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import com.soundweave.player.data.db.entity.ArtistTrack
import com.soundweave.player.data.db.entity.Track
import kotlinx.coroutines.flow.Flow

@Dao
interface TrackDao {
    @Query("SELECT * FROM tracks WHERE localPath IS NOT NULL ORDER BY title COLLATE NOCASE")
    fun allPlayable(): Flow<List<Track>>

    @Query("SELECT * FROM tracks WHERE uri = :uri")
    suspend fun getByUri(uri: String): Track?

    @Query("SELECT * FROM tracks WHERE localPath IS NOT NULL AND (title LIKE '%' || :q || '%' OR artists LIKE '%' || :q || '%' OR album LIKE '%' || :q || '%') ORDER BY title COLLATE NOCASE LIMIT 100")
    suspend fun search(q: String): List<Track>

    @Query("""
        SELECT DISTINCT t.* FROM tracks t
        INNER JOIN artist_tracks at2 ON t.uri = at2.trackUri
        WHERE at2.artistName = :artist AND t.localPath IS NOT NULL
        ORDER BY t.album COLLATE NOCASE, t.discNumber, t.trackNumber, t.title COLLATE NOCASE
    """)
    fun tracksByArtist(artist: String): Flow<List<Track>>

    @Query("SELECT DISTINCT artistName FROM artist_tracks ORDER BY artistName COLLATE NOCASE")
    fun allArtists(): Flow<List<String>>

    @Query("""
        SELECT artistName, COUNT(*) as cnt FROM artist_tracks
        INNER JOIN tracks ON tracks.uri = artist_tracks.trackUri
        WHERE tracks.localPath IS NOT NULL
        GROUP BY artistName ORDER BY artistName COLLATE NOCASE
    """)
    fun artistsWithCount(): Flow<List<ArtistWithCount>>

    @Query("""
        SELECT DISTINCT t.album FROM tracks t
        INNER JOIN artist_tracks at2 ON t.uri = at2.trackUri
        WHERE at2.artistName = :artist AND t.localPath IS NOT NULL AND t.album IS NOT NULL AND t.album != ''
        ORDER BY t.album COLLATE NOCASE
    """)
    fun albumsByArtist(artist: String): Flow<List<String>>

    @Query("SELECT * FROM tracks WHERE localPath IS NOT NULL AND album = :album ORDER BY discNumber, trackNumber, title COLLATE NOCASE")
    fun tracksByAlbum(album: String): Flow<List<Track>>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertAll(tracks: List<Track>)

    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertArtistLinks(links: List<ArtistTrack>)

    @Query("DELETE FROM artist_tracks")
    suspend fun clearArtistLinks()

    @Query("""
        SELECT DISTINCT artists FROM tracks
        WHERE localPath IS NOT NULL AND artists LIKE '%' || :q || '%'
        ORDER BY artists COLLATE NOCASE LIMIT 20
    """)
    suspend fun searchArtists(q: String): List<String>

    @Query("""
        SELECT DISTINCT album FROM tracks
        WHERE localPath IS NOT NULL AND album IS NOT NULL AND album != ''
        AND (album LIKE '%' || :q || '%' OR artists LIKE '%' || :q || '%')
        ORDER BY album COLLATE NOCASE LIMIT 20
    """)
    suspend fun searchAlbums(q: String): List<String>

    @Query("SELECT COUNT(*) FROM tracks WHERE localPath IS NOT NULL")
    suspend fun playableCount(): Int
}

data class ArtistWithCount(val artistName: String, val cnt: Int)
