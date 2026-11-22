import java.util.Properties

plugins {
    id("com.android.application")
}

// Local, git-ignored secrets: the App Check debug token registered in the Firebase console.
val localProps = Properties().apply {
    rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

android {
    namespace = "org.phantom.app"
    compileSdk = 35
    defaultConfig {
        applicationId = "org.phantom.app"
        minSdk = 24          // Android 7.0+: the cheap phones PHANTOM is for (and the Nox test device, 7.1)
        targetSdk = 35
        versionCode = 59
        versionName = "0.59"
        buildConfigField("String", "APP_CHECK_DEBUG_TOKEN",
            // `-Plab`: a build with no token at all, safe to install on remote test-lab phones.
            "\"${if (project.hasProperty("lab")) "" else localProps.getProperty("phantom.appcheckDebugToken", "")}\"")
    }
    buildFeatures { buildConfig = true }
    // The chat screen is the same chat as the web: copied in from the station's files at build time.
    sourceSets["main"].assets.srcDir(file("build/generated/web-chat"))
    // Kept uncompressed in the APK, so the world map is read in place, piece by piece.
    androidResources { noCompress += "pmtiles" }
}

val copyWebChat = tasks.register<Copy>("copyWebChat") {
    from("../../phantom_node/static") { include("chat.js", "chat.css", "phantom.css", "md.js", "vendor/jsQR.js", "brand/icon-192.png",
            "vendor/maplibre-gl.js", "vendor/maplibre-gl.css", "vendor/pmtiles.js", "vendor/basemaps.js", "vendor/fonts/**",
            // the small world map inside the app (countries, coastlines, cities; 15 MB): never a blank map
            "maps/world5.pmtiles") }
    // The full world map (towns, main roads, rivers; ~190 MB) comes from a station over Wi-Fi Direct, in
    // resumable pieces. `-PbigWorld` builds it into the APK instead (made with tools/extract_world.py 7).
    if (project.hasProperty("bigWorld")) from("../../maps") { include("world.pmtiles"); into("maps"); rename { "world7.pmtiles" } }
    into(file("build/generated/web-chat/web"))
}
tasks.named("preBuild") { dependsOn(copyWebChat) }

dependencies {
    // Firebase AI Logic: the phone answers with Gemini in the cloud using its own connection.
    implementation(platform("com.google.firebase:firebase-bom:35.2.0"))
    implementation("com.google.firebase:firebase-ai:18.2.0")
    // Gemini Nano on the phone itself (hybrid inference, experimental): on-device first where the phone has it.
    implementation("com.google.firebase:firebase-ai-ondevice:16.0.0-beta08")
    // App Check: every Firebase AI call carries an App Check token (required by Firebase AI Logic).
    implementation("com.google.firebase:firebase-appcheck")
    // Serves the bundled chat page from a private https origin inside the app.
    implementation("androidx.webkit:webkit:1.12.1")
    // FileProvider: the camera app saves a photo into PHANTOM's private cache.
    implementation("androidx.core:core:1.13.1")
}
