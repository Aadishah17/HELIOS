package dev.helios.walk.data

import dev.helios.walk.BuildConfig
import dev.helios.walk.domain.*
import kotlinx.serialization.json.JsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Response
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.http.*
import java.util.concurrent.TimeUnit

/** Redirects are disabled so a deployment cannot redirect capability bodies to another host. */
fun newApi(): Api {
    val http = OkHttpClient.Builder()
        .connectTimeout(6, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .callTimeout(30, TimeUnit.SECONDS)
        .retryOnConnectionFailure(false)
        .followRedirects(false)
        .followSslRedirects(false)
        .build()
    return Retrofit.Builder()
        .baseUrl(BuildConfig.API_BASE_URL)
        .client(http)
        .addConverterFactory(wire.asConverterFactory("application/json".toMediaType()))
        .build()
        .create(Api::class.java)
}

interface Api {
    @GET("locations") suspend fun areas(): Envelope<Areas>
    @GET("geography/buildings") suspend fun buildings(): Envelope<JsonObject>
    @GET("geography/network") suspend fun network(): Envelope<JsonObject>
    @POST("routes/compare") suspend fun compare(@Body walk: Walk): Envelope<Comparison>
    @POST("shadows/calculate") suspend fun shadows(@Body scene: Scene): Envelope<Shadows>
    @POST("thermal/point") suspend fun point(@Body request: PointRequest): Envelope<PointResult>
    @POST("thermal/grid") suspend fun grid(@Body request: GridRequest): Envelope<Grid>
    @POST("thermal/discover") suspend fun discover(@Body request: DiscoverRequest): Envelope<Discovery>
    @POST("lens/estimate") suspend fun estimate(@Body input: LensInput): Envelope<LensResult>
    @POST("simulation/winterverse") suspend fun winterverse(@Body request: WinterRequest): Envelope<WinterReport>
    @POST("scenarios") suspend fun save(@Body scene: Scenario): Envelope<NewSnapshot>

    @POST("scenarios/{id}/shares")
    suspend fun share(
        @Path("id") id: String,
        @Header("Authorization") owner: String,
        @Body options: ShareOptions,
    ): Envelope<NewShare>

    @POST("shares/resolve") suspend fun resolve(@Body token: Token): Envelope<Snapshot>

    @DELETE("shares/{shareId}")
    suspend fun revoke(
        @Path("shareId") id: String,
        @Header("Authorization") owner: String,
    ): Response<Unit>

    @DELETE("scenarios/{id}")
    suspend fun delete(
        @Path("id") id: String,
        @Header("Authorization") owner: String,
    ): Response<Unit>
}
