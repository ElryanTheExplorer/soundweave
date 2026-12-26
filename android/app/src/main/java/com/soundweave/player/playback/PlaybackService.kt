package com.soundweave.player.playback

import android.content.Intent
import android.net.Uri
import android.util.Log
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import com.soundweave.player.data.db.SoundWeaveDatabase
import com.soundweave.player.data.engine.FlowEngine
import com.soundweave.player.data.engine.PickResult
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class PlaybackService : MediaSessionService() {
    private var mediaSession: MediaSession? = null
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    companion object {
        private const val TAG = "PlaybackService"
        private const val AUTO_QUEUE_AHEAD = 5

        var engine: FlowEngine? = null
            private set

        private val _queuePreview = MutableStateFlow<List<PickResult>>(emptyList())
        val queuePreview: StateFlow<List<PickResult>> = _queuePreview

        private val _autoQueueEnabled = MutableStateFlow(false)
        val autoQueueEnabled: StateFlow<Boolean> = _autoQueueEnabled
    }

    override fun onCreate() {
        super.onCreate()
        val player = ExoPlayer.Builder(this)
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
                    .setUsage(C.USAGE_MEDIA)
                    .build(),
                true,
            )
            .setHandleAudioBecomingNoisy(true)
            .build()

        player.addListener(PlaybackEventListener())
        mediaSession = MediaSession.Builder(this, player).build()

        val db = SoundWeaveDatabase.get(this)
        val flowEngine = FlowEngine(db.engineDao())
        engine = flowEngine
        serviceScope.launch {
            flowEngine.initialize()
            _autoQueueEnabled.value = true
            Log.i(TAG, "FlowEngine initialized with ${flowEngine.getModelState()}")
        }
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? =
        mediaSession

    override fun onTaskRemoved(rootIntent: Intent?) {
        val player = mediaSession?.player ?: return
        if (!player.playWhenReady || player.mediaItemCount == 0) {
            stopSelf()
        }
    }

    override fun onDestroy() {
        mediaSession?.run {
            player.release()
            release()
        }
        mediaSession = null
        engine = null
        _autoQueueEnabled.value = false
        super.onDestroy()
    }

    private fun topUpQueue() {
        val player = mediaSession?.player ?: return
        val eng = engine ?: return
        if (!_autoQueueEnabled.value) return

        val currentIndex = player.currentMediaItemIndex
        val remaining = player.mediaItemCount - currentIndex - 1

        if (remaining < AUTO_QUEUE_AHEAD) {
            val needed = AUTO_QUEUE_AHEAD - remaining
            val currentUri = player.currentMediaItem?.mediaId
            serviceScope.launch {
                val picks = eng.getQueue(currentUri, needed)
                _queuePreview.value = picks

                val db = SoundWeaveDatabase.get(this@PlaybackService)
                val trackDao = db.trackDao()

                val items = picks.mapNotNull { pick ->
                    val track = trackDao.getByUri(pick.features.trackUri) ?: return@mapNotNull null
                    MediaItem.Builder()
                        .setMediaId(track.uri)
                        .setUri(Uri.parse(track.uri))
                        .setMediaMetadata(
                            MediaMetadata.Builder()
                                .setTitle(track.title)
                                .setArtist(track.artists)
                                .setAlbumTitle(track.album)
                                .build()
                        )
                        .build()
                }

                withContext(Dispatchers.Main) {
                    for (item in items) {
                        player.addMediaItem(item)
                    }
                }

                for (pick in picks) {
                    eng.addToRecent(pick.features.trackUri)
                }
            }
        }
    }

    private inner class PlaybackEventListener : Player.Listener {
        override fun onPositionDiscontinuity(
            oldPosition: Player.PositionInfo,
            newPosition: Player.PositionInfo,
            reason: Int,
        ) {
            val oldId = oldPosition.mediaItem?.mediaId ?: return
            val newId = newPosition.mediaItem?.mediaId

            if (oldId == newId) return

            val positionMs = oldPosition.positionMs

            if (reason == Player.DISCONTINUITY_REASON_AUTO_TRANSITION) {
                Log.d(TAG, "Event: full_play for $oldId")
                serviceScope.launch {
                    val track = SoundWeaveDatabase.get(this@PlaybackService).trackDao().getByUri(oldId)
                    engine?.recordEvent(oldId, "full_play", positionMs, track?.durationMs?.toLong())
                }
                return
            }

            serviceScope.launch {
                val track = SoundWeaveDatabase.get(this@PlaybackService).trackDao().getByUri(oldId)
                val durationMs = track?.durationMs?.toLong() ?: 0L
                val eventType = if (durationMs <= 0) {
                    "full_play"
                } else {
                    val ratio = positionMs.toDouble() / durationMs
                    when {
                        ratio < 0.3 -> "skip_early"
                        ratio < 0.9 -> "skip_late"
                        else -> "full_play"
                    }
                }
                Log.d(TAG, "Event: $eventType for $oldId (pos=${positionMs}ms, dur=${durationMs}ms, ratio=${if (durationMs > 0) "%.2f".format(positionMs.toDouble() / durationMs) else "?"})")
                engine?.recordEvent(oldId, eventType, positionMs, durationMs)
            }
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            val uri = mediaItem?.mediaId ?: return
            serviceScope.launch {
                engine?.addToRecent(uri)
            }
            topUpQueue()
        }
    }
}
