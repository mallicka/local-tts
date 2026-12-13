# TTS Studio CLI and audio exports

[Documentation home](README.md) · [MCP for agents](mcp.md) · [Adding a model](adding-models.md)

Open a build that includes **Settings → Audio exports** and let the local engine finish setup. The published v1.0.0 build predates this feature. TTS Studio installs the bundled `tts` launcher into your user account and refreshes it on startup. It uses the app's managed Python environment. You can keep the window closed while TTS Studio runs in the tray.

## Run your first command

**macOS** — for the current terminal session, run

```sh
export PATH="$HOME/.tts-studio/bin:$PATH"
tts status
tts list
```

To make that permanent, put the export line in `~/.zshrc`. To avoid changing PATH, run `"$HOME/.tts-studio/bin/tts" status`. If another program already owns the name, use this full path.

**Windows PowerShell** — for the current session, run

```powershell
$env:Path = "$HOME\.tts-studio\bin;$env:Path"
tts status
tts list
```

For future terminals, add `%USERPROFILE%\.tts-studio\bin` to your **user** Path in Environment Variables, then restart the terminal and agent. You can also run `& "$HOME\.tts-studio\bin\tts.cmd" status`.

Now try these commands on either platform. The first download requires an internet connection and sufficient disk space. If you already installed Kokoro, `pull` reuses it.

```sh
tts pull kokoro
tts show kokoro
tts run kokoro "Hello from my computer." -o hello.wav -c none
tts unload kokoro
```

The command prints the saved path. Open the file in an audio player. The CLI creates files without playing them aloud. It does not require Accessibility, Input Monitoring, an MCP token or a cloud voice key.

## Model commands

Use the exact ID returned by `tts list`. The app, CLI and MCP clients share one library and one active model. Loading a different model replaces the current one. If another request is busy, wait and check `tts status --json` before retrying.

| Command | Behavior |
| --- | --- |
| `tts status` or `tts ps` | Show the active model, loading state, device and busy flag. |
| `tts list [--installed]` or `tts ls` | Show catalog IDs, state and disk usage. |
| `tts show ID` | Inspect voices, languages, state and transfer details. |
| `tts pull ID [--no-wait]` | Install or resume a catalog model. Waits by default. Aliases include `create`, `install` and `resume`. |
| `tts pause ID` | Request a pause. Use `pull` again to resume. |
| `tts cancel ID` | Discard partial files for an unfinished download. |
| `tts load ID` | Load installed weights into memory. First use can install model dependencies. |
| `tts unload [ID]` or `tts stop [ID]` | Free the active worker while keeping weights on disk. A supplied ID must match. |
| `tts update ID` | Refresh an unloaded installation from the catalog repository. The full revision is staged and checked before replacing existing files. Allow room for a second copy. |
| `tts rm ID` or `tts delete ID` | Remove the unloaded local installation without a confirmation prompt. The catalog entry stays available for another pull. |

Model creation means installing a catalog entry. To support a new checkpoint or model family, follow [Adding a model](adding-models.md). Commands never import arbitrary model code by URL. Review the upstream license for each model before downloading or distributing generated audio.

## Speech and automation

```sh
tts load kokoro
tts say "Use the active model."
tts say "Choose a model explicitly." -m kokoro --voice af_heart --speed 1.1
tts run kokoro "A short introduction." -c medium -o "intro take 1.mp3" --json
printf '%s' 'Input from a script.' | tts run kokoro - -f webm -c high --json
tts run kokoro --format m4a --compression low < narration.txt
```

`run` loads the specified installed model automatically. `say` defaults to the active model or Kokoro when idle. An omitted voice selects the first catalog voice. Use 1–50,000 characters of nonblank text and a speed from 0.75 to 2.0. Each export is limited to one hour of speech. Split longer jobs at sentence boundaries.

For agents, pass arguments as a list, send arbitrary text on UTF-8 stdin and check the exit status. This avoids putting sensitive text in shell history or the process argument list. In PowerShell, use `Get-Content -Raw -Encoding utf8 .\narration.txt | tts run kokoro - --json` with UTF-8 pipeline output. Windows PowerShell 5 users can set `$OutputEncoding = [System.Text.UTF8Encoding]::new($false)` in that session.

```python
import json
import subprocess

result = subprocess.run(
    ["tts", "run", "kokoro", "-", "--format", "wav", "-c", "none", "--json"],
    input="A private local voice-over.",
    capture_output=True,
    encoding="utf-8",
    check=False,
)
if result.returncode:
    raise RuntimeError(result.stderr.strip())
audio = json.loads(result.stdout)
print(audio["path"], audio["duration_seconds"], audio["bytes"])
```

`--json` works before or after the command. Successful synthesis returns the absolute path, file URI, model ID, voice, sample rate, speech duration, bytes, format and compression preset. Encoders may add a small amount of padding. Errors go to stderr. Exit code 1 indicates an operation failed and 2 indicates invalid syntax. Control-C stops the client. A server-side download or export may still finish.

## FFmpeg and default formats

Original WAV synthesis works with no external encoder. To convert an existing audio file or use any other preset, choose a trusted local FFmpeg installation. TTS Studio checks PATH and common Homebrew locations. On macOS, install it if needed with `brew install ffmpeg`. Use `command -v ffmpeg` to find the executable. On Windows, use `(Get-Command ffmpeg.exe).Source` if it is already on PATH.

1. In **Settings → Audio exports**, choose WAV, MP3, WebM or M4A. Pick a compression level. The panel displays the codec and target rate.
2. If FFmpeg is missing, click **Browse** and select the actual executable, such as `/opt/homebrew/bin/ffmpeg` or `C:\ffmpeg\bin\ffmpeg.exe`. The desktop app may inherit a different PATH from your terminal.
3. Click **Save defaults**. This verifies FFmpeg when needed. CLI speech, CLI conversion and MCP synthesis use these defaults. Reader playback is unchanged.
4. To convert a file with the current selection without saving new defaults, click **Convert file…**. Find the finished file with **Open exports**. The original is preserved.

You can change the same settings from the terminal. Each `config` command persists until changed.

```sh
tts config
tts config --ffmpeg /opt/homebrew/bin/ffmpeg -f mp3 -c medium
tts config --ffmpeg auto -f wav -c none
```

On Windows, use `tts config --ffmpeg "C:\ffmpeg\bin\ffmpeg.exe" -f mp3 -c medium`. Select a build with LAME and libopus for MP3 and WebM support. A successful version check alone cannot establish codec availability.

| Format | None | Low | Medium | High |
| --- | --- | --- | --- | --- |
| WAV, PCM16 | Original sample rate | 22,050 Hz | 16,000 Hz | 12,000 Hz |
| MP3, LAME | 192 kbps | 128 kbps | 80 kbps | 48 kbps |
| WebM, Opus VBR | 128 kbps | 80 kbps | 48 kbps | 24 kbps |
| M4A | ALAC lossless | AAC 96 kbps | AAC 64 kbps | AAC 32 kbps |

For exact generated PCM, choose **WAV / none**. Other WAV presets reduce sample rate, which loses detail and can increase size for low-rate input. M4A / none uses lossless compression. MP3 and Opus always use lossy encoding, so none means their highest quality preset. Lossy presets target mono speech. Opus varies the actual bitrate with content. CRF is a video quality control. These audio codecs use bitrate, sample rate and codec-specific controls.

## Convert a file or override one export

```sh
tts convert "my recording.wav" -o "voice note.webm" -c high
tts convert "voice note.webm" -o "review.m4a" --bitrate 96
tts run kokoro "Listen to this." --format mp3 --bitrate 112 -o preview.mp3
```

- Without `-o`, look in `~/.tts-studio/exports/`. TTS Studio generates a unique name. Delete unwanted audio manually.
- With `-o`, the destination directory must exist. A suffix selects the format and must match any explicit `--format`. A missing suffix is added automatically. Existing targets require `--force`. Conversion refuses to replace its own input.
- `--bitrate` accepts a target of 16–256 kbps for lossy output. It overrides the level's bitrate and selects AAC for M4A. Encoders can round or limit the rate. WAV uses sample rate presets.
- Conversion reads the first audio stream and drops other tracks and metadata. Use a lossless source whenever possible. Repeated lossy conversion degrades the result.
- One-off flags leave the saved defaults unchanged. Run `tts run --help` or `tts convert --help` for the complete option list.

## Access and troubleshooting

The CLI uses a per-launch loopback session stored in `~/.tts-studio/cli-session.json`. Keep that file private. Local processes running under your account can use the same command, including model deletion. Only grant shell access to trusted agents. To allow only model discovery, loading, unloading and synthesis, use the [MCP server](mcp.md). Disabling MCP leaves the CLI available.

If a command reports an expired session, reopen TTS Studio, wait for the engine and rerun `tts status`. Commands that control models require the running app. After initial setup, `tts config` and `tts convert` can also run while it is closed. For codec errors confirm the executable path, available encoders and free space. To recover from a missing encoder use `tts config --ffmpeg auto -f wav -c none`.
