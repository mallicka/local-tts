# Development and troubleshooting

[Documentation home](README.md) · [Architecture](architecture.md)

## From a clean checkout

Install Git, Node.js 22.12+ with npm and Rust stable with Cargo. On macOS install Xcode Command Line Tools for development and full Xcode for store work. On Windows install Visual Studio Build Tools with Desktop development with C++, the Windows SDK and WebView2. Target x64 MSVC. Linux is not a supported reader target. See [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).

```sh
git clone https://github.com/mallicka/local-tts.git
cd local-tts
npm ci
npm run tauri dev
```

For a working copy where you expect dependency changes, `npm install && npm run tauri dev` also works. The wrapper in [tauri.mjs](../tauri.mjs) appends the normal Cargo bin location to the CLI path. For direct Cargo commands, restart the shell after installing Rust or load its shell environment.

Quit an existing packaged instance from the tray before starting development. The single-instance plugin can foreground that copy instead of opening the development build. Vite uses localhost port 1420. A browser-only preview cannot operate the native bridge. Reload the app after editing Python files or the catalog. Release builds read bundled resources instead of the working tree.

The optional development skills are recorded in [skills-lock.json](../skills-lock.json). The local install directory is ignored. To restore those tools, install the collection with `npx skills add full-stack-skills/tauri-skills --agent codex --yes`. Review changes to the lock file. These tools are not app dependencies.

## Local state

The desktop app uses the home directory's `.tts-studio` folder. On Windows use `$HOME\.tts-studio` in PowerShell. Quit the app before moving data. Use a disposable OS account or VM for a truly clean install test.

| Location | Purpose | Recovery |
| --- | --- | --- |
| bin/uv or bin/uv.exe | Bootstrap executable | If damaged, move aside while the app is closed. Relaunch to fetch a verified copy. |
| .venv | Python 3.11 base server and platform packages | Rename the environment to a backup and relaunch if dependency setup is corrupt. |
| engines/ | Isolated adapter-specific environments | Rebuild only the affected worker environment after recording the error. |
| models/organization/repository | Weights, config and completion marker | Resume paused downloads. Use the in-app delete action after unloading. |
| mcp.json | MCP port and token digest when enabled | Turn the server off and on in Settings to rotate the token. |
| bin/tts or bin/tts.cmd | Console launcher and sibling Python modules | Relaunch the app to refresh the CLI. |
| cli-session.json | Local port, PID and private per-launch CLI credential | Keep out of support bundles. Relaunch TTS Studio to rotate. |
| audio.json | Format, compression and FFmpeg path | Use Settings → Audio exports or `tts config`. |
| exports/ | Finished speech and conversions | Use Open exports in Audio exports. Remove unwanted audio manually. |
| settings.json | Shortcut, mode, voices, reference path and non-secret provider configuration | Back up before changing. Remove API keys in the UI before resetting configuration. |
| setup.log | Bootstrap command output | Inspect locally. Remove paths, tokens and private URLs from bug reports. |
| OS credential vault | API keys under service studio.tts.reader | Remove saved keys in Cloud APIs. Resetting settings does not erase vault entries. |

External package and language caches may also use platform-specific directories. Model storage totals exclude them.

## Daily checks

```sh
npm run build
cargo fmt --manifest-path src-tauri/Cargo.toml --check
cargo clippy --locked --manifest-path src-tauri/Cargo.toml --all-targets -- -D warnings
cargo test --locked --manifest-path src-tauri/Cargo.toml
```

For a repeatable UI check, run `npm run dev` and open [the permission checks](http://localhost:1420/tests/permissions.html) in a regular browser. The tab title should become **PASS · Permissions**. The [test page](../tests/permissions.html) uses Tauri's mock bridge to exercise denied Copy, partial access, focus refresh, shortcut detection, cancellation, pausing, re-enabling, the Windows panel and the MCP start, copy and revocation controls, plus audio default selection and saving. It cannot change system grants. Test real grants separately using the [release matrix](testing-and-release.md).

For sidecar development only, use an isolated Python test environment. The bundled uv executable can replace the standalone `uv` command.

```sh
uv run --no-project --python 3.11 --with pytest --with httpx --with fastapi --with psutil --with huggingface_hub --with mcp==1.30.0 python -m pytest -q sidecar/tests
```

On Apple Silicon, install Kokoro through the app, quit the desktop instance and run the optional model test.

```sh
"$HOME/.tts-studio/.venv/bin/python" sidecar/tests/smoke.py
```

The test cancels a long request, reads a Roman Urdu passage with and without markup, then reads a follow-up sentence. It checks WAV format, non-silent audio and worker health before unloading. Kokoro chooses its language from the voice ID. Successful synthesis does not establish Urdu pronunciation support.

On macOS, Cargo also runs a standalone [keyboard regression test](../src-tauri/tests/macos_copy.rs). Use a keyboard layout with a Latin C. The test uses the process main thread for the real input-source lookup and converts the resulting native key codes on a worker. Ordinary Rust test functions run on background threads. Enigo's Unicode key conversion there can cause a fatal HIToolbox queue assertion before the selected text reaches the model.

The automated checks do not send keystrokes to another app. To verify the whole path, load Kokoro, put disposable text on the clipboard, select two sentences in TextEdit and trigger the registered shortcut. Verify speech starts, the original clipboard is restored, and a second tap stops playback. Repeat with a custom chord, no selection and a different keyboard layout. Check that no stale clipboard text is spoken. If macOS treats a rebuilt app as a new identity, check Accessibility and Input Monitoring for the current copy.

The [CLI tests](../sidecar/tests/test_cli.py) launch the console client as a subprocess against a temporary loopback service with disposable weights. They cover staged update failure and recovery, deletion, authentication boundaries, stdin and output safety. Install FFmpeg and FFprobe on PATH to run all [codec checks](../sidecar/tests/test_audio_files.py). On each packaged OS, open the app and follow [the first-run CLI example](cli.md#run-your-first-command) to verify the platform launcher. Test conversion with a destination containing spaces and verify an existing output is preserved without `--force`.

For MCP tests and instructions for using the real Kokoro worker with a temporary MCP client, see [MCP verification](mcp.md#verification).

## Selection permissions

Open **Settings → Permissions** in the sidebar or **Settings…** in the tray. The **Read selections across apps** switch pauses global shortcut detection without erasing the shortcut. It does not change system grants. Voice previews remain available.

1. **Test shortcut** verifies that the app recognizes your saved keys. Stay in that window and press the shortcut within 12 seconds. The test does not copy, send or speak any text. You can cancel it, change the shortcut or try again.
2. On Mac, **Open Accessibility** takes you to System Settings → Privacy & Security → Accessibility. Turn on the running TTS Studio copy so it can send Copy. Return to the app for an automatic check, or choose **Check again**. To revoke access, choose **Manage** and turn off the app in System Settings. See [Apple's Accessibility guide](https://support.apple.com/guide/mac-help/allow-accessibility-apps-to-access-your-mac-mh43185/mac).
3. If the app is already enabled but still reports a problem, expand **Already enabled or missing from the list?** and choose **Show in Finder**. Compare the running bundle with the one you authorized. Remove an obsolete entry with the minus button and add the current app with the plus button. Confirm any macOS authentication prompts yourself. Finish or pause transfers, restart if prompted and reload the model. A locally signed development build can need authorization again after rebuilding.
4. If the test misses standalone modifier keys, check [Input Monitoring](https://support.apple.com/guide/mac-help/control-access-to-input-monitoring-on-mac-mchl4cedafb6/mac) or record a combination instead. The status shows effective input access, which can already be available through another grant. Enabling Input Monitoring alone cannot fix a blocked Copy operation.
5. On Windows, use the same standard account and privilege level for both apps. A source app that blocks Copy cannot be read this way. Check Ctrl+C in that app.

## Troubleshooting by symptom

| Symptom | Checks |
| --- | --- |
| Engine stuck at startup | Read setup.log. Check free space, corporate proxy or firewall, GitHub release downloads, Python package access and CPU architecture. Retry from the banner. |
| Model shows a download error | Verify the repo name and model license. For gated S1-Mini, accept terms on Hugging Face and supply an authorized HF_TOKEN through the launch environment or existing Hub login. Finder launches may not inherit shell variables. Never put tokens in catalog.json. |
| Load fails after download | Check that the expected backend and checkpoint variant agree. Verify free RAM, driver availability, package dependencies and first-use auxiliary downloads. Start with Kokoro. |
| No speech after a shortcut | Load a model, test preview, then select ordinary text in a plain editor. Check system permissions, shortcut conflicts, OS output device and application privilege level. Test a standard chord instead of a firmware-only Fn mapping. |
| Clipboard fails | Test plain text and supported rich formats separately. Some applications disable Copy or delay it. Do not edit selection capture to read old clipboard contents on timeout. |
| Cloud requests fail | Confirm active provider, exact model and voice IDs, quota, network and saved credentials. Custom bases include the API version, and the app appends /audio/speech. Only loopback HTTP or HTTPS is accepted. |
| App appears closed but shortcut still works | Window close hides it. Select Quit TTS Studio in the tray. |
| An update cannot read old credentials | Compare service name, custom URL, platform identity and vault permissions. Reauthorize with a test key. Do not print the secret. |

Include OS build, CPU, GPU, app version, model ID, clean reproduction steps and sanitized error text in a report. Do not upload selected text, reference recordings, real keys or complete environment dumps.
