# Mnfz for Mac

The offline app supports Apple Silicon and macOS 15 or later. It bundles PDF.js, English and Arabic Piper voices, TinyVoca, CATT, FFmpeg, Python and the MLX Qwen3-TTS model with its tokenizer. It uses system fonts. Cloud voices and Google sign-in are unavailable offline.

Open the ZIP and double-click Mnfz. On first launch it copies itself to `~/Applications/Mnfz.app` and opens the installed copy. It never replaces an existing installation. To upgrade, quit Mnfz and replace the old app in Applications. A user can import a recording instead of granting microphone access.

## Build on Apple Silicon

Use Xcode command line tools, uv, Python 3.11 or later, and a Git checkout. Build dependencies require internet. The finished app does not.

1. Prepare the Piper, TinyVoca and CATT assets in `models/` using the sources in the Dockerfile. Set `QWEN_TTS_MODEL_DIR` to the local MLX Qwen3-TTS-12Hz-0.6B-Base-4bit folder with the speech tokenizer. The default is `~/.local/share/rayis-voice/qwen`. The file list and checksums in `macos/models.sha256` specify the exact inputs.
2. From the repository root run `python3 macos/build.py`. This writes an ad hoc signed app, ZIP and checksum under `output/mac/`. For UI changes after the first build, run `python3 macos/build.py app archive`. Run the full build after changing models, runtime dependencies or the PDF.js version.
3. Quit any running copy before testing. Run `output/mac/Mnfz.app/Contents/MacOS/Mnfz --smoke-test` to open a temporary PDF in WebKit, check library storage and query the voice catalog. This test removes its PDF. It does not test microphone permission, cloned speech or audio playback.
4. Run `.venv311/bin/python macos/preview.py` and open [the local download page](http://127.0.0.1:49377/desktop). The preview serves only the release page, archive and logo assets. The cloud button opens the production site.

The native window starts a loopback service on port 49376. A per-launch cookie restricts the API to the window. Keeping the origin and bundle identifier stable preserves the WebKit library across launches. Recordings, voice profiles and generated audio live in `~/Library/Application Support/Mnfz/`. No developer presets or cloud credentials are included.

## Public release

Use an Apple Developer ID Application identity and a notarytool Keychain profile. Set `MNFZ_SIGN_IDENTITY` and `MNFZ_NOTARY_PROFILE` in the build environment and run the full build. The script signs native components, submits the archive to Apple and staples the ticket before creating the final ZIP. Check the extracted app with `spctl --assess --type execute --verbose Mnfz.app`. Test a fresh download on a separate Mac with Wi-Fi off, including microphone capture, voice creation, playback, export and relaunch. Review the redistribution terms and required notices for bundled dependencies and models before publication.

Upload the final ZIP and its checksum to the release host. Set `MNFZ_MAC_DOWNLOAD_URL` in the web service environment to the direct HTTPS ZIP URL. For Modal, add the value to the existing `mnfz-secrets` without replacing its other entries, bump `BUILD_ID` and deploy the web app. Leave `MNFZ_PREVIEW_MAC` unset on production. Without a download URL the page keeps the cloud option and shows that the Mac release is pending.
