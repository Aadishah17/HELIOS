import groovy.json.JsonOutput
import groovy.json.JsonSlurper
import java.net.URI

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
    id("org.jetbrains.kotlin.plugin.serialization")
    id("com.google.devtools.ksp")
}

fun origin(name: String, fallback: String, allowLoopback: Boolean = false): String {
    val value = providers.gradleProperty(name).orElse(providers.environmentVariable(name))
        .getOrElse(fallback).trimEnd('/')
    val uri = URI(value)
    require(uri.host != null && uri.rawPath.isEmpty() && uri.userInfo == null &&
        uri.rawQuery == null && uri.rawFragment == null &&
        (uri.scheme == "https" || (allowLoopback && uri.scheme == "http" &&
            uri.host in setOf("10.0.2.2", "127.0.0.1", "localhost")))) {
        "$name must be a secure origin without a path, credentials, query or fragment"
    }
    return value
}

val developmentApi = origin("HELIOS_DEBUG_ORIGIN", "http://10.0.2.2:8000", true)
val productionApi = origin("HELIOS_API_ORIGIN", "https://api.helios.example")
val website = URI(origin("HELIOS_WEB_ORIGIN", "https://helios.example"))
require(website.port == -1)

abstract class BundleExamples : DefaultTask() {
    @get:InputDirectory
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val contracts: DirectoryProperty

    @get:OutputDirectory abstract val destination: DirectoryProperty
    @get:Inject abstract val fs: FileSystemOperations

    @TaskAction fun bundle() {
        fs.sync {
            from(contracts) {
                include("lens-reference.png", "lens-reference.json")
                include("fixtures/locations.json", "fixtures/routes.json")
                include("fixtures/shadows.json", "fixtures/thermal.json", "fixtures/discover.json", "fixtures/point.json")
                include("fixtures/winterverse.json")
            }
            into(destination)
        }
        // MapLibre consumes GeoJSON natively. Unwrap public layers once at build time
        // instead of allocating tens of thousands of JSON nodes on every cold start.
        val layers = destination.dir("layers").get().asFile
        layers.mkdirs()
        listOf("network", "buildings").forEach { name ->
            val source = contracts.file("fixtures/$name.json").get().asFile
            val response = JsonSlurper().parse(source, "UTF-8") as Map<*, *>
            val metadata = response["meta"] as Map<*, *>
            val layer = response["data"] as Map<*, *>
            require(layer["type"] == "FeatureCollection")
            layers.resolve("$name.version").writeText(metadata["datasetVersion"] as String)
            layers.resolve("$name.geojson").writeText(JsonOutput.toJson(layer))
            if (name == "network") {
                val labels = (layer["features"] as List<*>).mapNotNull { feature ->
                    val item = feature as Map<*, *>
                    val geometry = item["geometry"] as Map<*, *>
                    val properties = item["properties"] as Map<*, *>
                    val title = properties["name"] as? String
                    if (geometry["type"] != "Polygon" || properties["kind"] != "park" || title.isNullOrBlank()) {
                        return@mapNotNull null
                    }
                    val ring = (geometry["coordinates"] as List<*>).first() as List<*>
                    fun mean(index: Int) = ring.map { ((it as List<*>)[index] as Number).toDouble() }.average()
                    mapOf("name" to title, "point" to listOf(mean(0), mean(1)), "id" to properties["id"], "kind" to "park")
                }
                layers.resolve("park-labels.json").writeText(JsonOutput.toJson(labels))
            }
        }
    }
}

androidComponents.onVariants { variant ->
    val task = tasks.register<BundleExamples>("${variant.name}PublicExamples") {
        contracts.set(rootProject.file("../contracts"))
    }
    variant.sources.assets?.addGeneratedSourceDirectory(task, BundleExamples::destination)
}

tasks.withType<Test>().configureEach {
    systemProperty("helios.contracts", rootProject.file("../contracts").absolutePath)
    inputs.dir(rootProject.file("../contracts"))
}

android {
    namespace = "dev.helios.walk"
    compileSdk = 37

    defaultConfig {
        applicationId = "dev.helios.walk"
        minSdk = 26
        targetSdk = 37
        versionCode = 1
        versionName = "1.0.0"
        manifestPlaceholders["shareHost"] = website.host
        buildConfigField("String", "SHARE_HOST", "\"${website.host}\"")
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk.abiFilters += setOf("arm64-v8a", "x86_64")
    }

    buildTypes {
        debug {
            buildConfigField("String", "API_BASE_URL", "\"$developmentApi/api/v1/\"")
        }
        release {
            buildConfigField("String", "API_BASE_URL", "\"$productionApi/api/v1/\"")
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    lint {
        abortOnError = true
        checkReleaseBuilds = true
    }

    testOptions {
        animationsDisabled = true
    }
}

ksp {
    arg("room.schemaLocation", "$projectDir/schemas")
}

dependencies {
    // The 1.13 UI artifacts require SDK 37.1. Keep this app buildable on API 37.0.
    val composeBom = platform("androidx.compose:compose-bom:2026.09.00")
    implementation(composeBom)
    androidTestImplementation(composeBom)
    implementation("androidx.core:core-ktx:1.20.0")
    implementation("androidx.core:core-splashscreen:1.2.0")
    implementation("androidx.activity:activity-compose:1.13.0")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.navigation:navigation-compose:2.10.2")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.11.1")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.11.1")
    implementation("androidx.datastore:datastore-preferences:1.3.0")
    implementation("androidx.room:room-runtime:2.8.5")
    ksp("androidx.room:room-compiler:2.8.5")

    implementation("org.maplibre.gl:android-sdk:13.8.0")
    implementation("androidx.camera:camera-camera2:1.7.0")
    implementation("androidx.camera:camera-lifecycle:1.7.0")
    implementation("androidx.camera:camera-view:1.7.0")
    implementation("com.google.zxing:core:3.5.4")
    implementation("androidx.exifinterface:exifinterface:1.4.2")

    implementation("org.jetbrains.kotlinx:kotlinx-serialization-json:1.13.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.11.0")
    implementation("com.squareup.retrofit2:retrofit:3.0.0")
    implementation("com.squareup.retrofit2:converter-kotlinx-serialization:3.0.0")
    implementation("com.squareup.okhttp3:okhttp:5.5.1")

    testImplementation("junit:junit:4.13.2")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.11.0")
    androidTestImplementation("androidx.test.ext:junit:1.3.0")
    androidTestImplementation("androidx.test:runner:1.7.0")
    androidTestImplementation("androidx.test.espresso:espresso-core:3.7.0")
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}

val lockedConfigurations = setOf(
    "debugCompileClasspath", "debugRuntimeClasspath", "releaseCompileClasspath", "releaseRuntimeClasspath",
    "debugUnitTestRuntimeClasspath", "debugAndroidTestRuntimeClasspath",
)
configurations.configureEach {
    if (name in lockedConfigurations) resolutionStrategy.activateDependencyLocking()
}

tasks.register("resolveLocks") {
    doLast {
        lockedConfigurations.forEach {
            val components = configurations.getByName(it).incoming.resolutionResult.allComponents
            logger.lifecycle("Locked $it (${components.size} components)")
        }
    }
}
