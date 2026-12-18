package dev.helios.walk

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.lifecycle.createSavedStateHandle
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import dev.helios.walk.ui.HeliosTheme
import dev.helios.walk.ui.Shell
import dev.helios.walk.ui.Studio

internal const val LAN_PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK"

internal fun Context.permitsApi() = !BuildConfig.DEBUG || Build.VERSION.SDK_INT < 37 ||
    !BuildConfig.API_BASE_URL.startsWith("http://10.0.2.2:") ||
    checkSelfPermission(LAN_PERMISSION) == PackageManager.PERMISSION_GRANTED

class MainActivity : ComponentActivity() {
    internal val studio: Studio by viewModels {
        viewModelFactory {
            initializer {
                val app = application as HeliosApp
                Studio(app.repository, createSavedStateHandle(), app::permitsApi)
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        super.onCreate(savedInstanceState)
        val dark = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = dark, navigationBarStyle = dark)
        if (Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false)
        else window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        if (savedInstanceState == null) handle(intent)
        setContent { HeliosTheme { Shell(studio) } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handle(intent)
    }

    private fun handle(incoming: Intent) {
        if (incoming.action == Intent.ACTION_VIEW) {
            studio.openCode(incoming.dataString.orEmpty())
            setIntent(Intent(this, MainActivity::class.java))
        }
    }
}
