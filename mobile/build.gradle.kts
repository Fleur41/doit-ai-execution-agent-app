buildscript {
    // The Android plugin compiles Kotlin itself. This picks the compiler version it uses.
    dependencies { classpath(libs.kotlin.gradle) }
}
plugins {
    alias(libs.plugins.android) apply false
    alias(libs.plugins.compose) apply false
    alias(libs.plugins.serialization) apply false
}
