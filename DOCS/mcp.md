# Connect a local agent to TTS Studio

[Documentation home](README.md) · [Model setup](../README.md#first-reading) · [Development checks](development.md)

TTS Studio can host a Model Context Protocol (MCP) server on your computer. A connected agent can discover the voice catalog, switch the loaded local model and save speech as a local audio file. The server is off by default. Use a build with **Settings → MCP server**. The original v1.0.0 download predates this feature.

## First connection

1. In **Model Hub**, download **Kokoro-82M**. You can use **Load → Test voice** to finish first-use setup before connecting an agent.
2. Open **Settings → MCP server**. Leave the port at `17843` unless another program uses it. Turn on **Local MCP server** and wait for **Running**. Allow TTS Studio to save the new credential if your operating system prompts you.
3. In your agent's MCP settings, choose **Streamable HTTP**. Use **Copy URL** and **Copy token** for the URL and bearer-token fields. The default endpoint is `http://127.0.0.1:17843/mcp`. For a raw HTTP header, use `Authorization: Bearer <token>`. A dedicated token field usually needs just the token.
4. If your client accepts an `mcpServers` JSON object with HTTP headers, **Copy JSON with token** provides the whole entry. Merge it with your existing servers. The copied JSON contains the secret. Keep it out of chat, source control, shared configuration and logs. A clipboard manager may retain a copy.
5. Ask the agent to use the tools. For example, “Use TTS Studio to load Kokoro and save ‘Welcome to the studio’ with voice af_heart at speed 1.1. Return the file path.”
6. Use **Open folder** in TTS Studio or the path in the result. Files remain in `~/.tts-studio/exports` on macOS or `%USERPROFILE%\.tts-studio\exports` on Windows until you remove them.

The app must be running. Closing the window keeps the tray and server active. Quitting stops both. If enabled, MCP restarts with the app on the saved port. **Stop server** revokes access for every connected agent. Enabling it again issues a new token. Update each client's configuration.

## Codex

Set `TTS_STUDIO_TOKEN` to the copied token in the environment that launches Codex. For a temporary session in macOS Terminal, choose **Copy token**, then run the following in that terminal. This reads the clipboard without printing the token or putting its value into command history.

```sh
export TTS_STUDIO_TOKEN="$(pbpaste)"
codex mcp add tts_studio --url http://127.0.0.1:17843/mcp --bearer-token-env-var TTS_STUDIO_TOKEN
codex
```

For Windows PowerShell the equivalent is

```powershell
$env:TTS_STUDIO_TOKEN = (Get-Clipboard -Raw).Trim()
codex mcp add tts_studio --url http://127.0.0.1:17843/mcp --bearer-token-env-var TTS_STUDIO_TOKEN
codex
```

Register the server once. Subsequent shell sessions only need the environment variable. If you changed the port, use the URL shown in the app. A GUI launched separately may have a different environment. Restart it with the variable available. The **Set up Codex** section also shows the equivalent configuration for `~/.codex/config.toml`.

```toml
[mcp_servers.tts_studio]
url = "http://127.0.0.1:17843/mcp"
bearer_token_env_var = "TTS_STUDIO_TOKEN"
```

## Tool reference

| Tool | Example arguments | Result |
| --- | --- | --- |
| `list_models` | `{}` | Catalog entries, install state, voices, languages, active model, loading model and busy flag |
| `load_model` | `{"model_id":"kokoro"}` | Loads an installed model and returns its ID and voice list. Reusing the active model avoids reloading it. |
| `synthesize` | `{"model_id":"kokoro","text":"Hello","voice":"af_heart","speed":1.1,"name":"intro"}` | Absolute path, file URI, sample rate, duration in seconds, byte count, format, compression, model ID and selected voice |
| `unload_model` | `{"model_id":"kokoro"}` | Unloads that model if it is active and idle. Model files stay installed. |

For `synthesize`, pass a loaded `model_id` and nonblank `text` up to 50,000 characters. Omit `voice` for the first catalog voice. Speed defaults to 1.0 and ranges from 0.75 to 2.0. The optional `name` prefix accepts 1–64 ASCII letters, digits, underscores or hyphens. It defaults to `speech`. TTS Studio appends a unique suffix and the file extension. Audio is limited to one hour per call. A path is returned only after the file is complete.

By default, `synthesize` uses **Settings → Audio exports**. A fresh installation saves mono 16-bit PCM WAV at the model's sample rate. Override either field per call with `format` (wav, mp3, webm, m4a) and `compression` (none, low, medium, high). For example, send `{"model_id":"kokoro","text":"Hello","format":"webm","compression":"high"}` after loading Kokoro. All combinations except original WAV require [local FFmpeg setup](cli.md#ffmpeg-and-default-formats). A sandboxed agent may need separate read access to the export directory.

## Access and troubleshooting

- **Shared engine**. The desktop reader and all clients share a single local model. Loading another model replaces the current one. Check `list_models` after a busy error or when switching clients. Use `load_model` again if the active ID changed. Model initialization can take several minutes on first use. Allow a long tool timeout or warm up the model in the app.
- **Local access**. The endpoint binds to IPv4 loopback and requires a separate bearer token. Use a client on the same computer. A cloud agent or container may have a different loopback interface. Avoid port forwarding. Web pages with an Origin header are rejected. The app's private control API uses a separate random port and credential.
- **Scope**. Agents can use installed local models, even when the app's reader is in cloud mode. MCP clients have no tools for downloading or deleting models, reading the clipboard, changing permissions, choosing reference files, calling cloud providers or writing to arbitrary paths. Loading a model may install its runtime dependencies or fetch required assets. Keep adequate disk space for exports. Only give the token to trusted clients.
- **401 Unauthorized**. Check the URL and copy the current token. If you cannot retrieve it, unlock the system vault or turn MCP off and on to issue another one.
- **Port unavailable**. Disable MCP, choose a free port from 1024 to 65535, then enable the server and update the client URL and token.
- **Cannot find a model**. Use the ID from `list_models`, download the model in Model Hub and confirm it loads there. A partial download is unavailable.
- **Unable to write**. Check disk space and verify that the exports folder is a real, writable directory in the app's data folder. The server rejects redirected output directories.

## Verification

Run the [development tests](development.md#daily-checks) for a real loopback client against a deterministic worker. For a real model test on Apple Silicon, complete setup, install Kokoro and quit the app to free its model memory. Run the following from the repository root.

```sh
"$HOME/.tts-studio/.venv/bin/python" sidecar/tests/mcp_smoke.py
```

The test uses temporary credentials and a temporary export folder. It checks discovery, loading, shared desktop state, synthesis, audio format and nonzero samples, then unloads the model and closes the listener.
