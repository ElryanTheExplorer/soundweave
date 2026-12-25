package com.soundweave.player.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.ui.PlayerViewModel

@Composable
fun PlaylistsScreen(
    vm: PlayerViewModel,
    onPlaylistClick: (String, String) -> Unit,
) {
    val playlists by vm.playlists.collectAsState(initial = emptyList())

    LazyColumn {
        items(playlists, key = { it.id }) { pl ->
            ListItem(
                headlineContent = { Text(pl.name, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                supportingContent = { Text("${pl.trackCount} tracks") },
                modifier = Modifier.clickable { onPlaylistClick(pl.id, pl.name) },
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlaylistDetailScreen(
    playlistId: String,
    playlistName: String,
    vm: PlayerViewModel,
    onBack: () -> Unit,
    onTrackClick: (Track, List<Track>) -> Unit,
) {
    val tracks by vm.tracksInPlaylist(playlistId).collectAsState(initial = emptyList())

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(playlistName, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(contentPadding = padding) {
            items(tracks, key = { it.uri }) { track ->
                TrackRow(track) { onTrackClick(track, tracks) }
            }
        }
    }
}
