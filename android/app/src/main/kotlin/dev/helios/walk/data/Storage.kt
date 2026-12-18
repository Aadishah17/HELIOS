package dev.helios.walk.data

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import androidx.room.*
import dev.helios.walk.domain.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import java.io.ByteArrayOutputStream
import java.security.KeyStore
import java.util.zip.GZIPInputStream
import java.util.zip.GZIPOutputStream
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

@Entity(tableName = "saved", primaryKeys = ["name", "part"])
class SavedBlock(val name: String, val part: Int, val bytes: ByteArray)

@Dao
interface CacheDao {
    @Query("SELECT * FROM saved WHERE name = :name ORDER BY part")
    suspend fun read(name: String): List<SavedBlock>

    @Query("DELETE FROM saved WHERE name = :name")
    suspend fun remove(name: String)

    @Query("DELETE FROM saved")
    suspend fun clear()

    @Insert
    suspend fun insert(blocks: List<SavedBlock>)

    @Transaction
    suspend fun replace(name: String, blocks: List<SavedBlock>) {
        remove(name)
        insert(blocks)
    }
}

@Database(entities = [SavedBlock::class], version = 1, exportSchema = true)
abstract class HeliosDb : RoomDatabase() {
    abstract fun cache(): CacheDao
}

@Serializable
data class Owner(val scenarioId: String, val key: String, val createdAt: String, val shareId: String? = null,
                 val expiresAt: String? = null)

@Serializable
data class Study(
    val scene: Scenario,
    val comparison: Comparison,
    val meta: Meta,
    val sharedId: String? = null,
    val winterverse: WinterReport? = null,
    val winterMeta: Meta? = null,
    val sharedCreatedAt: String? = null,
)

@Serializable
data class ResultFor<T>(val input: String, val result: Envelope<T>)

private val Context.storage by preferencesDataStore("helios")
private val ownerField = stringPreferencesKey("owner_records_v1")
private const val BLOCK_SIZE = 256 * 1024
private const val KEY_ALIAS = "dev.helios.walk.offline.v1"

/** Capability records and the private route cache use separate authenticated contexts. */
class Vault {
    private val key: SecretKey by lazy {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey) ?: KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore",
        ).run {
            init(
                KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setKeySize(256)
                    .build(),
            )
            generateKey()
        }
    }

    fun seal(name: String, data: ByteArray): ByteArray {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key)
        cipher.updateAAD(name.toByteArray())
        check(cipher.iv.size == 12)
        return cipher.iv + cipher.doFinal(data)
    }

    fun open(name: String, blob: ByteArray): ByteArray {
        require(blob.size >= 28)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, blob, 0, 12))
        cipher.updateAAD(name.toByteArray())
        return cipher.doFinal(blob, 12, blob.size - 12)
    }
}

class OfflineStore(
    private val context: Context,
    private val dao: CacheDao,
    private val vault: Vault,
) {
    suspend inline fun <reified T> read(name: String): T? = withContext(Dispatchers.IO) {
        load(name)?.let { wire.decodeFromString<T>(it) }
    }

    suspend inline fun <reified T> write(name: String, value: T) = withContext(Dispatchers.IO) {
        persist(name, wire.encodeToString(value))
    }

    suspend inline fun <reified T> fixture(name: String): T = withContext(Dispatchers.IO) {
        wire.decodeFromString<T>(asset(name))
    }

    fun asset(name: String) = context.assets.open(name).bufferedReader().use { it.readText() }

    suspend fun load(name: String): String? {
        val parts = dao.read(name)
        if (parts.isEmpty()) return null
        val compressed = ByteArrayOutputStream()
        parts.forEachIndexed { index, item ->
            check(item.part == index)
            compressed.write(vault.open("$name/$index/${parts.size}", item.bytes))
        }
        return GZIPInputStream(compressed.toByteArray().inputStream()).bufferedReader().use { it.readText() }
    }

    suspend fun persist(name: String, value: String) {
        val compressed = ByteArrayOutputStream()
        GZIPOutputStream(compressed).bufferedWriter().use { it.write(value) }
        val data = compressed.toByteArray()
        require(data.size <= 8 * 1024 * 1024)
        // Chunks keep even a dense neighbourhood below Android's cursor-window row limit.
        val count = (data.size + BLOCK_SIZE - 1) / BLOCK_SIZE
        dao.replace(name, List(count) { index ->
            val start = index * BLOCK_SIZE
            val part = data.copyOfRange(start, minOf(data.size, start + BLOCK_SIZE))
            SavedBlock(name, index, vault.seal("$name/$index/$count", part))
        })
    }

    suspend fun clear() = dao.clear()

    private fun decodeOwners(value: String?): List<Owner> {
        if (value == null) return emptyList()
        val data = vault.open(ownerField.name, Base64.decode(value, Base64.NO_WRAP))
        return wire.decodeFromString(data.decodeToString())
    }

    suspend fun owners(): List<Owner> = withContext(Dispatchers.IO) {
        decodeOwners(context.storage.data.first()[ownerField])
    }

    suspend fun updateOwners(transform: (List<Owner>) -> List<Owner>): List<Owner> = withContext(Dispatchers.IO) {
        var current = emptyList<Owner>()
        context.storage.edit { prefs ->
            current = transform(decodeOwners(prefs[ownerField]))
            if (current.isEmpty()) {
                prefs.remove(ownerField)
            } else {
                val sealed = vault.seal(ownerField.name, wire.encodeToString(current).toByteArray())
                prefs[ownerField] = Base64.encodeToString(sealed, Base64.NO_WRAP)
            }
        }
        current
    }
}
