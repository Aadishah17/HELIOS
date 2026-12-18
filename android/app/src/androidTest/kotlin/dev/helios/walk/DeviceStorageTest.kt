package dev.helios.walk

import androidx.room.Room
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.helios.walk.data.*
import dev.helios.walk.ui.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import kotlin.random.Random

@RunWith(AndroidJUnit4::class)
class DeviceStorageTest {
    private val context get() = InstrumentationRegistry.getInstrumentation().targetContext

    @Test fun encryptedChunksAuthenticateOrderingRejectTamperAndClear() {
        val db = Room.inMemoryDatabaseBuilder(context, HeliosDb::class.java).build()
        try {
            val vault = Vault()
            val raw = "Mock measurement".encodeToByteArray()
            val sample = vault.seal("test", raw)
            assertFalse(sample.contentEquals(vault.seal("test", raw)))
            assertArrayEquals(raw, vault.open("test", sample))
            assertTrue(runCatching { vault.open("another", sample) }.isFailure)
            sample[sample.lastIndex] = (sample.last().toInt() xor 1).toByte()
            assertTrue(runCatching { vault.open("test", sample) }.isFailure)
            val cache = OfflineStore(context, db.cache(), vault)
            val random = Random(17)
            val payload = CharArray(490_000) { random.nextInt(35, 126).toChar() }.concatToString()
            runBlocking {
                cache.write("test", payload)
                val blocks = db.cache().read("test")
                assertTrue(blocks.size > 1)
                assertTrue(blocks.all { it.bytes.size <= 256 * 1024 + 28 })
                check(payload == cache.read<String>("test"))
                cache.write("test", "updated")
                assertEquals("updated", cache.read<String>("test"))
                cache.clear()
                assertNull(cache.read<String>("test"))
            }
        } finally {
            db.close()
        }
    }

    @Test fun boundedDecodeAndNativeQrRoundTrip() {
        val photo = context.assets.open("lens-reference.png").use { decodePhoto(it, "image/png") }
        assertEquals(1000, photo.width)
        assertEquals(720, photo.height)
        assertNull(readQr(photo.bitmap))
        val sample = "https://helios.example/share#non-capability-for-decoder-test"
        check(readQr(makeQr(sample)) == sample)
        assertThrows(IllegalArgumentException::class.java) {
            context.assets.open("lens-reference.png").use { decodePhoto(it, "image/jpeg") }
        }
        assertThrows(IllegalArgumentException::class.java) { decodePhoto("bad image".byteInputStream()) }
    }
}
