# RepoFerry for Android

Kotlin + Jetpack Compose. Same stage model as the desktop engine: resumable, pausable, cancellable, no duplicate issues.
Git history is migrated on-device with JGit; long jobs run in a foreground service with a progress notification.
Tokens are stored in EncryptedSharedPreferences (Android Keystore).

## Build
1. Install Android Studio (Koala or newer) with JDK 17 and Android SDK 34.
2. Open the `android/` folder. Let Gradle sync (Studio creates the Gradle wrapper automatically).
3. Run on a device/emulator (Android 8.0+), or build an APK: **Build → Build APK(s)**, or `./gradlew assembleDebug`
   (after Studio generated the wrapper, or run `gradle wrapper --gradle-version 8.7` once).
4. Unit tests: `./gradlew test`.

## CI
The GitHub Actions workflow in `.github/workflows/build.yml` builds `RepoFerry-android-debug.apk` automatically.

## Use
Settings → add a personal access token (`repo` scope, plus `read:org` for organizations) for the source and destination,
then Migrate → follow the six steps. Watch progress in Monitor; logs and reports are under History.

## Notes
- Phones are limited in storage/battery: very large repositories are better migrated from the desktop app.
- Same limitations as desktop: PRs become issues, reviews/discussions unsupported, release assets not copied.
- Not yet compiled in the authoring environment (no Android SDK there): if Gradle reports a version mismatch, bump the
  versions in `build.gradle.kts` / `app/build.gradle.kts`.
