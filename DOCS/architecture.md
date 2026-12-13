# Architecture and contracts

[Documentation home](README.md) · [Adding models](adding-models.md)

## Ownership and data flow

```mermaid
flowchart LR
  UI[React main window] -->|Tauri IPC| R[Rust application state]
  K[Global shortcut] --> R
  R -->|Copy and restore| C[OS clipboard]
  R -->|Bearer token on loopback| S[FastAPI server]
  S -->|shared local runtime| W[Model adapter]
  Agent[Local MCP client] -->|Streamable HTTP| MCP[Optional MCP server]
  MCP -->|same runtime lock| W
  CLI[tts launcher] -->|scoped session| S
  S --> Files[Shared audio export]
  MCP --> Files
  Files -->|optional conversion| Encoder[Local FFmpeg]
  Files --> Export[Exports folder]
  S -->|download| HF[Hugging Face]
  R -->|cloud mode| P[Selected speech API]
  R -->|credential operations| V[OS vault]
  W -->|PCM frames| S
  S -->|WAV| R
  P -->|audio| R
  R --> A[rodio output]
  R -->|playback events| O[Overlay]
  O -->|stop| R
```

React never needs the private sidecar port or a stored API secret. The settings form sends a new key to Rust when the user saves it. Rust owns persisted configuration, global shortcuts, clipboard access, the child process, playback cancellation and cloud HTTP. Python owns local model files, installation of engine dependencies, model lifetime and inference.

## File map

| Source | Responsibility |
| --- | --- |
| [App.tsx](../src/App.tsx), [studio.ts](../src/studio.ts) | Native bridge, state refresh, typed snapshots and navigation |
| [ModelHub.tsx](../src/components/ModelHub.tsx) | Search, language filters, model details, disk operations and voice test |
| [CloudSettings.tsx](../src/components/CloudSettings.tsx), [AudioSettings.tsx](../src/components/AudioSettings.tsx) | Provider configuration, shortcut recording, speed and reference selection |
| [Overlay.tsx](../src/components/Overlay.tsx) | Compact speaking indicator and Stop |
| [lib.rs](../src-tauri/src/lib.rs), [models.rs](../src-tauri/src/models.rs) | Managed state, menu, lifecycle, commands, persistence and vault integration |
| [sidecar.rs](../src-tauri/src/sidecar.rs) | Verified uv bootstrap, setup updates, resource discovery, loopback service, child supervision |
| [hotkey.rs](../src-tauri/src/hotkey.rs), [clipboard.rs](../src-tauri/src/clipboard.rs) | Standard shortcuts, right-side modifier detection, clipboard backup, synthesized Copy and restoration |
| [Permissions.tsx](../src/components/Permissions.tsx), [permissions.rs](../src-tauri/src/permissions.rs) | Effective permission checks, fixed system settings destinations, running app location and controlled restart. Only the main window can invoke these actions. |
| [McpSettings.tsx](../src/components/McpSettings.tsx), [mcp.rs](../src-tauri/src/mcp.rs) | MCP controls, credential vault, native copying and folder access |
| [mcp_host.py](../sidecar/mcp_host.py), [mcp_tools.py](../sidecar/mcp_tools.py), [speech.py](../sidecar/speech.py) | Optional MCP listener, model and export tools, shared inference validation |
| [audio.rs](../src-tauri/src/audio.rs) | Provider request formats, cancellation, streaming WAV and MP3 decoding, output and overlay |
| [server.py](../sidecar/server.py), [library.py](../sidecar/library.py) | Authenticated routes, path validation, transfer state and disk accounting |
| [runtime.py](../sidecar/runtime.py), [worker.py](../sidecar/worker.py) | Exclusive worker, subprocess protocol, lazy dependencies, generation and cleanup |

## Desktop lifecycle

1. Tauri loads settings, configures the tray, registers the shortcut and starts setup on a background thread. A second launch reveals the existing main window.
2. The bootstrapper checks the platform-specific uv path, downloads version 0.11.7 when missing, compares the archive digest and extracts the executable. The virtual environment's setup stamp derives from the Python project file and platform choice.
3. Rust chooses a free loopback port and supplies a random per-launch token through the child environment. It polls health before marking the engine ready. Only the backend keeps connection details. Network requests to the sidecar bypass the system proxy.
4. A model load acquires the runtime lock. The existing worker receives EOF and is awaited before replacement. A stuck worker is killed. The replacement imports its engine, loads the checkpoint and completes optional warm-up before reporting its device. A failed load leaves no active model.
5. The reader reuses the active model, or routes text through the configured cloud client. Switching to cloud need not unload local memory. Use Unload to free it. Closing the main window keeps the tray alive. Exiting stops playback and terminates the managed tree using a process group or a Windows Job Object.

## IPC and trust boundaries

Commands include `mcp_action`, `snapshot`, `model_action`, `configure`, `recording`, `start_engine`, `preview` and `stop`. Events include `setup-progress`, `refresh`, `settings`, `problem` and `playback`. React also polls snapshots for download and runtime changes.

[Main permissions](../src-tauri/capabilities/default.json) cover core event subscriptions and opening a file picker. [Overlay permissions](../src-tauri/capabilities/overlay.json) cover event subscriptions. Custom Rust commands must also validate inputs and caller scope. Do not infer authorization for custom commands solely from the plugin permission list. Before introducing remote content, audit every invoke handler and window origin. Avoid granting generic shell or filesystem access to the webview.

## CLI and exports

Tauri bundles Python sources as read-only resources. On a managed launch, `cli_session.py` installs the platform wrapper and the shared client modules into the user's app data directory. The launcher uses the app's Python in isolated mode. A per-launch session file gives `studio_cli.py` a credential scoped to `/cli/` on the private loopback port. The server rejects browser origins and cross-use of desktop and CLI credentials. The optional MCP listener has its own token.

`GET /cli/status` supplies inventory and runtime state. POST requests to `/cli/manage`, `/cli/load`, `/cli/unload`, `/cli/update` and `/cli/render` use catalog IDs. Updates stage a verified revision alongside the installed weights, keep the old directory during replacement and roll back on a failed rename. An active update prevents loading or deleting that model.

`audio_files.py` owns persisted defaults, audio profiles and the FFmpeg argument list. The main window calls `/audio/settings` to save defaults and `/audio/convert` for a selected local source. The command line can convert files independently. Model-generated audio flows through `exports.py` for CLI and MCP. It finalizes a temporary WAV, optionally converts it off the event loop, then publishes the result under a unique name. A CLI destination is handled by the local client. No agent API accepts a custom destination path.

## MCP listener

The [agent endpoint](mcp.md) is a separate, optional Uvicorn listener in the same Python process and event loop as the private server. It accepts stateless Streamable HTTP on IPv4 loopback. The MCP SDK checks the host and rejects browser origins. Each request must present the agent credential. Rust generates a token on enable and saves it in the OS vault under `studio.tts.reader.mcp`. Only its SHA-256 digest and port go into `mcp.json`. The main window can request native clipboard copies. The webview never receives the actual token. Disabling removes the verifier and closes the listener. A port collision is surfaced in Settings without blocking normal playback.

MCP and desktop requests share `speech.py` and the same runtime lock. Agents cannot request an adapter, path or reference recording. No audio bytes travel through the webview. The output path is meaningful on the host machine.

## Private sidecar protocol

The local API requires `Authorization: Bearer <session token>`. There is no stable public port. For isolated development use a throwaway token and bind to 127.0.0.1. Never expose the server on a LAN. The default server rejects unauthenticated requests even when launched manually.

| Route | Payload | Result |
| --- | --- | --- |
| GET /health | None | status, device, model_id, loading, per-model state, free disk bytes and worker RSS |
| POST /agents/enable and /agents/disable | Port and digest to enable, empty object to disable | Starts or stops the separate authenticated MCP listener |
| POST /models/manage | model_id and action | download, pause, cancel or delete, then updated health |
| POST /models/load | model_id, adapter and absolute local_path | Validates catalog and completion marker before the swap |
| POST /models/unload | Empty body | Closes the worker and frees caches |
| POST /v1/audio/speech | See example | Streaming WAV or raw mono PCM |

```json
{
  "model": "kokoro",
  "input": "This is a short local playback test.",
  "voice": "af_heart",
  "speed": 1.0,
  "response_format": "wav"
}
```

Input must be nonblank and no longer than 50,000 characters. Supported speeds are 0.75 through 2.0. The model must be active. A voice must be declared by the catalog. A reference path is allowed for supported cloning models. Typical responses include 401 for missing credentials, 404 for unknown catalog entries, 409 for invalid lifecycle state and 422 for invalid request values.

The worker uses newline-delimited JSON on stdin and binary frames on stdout. Two little-endian 32-bit integers carry byte count and sample rate. Initial device frames use rate zero. Rate one carries an error. An empty frame ends generation. Network WAV has an unknown-length header and signed little-endian PCM16 samples. Raw PCM lacks rate metadata. Use WAV unless the caller knows the rate.

## Latency and cancellation

The worker splits long input at sentence boundaries and limits phrase length. Some models stream smaller chunks while others synthesize a full phrase. The runtime lock spans the stream and cancellation drain. Rust feeds bounded network chunks to a blocking decoder, handles split sample boundaries and stops the sink independently of worker completion. A second press cancels the HTTP operation and hides the overlay. A busy engine may finish its current inference step before another request starts.

Fish Direct uses its own request structure. OpenRouter and custom providers use an OpenAI-style speech body. Vercel returns base64 audio through its HTTP endpoint and therefore buffers the response. Measure cold load, warm first audio, sustained playback and stop separately. Do not publish a single latency number for all providers.
