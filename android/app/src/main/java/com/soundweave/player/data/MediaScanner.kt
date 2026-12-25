package com.soundweave.player.data

import android.content.ContentUris
import android.content.Context
import android.net.Uri
import android.provider.MediaStore
import com.soundweave.player.data.db.SoundWeaveDatabase
import com.soundweave.player.data.db.entity.ArtistTrack
import com.soundweave.player.data.db.entity.Track

class MediaScanner(private val context: Context) {
    private val db = SoundWeaveDatabase.get(context)

    suspend fun scan(): Int {
        val tracks = mutableListOf<Track>()
        val artistLinks = mutableListOf<ArtistTrack>()

        val projection = arrayOf(
            MediaStore.Audio.Media._ID,
            MediaStore.Audio.Media.TITLE,
            MediaStore.Audio.Media.ARTIST,
            MediaStore.Audio.Media.ALBUM,
            MediaStore.Audio.Media.DURATION,
            MediaStore.Audio.Media.DATA,
            MediaStore.Audio.Media.YEAR,
            MediaStore.Audio.Media.TRACK,
            MediaStore.Audio.Media.CD_TRACK_NUMBER,
        )

        val selection = "${MediaStore.Audio.Media.IS_MUSIC} != 0"
        val sortOrder = "${MediaStore.Audio.Media.TITLE} ASC"

        context.contentResolver.query(
            MediaStore.Audio.Media.EXTERNAL_CONTENT_URI,
            projection,
            selection,
            null,
            sortOrder,
        )?.use { cursor ->
            val idCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media._ID)
            val titleCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.TITLE)
            val artistCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.ARTIST)
            val albumCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.ALBUM)
            val durationCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.DURATION)
            val dataCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.DATA)
            val trackCol = cursor.getColumnIndexOrThrow(MediaStore.Audio.Media.TRACK)

            while (cursor.moveToNext()) {
                val id = cursor.getLong(idCol)
                val title = cursor.getString(titleCol) ?: continue
                val artist = cursor.getString(artistCol) ?: "<Unknown>"
                val album = cursor.getString(albumCol)
                val duration = cursor.getInt(durationCol)
                val path = cursor.getString(dataCol) ?: continue
                // TRACK column encodes disc*1000 + track (e.g. 2003 = disc 2 track 3)
                val rawTrack = cursor.getInt(trackCol)
                val discNum = if (rawTrack >= 1000) rawTrack / 1000 else 0
                val trackNum = if (rawTrack >= 1000) rawTrack % 1000 else rawTrack

                val contentUri = ContentUris.withAppendedId(
                    MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, id,
                ).toString()

                val track = Track(
                    uri = contentUri,
                    title = title,
                    album = album,
                    artists = artist,
                    durationMs = duration,
                    trackNumber = trackNum,
                    discNumber = discNum,
                    localPath = path,
                    source = "local",
                )
                tracks.add(track)

                for (a in splitArtists(artist)) {
                    artistLinks.add(ArtistTrack(artistName = a, trackUri = contentUri))
                }
            }
        }

        db.trackDao().insertAll(tracks)
        db.trackDao().clearArtistLinks()
        db.trackDao().insertArtistLinks(artistLinks)
        return tracks.size
    }

    companion object {
        private val SPLIT_PATTERN = Regex("""[;/&]|,\s+(?!The\b|Jr\b|Sr\b)|\s+feat\.?\s+|\s+ft\.?\s+|\s+x\s+|\s+×\s+|\s+with\s+""", RegexOption.IGNORE_CASE)

        fun splitArtists(raw: String): List<String> {
            return SPLIT_PATTERN.split(raw)
                .map { it.trim() }
                .filter { it.isNotEmpty() && it != "<unknown>" }
                .distinct()
        }
    }
}
