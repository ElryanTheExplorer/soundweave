package com.soundweave.player.ui

import android.app.Application
import android.content.ComponentName
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.MoreExecutors
import com.soundweave.player.data.FeatureImporter
import com.soundweave.player.data.MediaScanner
import com.soundweave.player.data.db.SoundWeaveDatabase
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.data.engine.PickResult
import com.soundweave.player.playback.PlaybackService
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch

class PlayerViewModel(app: Application) : AndroidViewModel(app) {
    private val db = SoundWeaveDatabase.get(app)
    private val scanner = MediaScanner(app)

    val artists = db.trackDao().artistsWithCount()
    val allTracks = db.trackDao().allPlayable()
    val playlists = db.playlistDao().all()

    private val _currentTrack = MutableStateFlow<Track?>(null)
    val currentTrack: StateFlow<Track?> = _currentTrack

    private val _isPlaying = MutableStateFlow(false)
    val isPlaying: StateFlow<Boolean> = _isPlaying

    private val _scanState = MutableStateFlow<ScanState>(ScanState.Idle)
    val scanState: StateFlow<ScanState> = _scanState

    private val _energyTarget = MutableStateFlow(0.0)
    val energyTarget: StateFlow<Double> = _energyTarget

    val queuePreview: StateFlow<List<PickResult>> = PlaybackService.queuePreview
    val autoQueueEnabled: StateFlow<Boolean> = PlaybackService.autoQueueEnabled

    private var controller: MediaController? = null

    private val mediaObserver = object : ContentObserver(Handler(Looper.getMainLooper())) {
        override fun onChange(selfChange: Boolean) {
            if (_scanState.value is ScanState.Ready) {
                syncInBackground()
            }
        }
    }

    init {
        getApplication<Application>().contentResolver.registerContentObserver(
            MediaStore.Audio.Media.EXTERNAL_CONTENT_URI,
            true,
            mediaObserver,
        )
    }

    fun connectToService() {
        val ctx = getApplication<Application>()
        val token = SessionToken(ctx, ComponentName(ctx, PlaybackService::class.java))
        val future = MediaController.Builder(ctx, token).buildAsync()
        future.addListener({
            controller = future.get()
            controller?.addListener(object : Player.Listener {
                override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                    updateCurrentTrack()
                }
                override fun onIsPlayingChanged(playing: Boolean) {
                    _isPlaying.value = playing
                }
            })
        }, MoreExecutors.directExecutor())
    }

    fun loadLibrary() {
        viewModelScope.launch {
            val cached = db.trackDao().playableCount()
            if (cached > 0) {
                _scanState.value = ScanState.Ready
                FeatureImporter.importIfNeeded(getApplication(), db)
                syncInBackground()
            } else {
                _scanState.value = ScanState.Scanning
                val count = scanner.scan()
                FeatureImporter.importIfNeeded(getApplication(), db)
                _scanState.value = ScanState.Ready
            }
        }
    }

    private fun syncInBackground() {
        viewModelScope.launch {
            _scanState.value = ScanState.BackgroundSync
            scanner.scan()
            PlaybackService.engine?.refreshCache()
            _scanState.value = ScanState.Ready
        }
    }

    fun playTrack(track: Track, queue: List<Track> = emptyList()) {
        val c = controller ?: return
        val items = if (queue.isNotEmpty()) {
            queue.map { it.toMediaItem() }
        } else {
            listOf(track.toMediaItem())
        }
        PlaybackService.engine?.let { /* inform service of user queue size */ }
        c.setMediaItems(items, items.indexOfFirst { it.mediaId == track.uri }.coerceAtLeast(0), 0)
        c.prepare()
        c.play()
        _currentTrack.value = track
    }

    fun playPause() {
        controller?.let { c ->
            if (c.isPlaying) c.pause() else c.play()
        }
    }

    fun next() { controller?.seekToNext() }
    fun previous() { controller?.seekToPrevious() }

    fun likeCurrentTrack() {
        val track = _currentTrack.value ?: return
        viewModelScope.launch {
            PlaybackService.engine?.recordEvent(track.uri, "like")
        }
    }

    fun replayCurrentTrack() {
        val track = _currentTrack.value ?: return
        viewModelScope.launch {
            PlaybackService.engine?.recordEvent(track.uri, "replay")
        }
        controller?.seekTo(0)
    }

    fun setEnergyTarget(target: Double) {
        _energyTarget.value = target
        viewModelScope.launch {
            PlaybackService.engine?.setEnergySlope(target)
        }
    }

    fun tracksForArtist(artist: String) = db.trackDao().tracksByArtist(artist)
    fun tracksForAlbum(album: String) = db.trackDao().tracksByAlbum(album)
    fun albumsForArtist(artist: String) = db.trackDao().albumsByArtist(artist)
    fun tracksInPlaylist(id: String) = db.playlistDao().tracksInPlaylist(id)

    suspend fun search(q: String) = db.trackDao().search(q)

    private fun updateCurrentTrack() {
        val item = controller?.currentMediaItem ?: return
        viewModelScope.launch {
            _currentTrack.value = db.trackDao().getByUri(item.mediaId)
        }
    }

    override fun onCleared() {
        getApplication<Application>().contentResolver.unregisterContentObserver(mediaObserver)
        controller?.release()
        super.onCleared()
    }
}

fun Track.toMediaItem(): MediaItem =
    MediaItem.Builder()
        .setMediaId(uri)
        .setUri(Uri.parse(uri))
        .setMediaMetadata(
            MediaMetadata.Builder()
                .setTitle(title)
                .setArtist(artists)
                .setAlbumTitle(album)
                .build()
        )
        .build()

sealed class ScanState {
    data object Idle : ScanState()
    data object Scanning : ScanState()
    data object BackgroundSync : ScanState()
    data object Ready : ScanState()
}
