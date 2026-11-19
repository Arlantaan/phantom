plugins {
    id("com.android.application") version "9.2.1" apply false
    // Firebase AI is built with Kotlin 2.4; AGP's built-in Kotlin uses the plugin version on this classpath.
    id("org.jetbrains.kotlin.android") version "2.4.0" apply false
}
