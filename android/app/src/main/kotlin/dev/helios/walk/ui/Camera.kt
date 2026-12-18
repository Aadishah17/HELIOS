package dev.helios.walk.ui

import android.Manifest.permission.CAMERA
import android.content.pm.PackageManager.PERMISSION_GRANTED
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.view.CameraController
import androidx.camera.view.LifecycleCameraController
import androidx.camera.view.PreviewView
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.currentStateAsState
import com.google.zxing.PlanarYUVLuminanceSource
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

@Composable
fun PhotoPicker(label: String, onError: (String) -> Unit, onPhoto: (LocalPhoto) -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(false) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) scope.launch {
            loading = true
            try {
                onPhoto(withContext(Dispatchers.IO) { readPhoto(context, uri) })
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                onError("Choose a readable JPEG, PNG or WebP up to 12 MiB, 24 megapixels and 8192 px per side.")
            } finally {
                loading = false
            }
        }
    }
    OutlinedButton(
        enabled = !loading,
        modifier = Modifier.heightIn(min = 48.dp),
        onClick = { launcher.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
    ) {
        Mark(Glyph.Gallery)
        Spacer(Modifier.width(8.dp))
        Text(if (loading) "Reading…" else label)
    }
}

private fun readFrame(image: ImageProxy): String? {
    val plane = image.planes.first()
    val width = image.width
    val height = image.height
    if (width !in 1..4096 || height !in 1..4096) return null
    val data = ByteArray(width * height)
    val buffer = plane.buffer.duplicate()
    val offset = buffer.position()
    for (row in 0 until height) {
        val start = offset + row * plane.rowStride
        if (plane.pixelStride == 1) {
            buffer.position(start)
            buffer.get(data, row * width, width)
        } else {
            for (column in 0 until width) data[row * width + column] = buffer.get(start + column * plane.pixelStride)
        }
    }
    return readQr(PlanarYUVLuminanceSource(data, width, height, 0, 0, width, height, false))
}

@Composable
fun CameraDialog(
    scan: Boolean,
    close: () -> Unit,
    onCode: (String) -> Unit = {},
    onPhoto: (LocalPhoto) -> Unit = {},
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var allowed by remember { mutableStateOf(context.checkSelfPermission(CAMERA) == PERMISSION_GRANTED) }
    var asked by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        allowed = ok
        asked = true
    }
    LaunchedEffect(Unit) { if (!allowed) permission.launch(CAMERA) }

    Dialog(
        onDismissRequest = close,
        properties = DialogProperties(usePlatformDefaultWidth = false, securePolicy = SecureFlagPolicy.SecureOn),
    ) {
        Column(
            Modifier.fillMaxSize().background(Ink).safeDrawingPadding().padding(16.dp),
            horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (scan) "Scan a HELIOS link" else "Capture a shadow",
                    modifier = Modifier.weight(1f), style = MaterialTheme.typography.titleLarge,
                )
                Tool(Glyph.Close, "Close camera", onClick = close)
            }
            if (!allowed) {
                Spacer(Modifier.weight(1f))
                if (asked) {
                    Note("Camera access denied. You can choose a picture or return to manual entry.", Dawn)
                    TextButton({ permission.launch(CAMERA) }) { Text("Request camera access") }
                }
                Spacer(Modifier.weight(1f))
            } else CameraPreview(scan, onCode, onPhoto, onError = { error = it })
            error?.let { Note(it, Warning) }
            if (scan) PhotoPicker("Choose QR image", { error = it }) { photo ->
                scope.launch {
                    val decoded = withContext(Dispatchers.Default) { readQr(photo.bitmap) }
                    if (decoded == null) error = "No readable QR code. Try a clearer image or enter the code."
                    else onCode(decoded)
                }
            } else if (!allowed) PhotoPicker("Choose photo", { error = it }, onPhoto)
            TextButton(close) { Text(if (scan) "Enter a code instead" else "Back to Lens") }
        }
    }
}

@Composable
private fun ColumnScope.CameraPreview(
    scan: Boolean, onCode: (String) -> Unit, onPhoto: (LocalPhoto) -> Unit, onError: (String) -> Unit,
) {
    val owner = LocalLifecycleOwner.current
    val life by owner.lifecycle.currentStateAsState()
    val context = LocalContext.current
    val main = remember(context) { ContextCompat.getMainExecutor(context) }
    val latestPhoto by rememberUpdatedState(onPhoto)
    val latestCode by rememberUpdatedState(onCode)
    var capture by remember { mutableStateOf<(() -> Unit)?>(null) }
    var processing by remember { mutableStateOf(false) }
    if (life == Lifecycle.State.RESUMED) {
        val preview = remember(context) {
            PreviewView(context).apply { implementationMode = PreviewView.ImplementationMode.COMPATIBLE }
        }
        AndroidView(factory = { preview }, modifier = Modifier.fillMaxWidth().weight(1f))
        DisposableEffect(owner, preview) {
            val live = AtomicBoolean(true)
            val dispatched = AtomicBoolean(false)
            val worker = Executors.newSingleThreadExecutor()
            val fallback = "The rear camera is unavailable. Choose an image or use manual entry."
            val failed = "Couldn’t take this photo. Try another image."
            val controller = runCatching { LifecycleCameraController(context) }.getOrNull()
            try {
                requireNotNull(controller)
                controller.setEnabledUseCases(if (scan) CameraController.IMAGE_ANALYSIS else CameraController.IMAGE_CAPTURE)
                if (scan) controller.setImageAnalysisAnalyzer(worker) { frame ->
                    try {
                        val code = if (dispatched.get()) null else runCatching { readFrame(frame) }.getOrNull()
                        if (code != null && dispatched.compareAndSet(false, true)) {
                            main.execute { if (live.get()) latestCode(code) }
                        }
                    } finally {
                        frame.close()
                    }
                }
                preview.controller = controller
                controller.bindToLifecycle(owner)
                val init = controller.initializationFuture
                init.addListener({
                    if (live.get()) {
                        try {
                            init.get()
                            if (!scan) capture = {
                                processing = true
                                try {
                                    controller.takePicture(worker, object : ImageCapture.OnImageCapturedCallback() {
                                        override fun onCaptureSuccess(image: ImageProxy) {
                                            val result = try {
                                                val bytes = image.planes.first().buffer
                                                require(bytes.remaining() in 1..PHOTO_LIMIT)
                                                val data = ByteArray(bytes.remaining())
                                                bytes.get(data)
                                                decodePhoto(data.inputStream(), "image/jpeg", image.imageInfo.rotationDegrees)
                                            } catch (_: Exception) {
                                                null
                                            } finally {
                                                image.close()
                                            }
                                            main.execute {
                                                if (live.get()) {
                                                    processing = false
                                                    if (result != null) latestPhoto(result) else onError(failed)
                                                }
                                            }
                                        }
                                        override fun onError(exception: ImageCaptureException) {
                                            main.execute { if (live.get()) { processing = false; onError(failed) } }
                                        }
                                    })
                                } catch (_: RuntimeException) {
                                    processing = false
                                    onError(failed)
                                }
                            }
                        } catch (_: Exception) {
                            onError(fallback)
                        }
                    }
                }, main)
            } catch (_: RuntimeException) {
                onError(fallback)
            }
            onDispose {
                live.set(false)
                capture = null
                processing = false
                controller?.clearImageAnalysisAnalyzer()
                preview.controller = null
                controller?.unbind()
                worker.shutdown()
            }
        }
    } else Spacer(Modifier.weight(1f))
    Note(if (scan) "Fit the whole square in view. Scanning happens on this device."
        else "Include the upright object, shadow and all four corners of a known level rectangle.")
    if (!scan) Primary(
        if (processing) "Taking photo…" else "Take photo", Glyph.Camera, enabled = capture != null && !processing,
    ) { capture?.invoke() }
}
