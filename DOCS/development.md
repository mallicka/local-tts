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

For sidecar development only, use an isolated Python test environment. The bundled uv executable can replace the standalone `uv` command.

```sh
uv run --no-project --python 3.11 --with pytest --with httpx --with fastapi --with psutil --with huggingface_hub python -m pytest -q sidecar/tests
```

On Apple Silicon, install Kokoro through the app, quit the desktop instance and run the optional model test.

```sh
"$HOME/.tts-studio/.venv/bin/python" sidecar/tests/smoke.py
```

The test performs two HTTP speech requests, cancels the first, completes the second and unloads the worker. It checks bytes and exercises lifecycle behavior. It does not exercise desktop selection, keychain prompts or speakers.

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
