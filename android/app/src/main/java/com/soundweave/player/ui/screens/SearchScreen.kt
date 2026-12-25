package com.soundweave.player.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Clear
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.ui.PlayerViewModel
import kotlinx.coroutines.launch

@Composable
fun SearchScreen(
    vm: PlayerViewModel,
    onTrackClick: (Track, List<Track>) -> Unit,
) {
    var query by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<List<Track>>(emptyList()) }
    val scope = rememberCoroutineScope()

    Column {
        OutlinedTextField(
            value = query,
            onValueChange = { q ->
                query = q
                if (q.length >= 2) {
                    scope.launch { results = vm.search(q) }
                } else {
                    results = emptyList()
                }
            },
            placeholder = { Text("Search songs, artists, albums...") },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { query = ""; results = emptyList() }) {
                        Icon(Icons.Default.Clear, "Clear")
                    }
                }
            },
            modifier = Modifier.fillMaxWidth().padding(16.dp),
            singleLine = true,
        )

        LazyColumn {
            items(results, key = { it.uri }) { track ->
                TrackRow(track) { onTrackClick(track, results) }
            }
        }
    }
}
