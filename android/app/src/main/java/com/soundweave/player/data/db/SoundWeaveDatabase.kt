package com.soundweave.player.data.db

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import com.soundweave.player.data.db.dao.EngineDao
import com.soundweave.player.data.db.dao.PlaylistDao
import com.soundweave.player.data.db.dao.TrackDao
import com.soundweave.player.data.db.entity.ArtistTrack
import com.soundweave.player.data.db.entity.ModelState
import com.soundweave.player.data.db.entity.PlaybackEvent
import com.soundweave.player.data.db.entity.Playlist
import com.soundweave.player.data.db.entity.PlaylistTrack
import com.soundweave.player.data.db.entity.Session
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.data.db.entity.TrackFeatures

@Database(
    entities = [
        Track::class, ArtistTrack::class, Playlist::class, PlaylistTrack::class,
        TrackFeatures::class, PlaybackEvent::class, ModelState::class, Session::class,
    ],
    version = 3,
    exportSchema = false,
)
abstract class SoundWeaveDatabase : RoomDatabase() {
    abstract fun trackDao(): TrackDao
    abstract fun playlistDao(): PlaylistDao
    abstract fun engineDao(): EngineDao

    companion object {
        @Volatile private var instance: SoundWeaveDatabase? = null

        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                // SQL will be filled from generated Room code after first build
                db.execSQL("""CREATE TABLE IF NOT EXISTS `track_features` (
                    `trackUri` TEXT NOT NULL,
                    `energy` REAL,
                    `valence` REAL,
                    `danceability` REAL,
                    `speechiness` REAL,
                    `acousticness` REAL,
                    `instrumentalness` REAL,
                    `liveness` REAL,
                    `tempo` REAL,
                    `loudness` REAL,
                    `popularity` INTEGER,
                    `camelot` TEXT,
                    `effectiveBpm` REAL,
                    `playCount` INTEGER NOT NULL DEFAULT 0,
                    `lastPlayedAt` TEXT,
                    PRIMARY KEY(`trackUri`)
                )""")
                db.execSQL("""CREATE TABLE IF NOT EXISTS `playback_events` (
                    `id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    `trackUri` TEXT NOT NULL,
                    `eventType` TEXT NOT NULL,
                    `positionMs` INTEGER,
                    `durationMs` INTEGER,
                    `sessionId` INTEGER,
                    `timestamp` TEXT NOT NULL
                )""")
                db.execSQL("""CREATE TABLE IF NOT EXISTS `model_state` (
                    `key` TEXT NOT NULL,
                    `value` TEXT NOT NULL,
                    PRIMARY KEY(`key`)
                )""")
                db.execSQL("""CREATE TABLE IF NOT EXISTS `sessions` (
                    `id` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                    `startedAt` TEXT NOT NULL,
                    `context` TEXT,
                    `trackCount` INTEGER NOT NULL DEFAULT 0,
                    `energyTarget` REAL NOT NULL DEFAULT 0.0
                )""")
            }
        }

        fun get(context: Context): SoundWeaveDatabase =
            instance ?: synchronized(this) {
                instance ?: Room.databaseBuilder(
                    context.applicationContext,
                    SoundWeaveDatabase::class.java,
                    "soundweave.db",
                )
                    .addMigrations(MIGRATION_2_3)
                    .build()
                    .also { instance = it }
            }
    }
}
