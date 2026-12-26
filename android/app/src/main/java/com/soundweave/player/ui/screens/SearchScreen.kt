package com.soundweave.player.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Album
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material.icons.filled.Person
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.ui.PlayerViewModel
import kotlinx.coroutines.launch

@Composable
fun SearchScreen(
    vm: PlayerViewModel,
    onArtistClick: (String) -> Unit,
    onAlbumClick: (String) -> Unit,
    onTrackClick: (Track, List<Track>) -> Unit,
) {
    var query by remember { mutableStateOf("") }
    var artists by remember { mutableStateOf<List<String>>(emptyList()) }
    var albums by remember { mutableStateOf<List<String>>(emptyList()) }
    var tracks by remember { mutableStateOf<List<Track>>(emptyList()) }
    val scope = rememberCoroutineScope()

    Column {
        OutlinedTextField(
            value = query,
            onValueChange = { q ->
                query = q
                if (q.length >= 2) {
                    scope.launch {
                        artists = vm.searchArtists(q)
                        albums = vm.searchAlbums(q)
                        tracks = vm.search(q)
                    }
                } else {
                    artists = emptyList()
                    albums = emptyList()
                    tracks = emptyList()
                }
            },
            placeholder = { Text("Search songs, artists, albums...") },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = {
                        query = ""
                        artists = emptyList()
                        albums = emptyList()
                        tracks = emptyList()
                    }) {
                        Icon(Icons.Default.Clear, "Clear")
                    }
                }
            },
            modifier = Modifier.fillMaxWidth().padding(16.dp),
            singleLine = true,
        )

        LazyColumn {
            if (artists.isNotEmpty()) {
                item {
                    Text(
                        "Artists",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                items(artists, key = { "artist_$it" }) { artist ->
                    ListItem(
                        headlineContent = {
                            Text(artist, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        },
                        leadingContent = {
                            Icon(Icons.Default.Person, contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary)
                        },
                        modifier = Modifier.clickable { onArtistClick(artist) },
                    )
                }
            }

            if (albums.isNotEmpty()) {
                item {
                    Text(
                        "Albums",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                items(albums, key = { "album_$it" }) { album ->
                    ListItem(
                        headlineContent = {
                            Text(album, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        },
                        leadingContent = {
                            Icon(Icons.Default.Album, contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary)
                        },
                        modifier = Modifier.clickable { onAlbumClick(album) },
                    )
                }
            }

            if (tracks.isNotEmpty()) {
                item {
                    Text(
                        "Tracks",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    )
                }
                items(tracks, key = { it.uri }) { track ->
                    TrackRow(track) { onTrackClick(track, tracks) }
                }
            }
        }
    }
}
