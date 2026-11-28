# Cyberface Porter (prototype)

Android-first Python/Kivy app scaffold for investigating and eventually porting cyberface assets between NBA 2K14 and NBA 2K20 Mobile.

## Current status
- Select an `.iff` file with a Kivy file chooser
- Basic file metadata and SHA-256 report
- No IFF parser or conversion engine implemented yet
- Conversion button is intentionally disabled until formats are understood and validated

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
