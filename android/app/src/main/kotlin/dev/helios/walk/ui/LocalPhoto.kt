package dev.helios.walk.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.exifinterface.media.ExifInterface
import com.google.zxing.BinaryBitmap
import com.google.zxing.LuminanceSource
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.ReaderException
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import java.io.ByteArrayOutputStream
import java.io.InputStream

const val PHOTO_LIMIT = 12 * 1024 * 1024
private val formats = setOf("image/jpeg", "image/png", "image/webp")

/** This class is deliberately not parcelable. Pixels and picker handles never enter SavedState or Room. */
class LocalPhoto(
    val bitmap: Bitmap,
    val width: Int,
    val height: Int,
    val turns: Int,
    val mirrored: Boolean,
)

fun readPhoto(context: Context, uri: Uri): LocalPhoto {
    require(uri.scheme == "content")
    val mimeType = context.contentResolver.getType(uri)
    require(mimeType in formats)
    return requireNotNull(context.contentResolver.openInputStream(uri)).use { decodePhoto(it, mimeType) }
}

fun decodePhoto(input: InputStream, mimeType: String? = null, cameraRotation: Int? = null): LocalPhoto {
    val output = ByteArrayOutputStream()
    val buffer = ByteArray(16384)
    while (true) {
        val count = input.read(buffer)
        if (count < 0) break
        require(count > 0 && output.size() + count <= PHOTO_LIMIT)
        output.write(buffer, 0, count)
    }
    val data = output.toByteArray()
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
    require(bounds.outMimeType in formats && (mimeType == null || mimeType == bounds.outMimeType))
    val width = bounds.outWidth
    val height = bounds.outHeight
    require(width in 1..8192 && height in 1..8192 && width.toLong() * height <= 24_000_000)
    val options = BitmapFactory.Options().apply {
        inSampleSize = 1
        while (maxOf(width, height) / inSampleSize > 2048) inSampleSize *= 2
    }
    val bitmap = requireNotNull(BitmapFactory.decodeByteArray(data, 0, data.size, options))
    // Consult only orientation. Dates and locations always come from explicit user input.
    val exif = if (cameraRotation == null) runCatching { ExifInterface(data.inputStream()) }.getOrNull() else null
    val turns = (cameraRotation ?: exif?.rotationDegrees ?: 0) / 90
    return LocalPhoto(bitmap, width, height, turns, exif?.isFlipped == true)
}

fun readQr(source: LuminanceSource): String? = try {
    QRCodeReader().decode(BinaryBitmap(HybridBinarizer(source))).text
} catch (_: ReaderException) {
    null
}

fun readQr(bitmap: Bitmap): String? {
    val pixels = IntArray(bitmap.width * bitmap.height)
    bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
    return readQr(RGBLuminanceSource(bitmap.width, bitmap.height, pixels))
}
