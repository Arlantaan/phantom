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
        versionCode = 55
        versionName = "0.55"
        buildConfigField("String", "APP_CHECK_DEBUG_TOKEN",
            "\"${localProps.getProperty("phantom.appcheckDebugToken", "")}\"")
    }
    buildFeatures { buildConfig = true }
    // The chat screen is the same chat as the web: copied in from the station's files at build time.
    sourceSets["main"].assets.srcDir(file("build/generated/web-chat"))
    // Kept uncompressed in the APK, so the world map is read in place, piece by piece.
    androidResources { noCompress += "pmtiles" }
}

val copyWebChat = tasks.register<Copy>("copyWebChat") {
    from("../../phantom_node/static") { include("chat.js", "chat.css", "phantom.css", "md.js", "vendor/jsQR.js", "brand/icon-192.png",
            "vendor/maplibre-gl.js", "vendor/maplibre-gl.css", "vendor/pmtiles.js", "vendor/basemaps.js", "vendor/fonts/**") }
    // The world map built into the app (towns, main roads, rivers, lakes; ~190 MB): never a blank map, anywhere,
    // with no station and no internet. Too big for git: made once with `python tools/extract_world.py 7 maps/world.pmtiles`.
    from("../../maps") { include("world.pmtiles"); into("maps"); rename { "world7.pmtiles" } }
    into(file("build/generated/web-chat/web"))
}
tasks.named("preBuild") { dependsOn(copyWebChat) }

dependencies {
    // Firebase AI Logic: the phone answers with Gemini in the cloud using its own connection.
    implementation(platform("com.google.firebase:firebase-bom:35.2.0"))
    implementation("com.google.firebase:firebase-ai")
    // App Check: every Firebase AI call carries an App Check token (required by Firebase AI Logic).
    implementation("com.google.firebase:firebase-appcheck")
    // Serves the bundled chat page from a private https origin inside the app.
    implementation("androidx.webkit:webkit:1.12.1")
    // FileProvider: the camera app saves a photo into PHANTOM's private cache.
    implementation("androidx.core:core:1.13.1")
}
