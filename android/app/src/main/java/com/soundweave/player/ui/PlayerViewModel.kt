package com.soundweave.player.ui

import android.app.Application
import android.content.ComponentName
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.MoreExecutors
import com.soundweave.player.data.MediaScanner
import com.soundweave.player.data.db.SoundWeaveDatabase
import com.soundweave.player.data.db.entity.Track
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

    private var controller: MediaController? = null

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

    fun scanLibrary() {
        viewModelScope.launch {
            _scanState.value = ScanState.Scanning
            val count = scanner.scan()
            _scanState.value = ScanState.Done(count)
        }
    }

    fun playTrack(track: Track, queue: List<Track> = emptyList()) {
        val c = controller ?: return
        val items = if (queue.isNotEmpty()) {
            queue.map { it.toMediaItem() }
        } else {
            listOf(track.toMediaItem())
        }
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
        controller?.release()
        super.onCleared()
    }
}

private fun Track.toMediaItem(): MediaItem =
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
    data class Done(val count: Int) : ScanState()
}
