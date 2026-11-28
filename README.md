# Cyberface Porter (prototype)

Android-first Python/Kivy app scaffold for investigating and eventually porting cyberface assets between NBA 2K14 and NBA 2K20 Mobile.

## Current status (v0.5)
- Open any file via the Android document picker (originals are never modified)
- Header-agnostic scan: finds raw DDS, zlib streams (incl. zlib-wrapped DDS) and PNG, with exact byte spans
- Texture list, preview (pure-Python DXT1/3/5 + RGBA32 decoder), extract to .dds
- Replace a texture from a .dds or .png (same dimensions/format/mips so the container size is unchanged)
- Port: convert all textures to a chosen max size/format; save a patched IFF (only if it fits) and/or a ZIP of loose DDS files
- Validate: re-scan and check every texture
- NOT done: meshes/other data, and writing the real NBA 2K20 Mobile container. That needs a sample file of that format.

## Build APK with GitHub Actions
1. Create a GitHub repository and upload this project so that `buildozer.spec`, `main.py` and `.github/` sit at the **repository root** (the `.github` folder must be at the root or Actions will not run).
2. Push to `main`, or open **Actions → Build Android APK → Run workflow**.
3. Download the generated APK from the workflow run's Artifacts section.

## Local build
Install Buildozer, then run `buildozer android debug` in the project directory.

## Roadmap
1. Reverse/identify IFF container and resource table using documented or validated format information.
2. Add safe parser and preview/export of supported assets.
3. Implement a target-format adapter for NBA 2K20 Mobile only after target structure is validated.
4. Add conversion checks, output validation, and backup-preserving export.


### Build logs

The GitHub Actions workflow uploads `build.log` as the `Cyberface-Porter-build-log` artifact even if the APK build fails. Download that artifact from the failed workflow run and share the log for troubleshooting.
