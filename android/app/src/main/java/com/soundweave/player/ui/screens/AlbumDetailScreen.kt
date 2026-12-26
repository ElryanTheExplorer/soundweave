package com.soundweave.player.ui.screens

import android.graphics.Bitmap
import android.net.Uri
import android.util.Size
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.soundweave.player.data.db.entity.Track
import com.soundweave.player.ui.PlayerViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AlbumDetailScreen(
    album: String,
    vm: PlayerViewModel,
    onBack: () -> Unit,
    onArtistClick: (String) -> Unit,
    onTrackClick: (Track, List<Track>) -> Unit,
) {
    val tracks by vm.tracksForAlbum(album).collectAsState(initial = emptyList())
    val context = LocalContext.current

    var albumArt by remember { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(tracks) {
        val firstTrack = tracks.firstOrNull() ?: return@LaunchedEffect
        albumArt = withContext(Dispatchers.IO) {
            try {
                context.contentResolver.loadThumbnail(
                    Uri.parse(firstTrack.uri), Size(512, 512), null
                )
            } catch (_: Exception) { null }
        }
    }

    val artists = remember(tracks) {
        tracks.mapNotNull { it.artists }.distinct().joinToString(", ")
    }
    val totalDuration = remember(tracks) {
        val totalMs = tracks.sumOf { it.durationMs.toLong() }
        val mins = totalMs / 60000
        if (mins >= 60) "${mins / 60}h ${mins % 60}m" else "${mins}m"
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text(album, maxLines = 1, overflow = TextOverflow.Ellipsis) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(contentPadding = padding) {
            item {
                Column(
                    modifier = Modifier.fillMaxWidth().padding(16.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    if (albumArt != null) {
                        Image(
                            bitmap = albumArt!!.asImageBitmap(),
                            contentDescription = "Album art",
                            modifier = Modifier
                                .size(200.dp)
                                .clip(RoundedCornerShape(12.dp)),
                            contentScale = ContentScale.Crop,
                        )
                    } else {
                        Box(
                            modifier = Modifier
                                .size(200.dp)
                                .clip(RoundedCornerShape(12.dp)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                Icons.Default.MusicNote, "No art",
                                modifier = Modifier.size(64.dp),
                                tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.4f),
                            )
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(
                        album,
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold,
                    )
                    if (artists.isNotEmpty()) {
                        Text(
                            artists,
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.primary,
                            modifier = Modifier.clickable {
                                tracks.firstOrNull()?.artists?.let { onArtistClick(it) }
                            },
                        )
                    }
                    Text(
                        "${tracks.size} tracks · $totalDuration",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Spacer(Modifier.height(12.dp))
                    Button(
                        onClick = {
                            tracks.firstOrNull()?.let { onTrackClick(it, tracks) }
                        },
                    ) {
                        Icon(Icons.Default.PlayArrow, null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Play All")
                    }
                }
            }
            items(tracks, key = { it.uri }) { track ->
                TrackRow(track) { onTrackClick(track, tracks) }
            }
        }
    }
}
