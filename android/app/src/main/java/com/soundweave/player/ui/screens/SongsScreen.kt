package com.soundweave.player.ui.screens

import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.ui.PlayerViewModel

@Composable
fun SongsScreen(
    vm: PlayerViewModel,
    onTrackClick: (Track, List<Track>) -> Unit,
) {
    val tracks by vm.allTracks.collectAsState(initial = emptyList())

    LazyColumn {
        items(tracks, key = { it.uri }) { track ->
            TrackRow(track) { onTrackClick(track, tracks) }
        }
    }
}
