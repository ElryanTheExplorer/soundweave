package com.soundweave.player.ui.screens

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.soundweave.player.playback.PlaybackService
import kotlin.math.abs
import kotlin.math.roundToInt

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(onBack: () -> Unit) {
    val engine = PlaybackService.engine
    val modelState = remember { engine?.getModelState() }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Smart Queue") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                    }
                },
            )
        },
    ) { padding ->
        LazyColumn(
            modifier = Modifier
                .padding(padding)
                .fillMaxSize(),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (modelState == null) {
                item {
                    Text("Engine not initialized yet", style = MaterialTheme.typography.bodyLarge)
                }
                return@LazyColumn
            }

            // Exploration level
            item {
                val exploration = modelState["exploration"] as? Map<*, *>
                val level = exploration?.get("exploration_level") as? String ?: "unknown"
                val interactions = exploration?.get("interactions") as? Int ?: 0
                val avgUncertainty = exploration?.get("avg_uncertainty") as? Double ?: 0.0

                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Text("Exploration", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column {
                                Text("Level", style = MaterialTheme.typography.labelSmall)
                                Text(level.replaceFirstChar { it.uppercase() },
                                    style = MaterialTheme.typography.bodyLarge,
                                    fontWeight = FontWeight.Bold)
                            }
                            Column(horizontalAlignment = Alignment.End) {
                                Text("Interactions", style = MaterialTheme.typography.labelSmall)
                                Text("$interactions", style = MaterialTheme.typography.bodyLarge)
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        LinearProgressIndicator(
                            progress = { (avgUncertainty.toFloat()).coerceIn(0f, 1f) },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Text(
                            "Uncertainty: ${(avgUncertainty * 100).roundToInt()}%",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }

            // Session info
            item {
                val sessionTracks = modelState["session_tracks"] as? Int ?: 0
                val recentlyPlayed = modelState["recently_played"] as? Int ?: 0
                Card(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Text("Session", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Text("Tracks this session: $sessionTracks")
                        Text("Recently played buffer: $recentlyPlayed")
                    }
                }
            }

            // Learned weights
            item {
                Text("Learned Feature Weights",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold)
            }

            @Suppress("UNCHECKED_CAST")
            val weights = modelState["weights"] as? List<Map<String, Any>> ?: emptyList()
            items(weights) { w ->
                val feature = w["feature"] as? String ?: ""
                val weight = (w["weight"] as? Number)?.toDouble() ?: 0.0
                val uncertainty = (w["uncertainty"] as? Number)?.toDouble() ?: 0.0
                val direction = w["direction"] as? String ?: ""

                WeightBar(feature, weight, uncertainty, direction)
            }
        }
    }
}

@Composable
private fun WeightBar(
    feature: String,
    weight: Double,
    uncertainty: Double,
    direction: String,
) {
    Column(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                feature.replaceFirstChar { it.uppercase() },
                style = MaterialTheme.typography.bodyMedium,
            )
            Text(
                "${direction}${String.format("%.3f", abs(weight))} ±${String.format("%.2f", uncertainty)}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        val normalizedWeight = (weight.toFloat() / 2f + 0.5f).coerceIn(0f, 1f)
        LinearProgressIndicator(
            progress = { normalizedWeight },
            modifier = Modifier
                .fillMaxWidth()
                .height(8.dp),
            color = if (weight > 0) MaterialTheme.colorScheme.primary
                    else MaterialTheme.colorScheme.error,
        )
    }
}
