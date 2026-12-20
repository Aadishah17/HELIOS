package dev.helios.walk.data

import dev.helios.walk.domain.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import retrofit2.HttpException
import java.io.IOException
import java.net.SocketTimeoutException

class VersionMismatch : Exception()
class OfflineOnly : IOException()
class InvalidLink : Exception()

fun failureText(error: Throwable): String = when (error) {
    is VersionMismatch -> "This walk needs a different map or model version. Keep the saved result or reset the demo."
    is InvalidLink -> "That share code is invalid. Use the complete Helios link or its 43-character code."
    is OfflineOnly -> "This result is not stored on this phone. Reconnect and try again."
    is SocketTimeoutException -> "The calculation timed out. Retry or open the last saved walk."
    is IOException -> "Cannot reach the service. Check the connection and retry. Cached walks remain available."
    is HttpException -> when (error.code()) {
        401, 403 -> "Access denied. Use the owner device or ask for a fresh share."
        404, 410 -> "No active result found. Recheck the input or request a new share code."
        409 -> "This snapshot uses a different version. Reset to the current demo or ask for a new link."
        429 -> "Too many calculations. Wait a moment before retrying."
        in 400..499 -> runCatching {
            wire.decodeFromString<Problem>(error.response()?.errorBody()?.string().orEmpty()).error.message
        }.getOrDefault("Check the selected points and measurements, then try again.")
        else -> "The service could not finish the calculation. Try again shortly."
    }
    else -> "This result could not be read. Try again or reset the demo."
}

enum class Origin { Live, Cache, Example }
data class Display<T>(val value: T, val origin: Origin)
data class Geography(val buildings: String, val network: String, val version: String)

@Serializable
data class CachedWalk(val catalog: Envelope<Areas>, val study: Study) {
    fun compatible(): Boolean {
        val area = catalog.data.areas.singleOrNull() ?: return false
        return study.scene.matches(area) && area.datasetVersion == catalog.meta.datasetVersion &&
            study.meta.modelVersion == catalog.meta.modelVersion &&
            study.meta.datasetVersion == catalog.meta.datasetVersion &&
            study.meta.scenarioVersion == catalog.meta.scenarioVersion && study.comparison.routes.isNotEmpty() &&
            (study.winterverse == null || study.winterverse.matches(study.scene, study.comparison))
    }
}

// Keep the existing demo slots, and one bounded set for the latest custom walk.
// Never include a coordinate or user-selected area ID in a plaintext Room key.
fun cacheSlot(areaId: String, name: String) = if (areaId == DEMO_AREA_ID) name else "delhi-$name"

suspend fun <T> safely(action: suspend () -> T): T? = try {
    action()
} catch (cancelled: CancellationException) {
    throw cancelled
} catch (_: Exception) {
    null
}

class Repository(val api: Api, val cache: OfflineStore) {
    suspend fun demo(): Pair<Envelope<Areas>, Study> {
        val areas = cache.fixture<Envelope<Areas>>("fixtures/locations.json")
        val route = cache.fixture<Envelope<Comparison>>("fixtures/routes.json")
        require(areas.meta.datasetVersion == route.meta.datasetVersion)
        require(areas.meta.modelVersion == route.meta.modelVersion)
        val scenario = areas.data.areas.first().initialScenario()
        val winter = safely { cache.fixture<Envelope<WinterReport>>("fixtures/winterverse.json") }
            ?.takeIf { it.meta.datasetVersion == route.meta.datasetVersion && it.meta.modelVersion == route.meta.modelVersion &&
                it.data.matches(scenario, route.data) }
        return areas to Study(scenario, route.data, route.meta, winterverse = winter?.data, winterMeta = winter?.meta)
    }

    suspend fun catalog(id: String): Envelope<Areas> {
        val result = api.areas(areaQuery(id))
        val area = result.data.areas.singleOrNull() ?: throw VersionMismatch()
        if (area.areaId != id || area.datasetVersion != result.meta.datasetVersion) throw VersionMismatch()
        return result
    }

    suspend fun lastWalk(): CachedWalk? {
        if (safely { cache.read<Boolean>("latest-is-delhi") } == true) {
            val custom = safely { cache.read<CachedWalk>("delhi-study") }
            if (custom?.compatible() == true) return custom
        }
        val study = cache.read<Study>("study") ?: return null
        val catalog = cache.read<Envelope<Areas>>("locations") ?: return null
        return CachedWalk(catalog, study).takeIf { it.compatible() }
    }

    suspend fun rememberWalk(catalog: Envelope<Areas>, study: Study) {
        val saved = CachedWalk(catalog, study)
        if (!saved.compatible()) throw VersionMismatch()
        val custom = study.scene.walk.areaId != DEMO_AREA_ID
        if (custom) {
            cache.write("delhi-study", saved)
        } else {
            cache.write("locations", catalog)
            cache.write("study", study)
        }
        cache.write("latest-is-delhi", custom)
    }

    suspend fun geography(area: Area, live: Boolean): Geography = withContext(Dispatchers.IO) {
        val version = area.datasetVersion
        val query = areaQuery(area.areaId)
        suspend fun readLayer(
            name: String,
            fetch: suspend (String?) -> Envelope<JsonObject>,
        ): String {
            if (query == null && safely { cache.asset("layers/$name.version") } == version) {
                return cache.asset("layers/$name.geojson")
            }
            val key = cacheSlot(area.areaId, name)
            val stored = safely { cache.read<Envelope<JsonObject>>(key) }
            if (stored?.meta?.datasetVersion == version) return stored.data.toString()
            if (!live) throw OfflineOnly()
            val response = fetch(query)
            if (response.meta.datasetVersion != version) throw VersionMismatch()
            safely { cache.write(key, response) }
            return response.data.toString()
        }
        Geography(readLayer("buildings", api::buildings), readLayer("network", api::network), version)
    }

    suspend inline fun <reified Q, reified T> overlay(
        name: String,
        input: Q,
        catalog: Meta,
        live: Boolean,
        fetch: suspend (Q) -> Envelope<T>,
    ): Display<Envelope<T>> {
        val key = wire.encodeToString(input)
        val match: (Meta) -> Boolean = {
            it.datasetVersion == catalog.datasetVersion && it.modelVersion == catalog.modelVersion
        }
        if (live) {
            try {
                val response = fetch(input)
                if (!match(response.meta)) throw VersionMismatch()
                currentCoroutineContext().ensureActive()
                safely { cache.write(name, ResultFor(key, response)) }
                return Display(response, Origin.Live)
            } catch (_: IOException) {
                currentCoroutineContext().ensureActive()
            }
        }
        val saved = cache.read<ResultFor<T>>(name)
        if (saved?.input == key && match(saved.result.meta)) return Display(saved.result, Origin.Cache)
        throw OfflineOnly()
    }

    suspend fun saveAndShare(scene: Scenario, includeLocation: Boolean): NewShare {
        val saved = api.save(scene).data
        val owner = Owner(saved.snapshot.id, saved.ownerKey, saved.snapshot.createdAt)
        // Persist the deletion capability first, even if the second network operation fails.
        cache.updateOwners { listOf(owner) + it }
        val result = api.share(owner.scenarioId, "Bearer ${owner.key}", ShareOptions(includeLocation = includeLocation)).data
        cache.updateOwners { records ->
            records.map {
                if (it == owner) owner.copy(shareId = result.shareId, expiresAt = result.expiresAt) else it
            }
        }
        return result
    }

    suspend fun remove(owner: Owner, entireSnapshot: Boolean) {
        val result = if (entireSnapshot) {
            api.delete(owner.scenarioId, "Bearer ${owner.key}")
        } else {
            api.revoke(requireNotNull(owner.shareId), "Bearer ${owner.key}")
        }
        if (!result.isSuccessful && result.code() !in setOf(404, 410)) throw HttpException(result)
        cache.updateOwners { records ->
            if (entireSnapshot) records - owner
            else records.map { if (it == owner) it.copy(shareId = null, expiresAt = null) else it }
        }
    }
}
