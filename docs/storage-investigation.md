# Sugoi Android storage investigation

## Current baseline

- Repository input is an extracted APK payload, not an Android Studio/Gradle source project.
- Android package: `com.zky.zscripter`.
- The app contains two DEX files and ARM64 native libraries, including the shared engine/JNI libraries.
- The manifest sets `android:extractNativeLibs="false"`; native `.so` files must remain uncompressed and correctly aligned in rebuilt APKs.
- GitHub Actions now reconstructs the APK from `app/`, stores native libraries without compression, aligns and signs it, verifies the signature/alignment, and uploads it as an artifact.
- The workflow also decodes the APK with Apktool and JADX as a separate investigation artifact.

## Why folder imports request so much storage

The APK already uses Android's Storage Access Framework (SAF) for selected content. `MainActivity` persists URI permissions when the picker grants them.

The folder-import path does not keep the selected folder as the game library. It currently:

1. Creates a temporary directory under the app-managed `saf-staging` directory.
2. Calls `wa1.a(...)` to enumerate and validate the selected SAF tree.
3. Runs `wa1.d(...)` to check available space against the measured folder size plus a 256 MiB safety margin.
4. Calls `s73.H(...)` to recursively copy the SAF tree into an ordinary `File` directory under staging.
5. Passes that staged filesystem path into the subsequent import pipeline.

The storage preflight is therefore not just an unnecessary permission prompt: the current import architecture intentionally materializes a normal filesystem copy before engine detection/import.

## Compatibility constraint

The runtime is not purely a document-provider client. The app passes ordinary filesystem paths into its native engine/JNI layer, and the manifest/native libraries show that many engines depend on normal path-based file access. A SAF `content://` URI cannot simply be substituted for a filesystem path.

A real no-copy library mode must therefore provide a filesystem-compatible access strategy for every supported engine, including read/write behavior for saves, caches, patches, and engines that expect random access or native POSIX file APIs. Removing the free-space check alone would only defer failure until the staging copy runs out of space.

## Safe implementation direction

- Preserve the existing copy/import path as a compatibility fallback.
- Investigate a separate linked-folder mode only where the selected storage provider and runtime can support it safely.
- Keep the original source untouched; do not silently move or delete user game files.
- Do not mark a game as linked until persisted access, launch, save/write, relaunch, and permission-revocation behavior have been tested.
- Avoid broad all-files permission or symlink-based shortcuts as a blanket fix: they change the app's security model and may fail for some providers/devices or distribution policies.

## Build artifact caveats

The CI APK is a development reconstruction signed with a temporary CI key. It is useful for packaging checks, but it will not update an already-installed copy signed with the original developer key. A stable release requires a user-controlled signing keystore stored as GitHub Actions secrets.


## Copy/paste investigation

- The decoded resources contain a localized generic `zs_ui_common_copy` label. Its inspected call site is a text-selection/copy action in the UI toolkit, not evidence of a game-file copy operation.
- The decoded app code also contains standard Android text paste handling and paste controls for text-entry fields (for example, direct-URL entry). These are separate from copying or pasting game files.
- No dedicated game-file paste workflow has been established from the inspected strings and call sites so far. A reliable fix needs the exact screen/action where copy or paste fails; changing generic clipboard handling would risk breaking normal text fields without addressing file operations.

## Current verified artifact

- Workflow run `47206163595` completed successfully on branch `work/storage-access-and-apk-build`.
- The uploaded APK archive was downloaded and inspected: the APK ZIP integrity test passed, it contains both DEX files and 17 ARM64 native libraries, and all 17 native libraries are stored uncompressed as required by the manifest's `extractNativeLibs=false` setting.
- GitHub Actions also completed the signing verification and `zipalign -c` checks. This confirms packaging integrity, not runtime behavior on a physical device.
