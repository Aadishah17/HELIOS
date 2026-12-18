package dev.helios.walk

import android.app.Application
import androidx.room.Room
import dev.helios.walk.data.HeliosDb
import dev.helios.walk.data.OfflineStore
import dev.helios.walk.data.Repository
import dev.helios.walk.data.Vault
import dev.helios.walk.data.newApi
import org.maplibre.android.MapLibre

class HeliosApp : Application() {
    val repository by lazy {
        val db = Room.databaseBuilder(this, HeliosDb::class.java, "helios.db").build()
        Repository(newApi(), OfflineStore(this, db.cache(), Vault()))
    }

    override fun onCreate() {
        super.onCreate()
        MapLibre.getInstance(this)
    }
}
