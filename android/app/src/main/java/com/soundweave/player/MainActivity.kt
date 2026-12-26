package com.soundweave.player

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.LibraryMusic
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.QueueMusic
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.ui.unit.dp
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.core.content.ContextCompat
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.*
import androidx.navigation.navArgument
import com.soundweave.player.ui.PlayerViewModel
import com.soundweave.player.ui.ScanState
import com.soundweave.player.ui.components.MiniPlayer
import com.soundweave.player.ui.screens.*
import com.soundweave.player.ui.theme.SoundWeaveTheme

class MainActivity : ComponentActivity() {

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { /* scan triggers after grant check in Compose */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val perms = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= 33) {
            perms.add(Manifest.permission.READ_MEDIA_AUDIO)
            perms.add(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            perms.add(Manifest.permission.READ_EXTERNAL_STORAGE)
        }
        val needed = perms.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (needed.isNotEmpty()) {
            permissionLauncher.launch(needed.toTypedArray())
        }

        setContent {
            SoundWeaveTheme {
                SoundWeaveNavHost()
            }
        }
    }
}

@Composable
fun SoundWeaveNavHost(vm: PlayerViewModel = viewModel()) {
    val navController = rememberNavController()
    val currentTrack by vm.currentTrack.collectAsState()
    val isPlaying by vm.isPlaying.collectAsState()
    val scanState by vm.scanState.collectAsState()

    LaunchedEffect(Unit) {
        vm.connectToService()
        vm.loadLibrary()
    }

    Scaffold(
        bottomBar = {
            Column {
                MiniPlayer(
                    track = currentTrack,
                    isPlaying = isPlaying,
                    onPlayPause = vm::playPause,
                    onNext = vm::next,
                    onLike = vm::likeCurrentTrack,
                    onClick = { navController.navigate("now_playing") { launchSingleTop = true } },
                )
                NavigationBar {
                    val current = navController.currentBackStackEntryAsState().value
                    val route = current?.destination?.route

                    NavigationBarItem(
                        selected = route == "artists",
                        onClick = { navController.navigate("artists") { launchSingleTop = true } },
                        icon = { Icon(Icons.Default.Person, "Artists") },
                        label = { Text("Artists") },
                    )
                    NavigationBarItem(
                        selected = route == "songs",
                        onClick = { navController.navigate("songs") { launchSingleTop = true } },
                        icon = { Icon(Icons.Default.LibraryMusic, "Songs") },
                        label = { Text("Songs") },
                    )
                    NavigationBarItem(
                        selected = route == "playlists",
                        onClick = { navController.navigate("playlists") { launchSingleTop = true } },
                        icon = { Icon(Icons.Default.QueueMusic, "Playlists") },
                        label = { Text("Playlists") },
                    )
                    NavigationBarItem(
                        selected = route == "search",
                        onClick = { navController.navigate("search") { launchSingleTop = true } },
                        icon = { Icon(Icons.Default.Search, "Search") },
                        label = { Text("Search") },
                    )
                    NavigationBarItem(
                        selected = route == "settings",
                        onClick = { navController.navigate("settings") { launchSingleTop = true } },
                        icon = { Icon(Icons.Default.Settings, "Engine") },
                        label = { Text("Engine") },
                    )
                }
            }
        },
    ) { padding ->
        Box(modifier = Modifier.padding(padding)) {
            when (scanState) {
                is ScanState.Scanning -> {
                    Box(modifier = Modifier.fillMaxSize(), contentAlignment = androidx.compose.ui.Alignment.Center) {
                        Column(horizontalAlignment = androidx.compose.ui.Alignment.CenterHorizontally) {
                            CircularProgressIndicator()
                            Spacer(Modifier.height(16.dp))
                            Text("Scanning library...")
                        }
                    }
                }
                is ScanState.Idle -> {}
                else -> {
                    if (scanState is ScanState.BackgroundSync) {
                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    }
                    NavHost(navController, startDestination = "artists") {
                        composable("artists") {
                            ArtistsScreen(vm) { artist ->
                                navController.navigate("artist/${java.net.URLEncoder.encode(artist, "UTF-8")}")
                            }
                        }
                        composable(
                            "artist/{name}",
                            arguments = listOf(navArgument("name") { type = NavType.StringType }),
                        ) { entry ->
                            val name = java.net.URLDecoder.decode(
                                entry.arguments?.getString("name") ?: "", "UTF-8",
                            )
                            ArtistDetailScreen(name, vm, onBack = { navController.popBackStack() }) { track, queue ->
                                vm.playTrack(track, queue)
                            }
                        }
                        composable("songs") {
                            SongsScreen(vm) { track, queue -> vm.playTrack(track, queue) }
                        }
                        composable("playlists") {
                            PlaylistsScreen(vm) { id, name ->
                                navController.navigate("playlist/${java.net.URLEncoder.encode(id, "UTF-8")}/${java.net.URLEncoder.encode(name, "UTF-8")}")
                            }
                        }
                        composable(
                            "playlist/{id}/{name}",
                            arguments = listOf(
                                navArgument("id") { type = NavType.StringType },
                                navArgument("name") { type = NavType.StringType },
                            ),
                        ) { entry ->
                            val id = java.net.URLDecoder.decode(entry.arguments?.getString("id") ?: "", "UTF-8")
                            val name = java.net.URLDecoder.decode(entry.arguments?.getString("name") ?: "", "UTF-8")
                            PlaylistDetailScreen(id, name, vm, onBack = { navController.popBackStack() }) { track, queue ->
                                vm.playTrack(track, queue)
                            }
                        }
                        composable("search") {
                            SearchScreen(
                                vm,
                                onArtistClick = { artist ->
                                    navController.navigate("artist/${java.net.URLEncoder.encode(artist, "UTF-8")}")
                                },
                                onAlbumClick = { album ->
                                    navController.navigate("album/${java.net.URLEncoder.encode(album, "UTF-8")}")
                                },
                            ) { track, queue -> vm.playTrack(track, queue) }
                        }
                        composable(
                            "album/{name}",
                            arguments = listOf(navArgument("name") { type = NavType.StringType }),
                        ) { entry ->
                            val name = java.net.URLDecoder.decode(
                                entry.arguments?.getString("name") ?: "", "UTF-8",
                            )
                            AlbumDetailScreen(name, vm, onBack = { navController.popBackStack() },
                                onArtistClick = { artist ->
                                    navController.navigate("artist/${java.net.URLEncoder.encode(artist, "UTF-8")}")
                                },
                            ) { track, queue ->
                                vm.playTrack(track, queue)
                            }
                        }
                        composable("now_playing") {
                            NowPlayingScreen(vm, onBack = { navController.popBackStack() })
                        }
                        composable("settings") {
                            SettingsScreen(onBack = { navController.popBackStack() })
                        }
                    }
                }
            }
        }
    }
}
