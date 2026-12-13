# TTS Studio

[Visit the website](https://mallicka.github.io/local-tts/) · [Watch the 27-second demo](https://mallicka.github.io/local-tts/#demo) · [Website and video guide](DOCS/website.md)

A tray-based desktop reader for macOS and Windows. Highlight text in another app and tap a global shortcut to read it. Tap again to stop. The Model Hub manages local voices. Cloud reading is opt-in.

The [v1.0.0 GitHub release](https://github.com/mallicka/local-tts/releases/tag/v1.0.0) includes an Apple Silicon test build with a local ad hoc signature. It lacks Apple Developer ID signing and notarization, so macOS may block it. Windows and Intel Mac users can build from source.

## Documentation

Start with the [documentation index](DOCS/README.md) for the [production checklist](DOCS/production-readiness.md), [macOS signing and notarization](DOCS/macos-direct.md), [Mac App Store submission](DOCS/mac-app-store.md), [Windows signing](DOCS/windows-signing.md) and [Microsoft Store submission](DOCS/microsoft-store.md). The current build requires engineering changes before Mac App Store submission.

## Run from source

Install Node.js 22.12+ and a current stable Rust toolchain with Cargo. On macOS install Xcode Command Line Tools. On Windows use x64 MSVC, Visual Studio Build Tools with Desktop development with C++, the Windows SDK and WebView2. The launcher also checks the standard rustup directory for Cargo.

```sh
npm install && npm run tauri dev
```

No separate Python or uv installation is needed. On first launch the app downloads a checksum-pinned Astral uv binary, provisions managed Python 3.11 and installs the speech runtime. Keep an internet connection available during setup, downloads and first use of a new engine or language. Allow several GB of free disk space beyond the listed weights. Torch and GPU libraries can require substantially more. A failed installation can be retried in the app. Check `~/.tts-studio/setup.log` for details.

`npm run dev` alone starts a browser preview. The native bridge, downloads, secrets, shortcuts and playback require Tauri. Close the window to keep reading in the background. Use **Quit TTS Studio** in the tray to exit.

## First reading

1. Open **Model Hub**. Start with Kokoro-82M. Select **Download** and then **Load**. Click a model name or its language count to see the full list and select a voice. Loading another model releases the previous worker and selects local playback.
2. Use **Test voice** to check sound. Set the speed or choose a reference recording under **Shortcuts & Audio**. Reference audio is used locally with Chatterbox only. Use a recording you have permission to use.
3. Open **Settings → Permissions**. On macOS choose **Open Accessibility**, enable this copy of TTS Studio in System Settings, then return and check the status. Input Monitoring is optional for troubleshooting missed modifier taps. On Windows run the reader and the other app as a standard user. See [permission troubleshooting](DOCS/development.md#selection-permissions).
4. Select text, then tap **Right Option** on Mac or **Right Ctrl** on Windows. To change it, record a combination, a function key or a right-side modifier. A firmware-only Fn key must first be mapped to a key the OS receives. Right Alt can also act as AltGr on international keyboards.
5. Use the shortcut again or click Stop in the floating pill. The app uses the system output device.

The reader sends Copy to the focused app and restores the previous clipboard after reading the selection. It checks the clipboard sequence to avoid reading stale text. Apps that block Copy, take too long, or use nonstandard clipboard formats may not work. Clipboard managers may retain a copy. Avoid reading sensitive text with clipboard history enabled.

## Catalog and runtime

| Family | Runtime selection | Notes |
| --- | --- | --- |
| Kokoro-82M | MLX or Kokoro on Torch | Voice IDs include the locale. Try af_heart for US English, jf_alpha for Japanese or ff_siwis for French. |
| Chatterbox Multilingual | MLX v3 or chatterbox-tts | Choose the reading language. The MLX engine also fetches S3Tokenizer weights on first load. |
| Qwen3-TTS 0.6B and 1.7B | MLX 4-bit or qwen-tts | CustomVoice checkpoints with named speakers. |
| Fish Speech S1-Mini | Torch | [Gated repository](https://huggingface.co/fishaudio/s1-mini). Accept its terms and supply HF_TOKEN in the launch environment or use an existing Hugging Face login. |
| Fish Speech S2-Pro | MLX 8-bit or Torch | Large model. Ensure sufficient GPU or system memory. |

The app selects MLX on Apple Silicon when available and Torch elsewhere. Intel Mac support varies by package because some Torch versions have no Intel macOS wheels. macOS upgrades may be required by MLX. The device badge reports the current backend. Memory is the worker's resident set, which is not a separate measurement of dedicated GPU memory. Sizes before download are estimates. Check each model's upstream license and hardware requirements before deployment.

### Adding a voice model

The shared catalog lives in [sidecar/catalog.json](sidecar/catalog.json). React imports it, Rust embeds it and Python reads the bundled copy. Rebuild after edits. For another compatible checkpoint, copy an entry, give it a unique id and repository, update voices, languages, size and any file filters, and keep the same adapter. The first voice is the default. The optional mlx variant overrides torch on Apple Silicon. Each variant can specify an engine key, glob filters and extra repositories for supplemental files.

For an entirely new family, implement [Adapter](sidecar/adapters/base.py) and register the class in [REGISTRY](sidecar/adapters/__init__.py). The following is the contract.

- Import heavy dependencies inside load. Declare pip requirements on the class for an isolated worker environment. An empty tuple uses the base environment.
- Load from self.path and use self.device. Optionally warm up the tokenizer in warm_up.
- generate(text, voice, reference, speed) yields pairs of mono floating point audio and sample rate. Set native_speed when the model applies speed internally. Otherwise the worker resamples, which also changes pitch.
- Override unload for extra resources and call super().unload(). The runtime also waits for the worker process to exit before replacement.

The core server owns one worker, one lock across loading and streaming, and a framed PCM pipe. Separate environments prevent conflicts between adapter-specific Torch and Transformers versions. The HTTP and UI contracts are independent of the inference implementation. Model loading is explicit on each app start. No model runs while the library is idle after launch.

### Use the bundled CLI

Launch TTS Studio and wait for the local engine. Add `~/.tts-studio/bin` to PATH, or copy the full command from **Settings → Audio exports**. On Windows the launcher is `%USERPROFILE%\.tts-studio\bin\tts.cmd`.

```sh
tts list
tts pull kokoro
tts run kokoro "Hello from my computer." -o hello.wav -c none --json
tts unload kokoro
```

Use **Settings → Audio exports** to select an installed FFmpeg executable, set default formats and compression, or convert an existing recording. Original WAV synthesis works without FFmpeg. The [CLI and audio guide](DOCS/cli.md) covers agents, model management, MP3, WebM, M4A, WAV, bitrate overrides and shell setup.

### Connect a local agent over MCP

In the updated app choose **Settings → MCP server**. Turn on the server, then copy the URL and bearer token to a trusted Streamable HTTP client. The default URL is `http://127.0.0.1:17843/mcp`. Use `list_models`, `load_model`, `synthesize` and `unload_model` to work with installed local voices. Each successful export returns the path to a new audio file in `~/.tts-studio/exports`. The desktop reader and agents share a model. MCP stays off until enabled. The [setup guide](DOCS/mcp.md) covers Codex, JSON configuration, examples and revoking access.

### Private desktop service

Rust starts Uvicorn on a free loopback port. Every route requires a per-launch bearer token. Standalone development runs must set TTS_TOKEN. Keep it private. The server has no public network listener.

| Request | Behavior |
| --- | --- |
| GET /health | Device, active and loading ids, transfer state, resident memory and disk space |
| POST /models/manage | model_id and action, one of download, pause, cancel or delete |
| POST /models/load | model_id, adapter and absolute local_path matching the selected catalog entry |
| POST /models/unload | Release the active worker |
| POST /v1/audio/speech | model, input, voice, speed, response_format (wav or pcm), optional local reference |

Speech streams signed little-endian 16-bit mono samples. WAV has an unknown-length header. Raw PCM uses the model sample rate. Sentence-based engines yield one phrase at a time. Rust incrementally decodes WAV and MP3 on a blocking audio thread. The global shortcut cancels the request and stops the sink. A worker may need to finish its current inference step before it can accept more text.

### Storage and cloud privacy

The runtime uses `~/.tts-studio` (the home directory on either platform). It holds bin/uv, .venv, engines, settings.json and models/&lt;organization&gt;/&lt;repository&gt;. Pausing preserves partial files. Cancel discards them. Downloads use the Hugging Face revision and verify LFS hashes when available. Model storage in the sidebar excludes engine dependencies and external caches.

Cloud APIs supports Fish Audio, OpenRouter, Vercel AI Gateway and custom OpenAI-compatible speech endpoints. Verify model and voice IDs against your provider's catalog. For custom endpoints include the API version in the base URL. The app appends /audio/speech. Use HTTPS or loopback HTTP. Enter secrets only in the API key field. Keys are stored by the OS keychain or Windows Credential Manager. Select **Save & activate** to send selected text to that provider. Select **Local** to switch back. Provider fees and retention policies apply. Vercel's HTTP speech response is base64 JSON, so playback there waits for the response.

## Checks and packaging

```sh
npm run build
cargo test --locked --manifest-path src-tauri/Cargo.toml
uv run --no-project --python 3.11 --with pytest --with httpx --with fastapi --with psutil --with huggingface_hub --with mcp==1.30.0 python -m pytest sidecar/tests
npm run tauri build
```

For an optional integration check, download Kokoro, quit the desktop app and run `~/.tts-studio/.venv/bin/python sidecar/tests/smoke.py` on Apple Silicon. It starts a separate local service, cancels a speech request, completes a second one and unloads. It does not play sound.

Build on each target OS. Installers and bundles appear under src-tauri/target/release/bundle. The CI workflow checks both hosts. Before public distribution, configure platform signing and macOS notarization, validate model licenses, and test the actual global shortcut, clipboard restoration, audio output, keychain, overlay, tray and shutdown on both operating systems.
