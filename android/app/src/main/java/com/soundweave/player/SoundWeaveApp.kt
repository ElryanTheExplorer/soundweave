package com.soundweave.player

import android.app.Application
import com.soundweave.player.data.db.SoundWeaveDatabase

class SoundWeaveApp : Application() {
    val database by lazy { SoundWeaveDatabase.get(this) }
}
