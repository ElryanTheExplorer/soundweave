package com.soundweave.player.data.db

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import com.soundweave.player.data.db.dao.PlaylistDao
import com.soundweave.player.data.db.dao.TrackDao
import com.soundweave.player.data.db.entity.ArtistTrack
import com.soundweave.player.data.db.entity.Playlist
import com.soundweave.player.data.db.entity.PlaylistTrack
import com.soundweave.player.data.db.entity.Track

@Database(
    entities = [Track::class, ArtistTrack::class, Playlist::class, PlaylistTrack::class],
    version = 2,
    exportSchema = false,
)
abstract class SoundWeaveDatabase : RoomDatabase() {
    abstract fun trackDao(): TrackDao
    abstract fun playlistDao(): PlaylistDao

    companion object {
        @Volatile private var instance: SoundWeaveDatabase? = null

        fun get(context: Context): SoundWeaveDatabase =
            instance ?: synchronized(this) {
                instance ?: Room.databaseBuilder(
                    context.applicationContext,
                    SoundWeaveDatabase::class.java,
                    "soundweave.db",
                )
                    .fallbackToDestructiveMigration()
                    .build()
                    .also { instance = it }
            }
    }
}
