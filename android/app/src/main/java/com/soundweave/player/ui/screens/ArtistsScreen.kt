package com.soundweave.player.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.soundweave.player.data.db.dao.ArtistWithCount
import com.soundweave.player.ui.PlayerViewModel

@Composable
fun ArtistsScreen(
    vm: PlayerViewModel,
    onArtistClick: (String) -> Unit,
) {
    val artists by vm.artists.collectAsState(initial = emptyList())

    LazyColumn(
        contentPadding = PaddingValues(vertical = 8.dp),
    ) {
        items(artists, key = { it.artistName }) { artist ->
            ArtistRow(artist, onClick = { onArtistClick(artist.artistName) })
        }
    }
}

@Composable
private fun ArtistRow(artist: ArtistWithCount, onClick: () -> Unit) {
    ListItem(
        headlineContent = { Text(artist.artistName) },
        supportingContent = { Text("${artist.cnt} tracks") },
        modifier = Modifier.clickable(onClick = onClick),
    )
}
