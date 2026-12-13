import { useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import {
  FileAudio2,
  FolderOpen,
  Terminal,
  Check,
  LoaderCircle,
  AudioLines,
} from "lucide-react";
import {
  command,
  desktop,
  formatBytes,
  mac,
  type Run,
  type Snapshot,
  type ExportDefaults,
  type AudioFormat,
  type Compression,
} from "../studio";
import "./exports.css";

const formats: Record<AudioFormat, string> = {
  wav: "PCM",
  mp3: "LAME",
  webm: "Opus",
  m4a: "AAC / ALAC",
};
const levels: Compression[] = ["none", "low", "medium", "high"];

export function ExportSettings({
  data,
  run,
  refresh,
}: {
  data: Snapshot;
  run: Run;
  refresh: () => Promise<void>;
}) {
  const saved = data.health?.audio;
  const [draft, edit] = useState<Partial<ExportDefaults>>({});
  const [pending, busy] = useState("");
  const [result, show] = useState("");
  const [error, fail] = useState("");
  const format = draft.format ?? saved?.format ?? "wav";
  const compression = draft.compression ?? saved?.compression ?? "none";
  const ffmpeg = draft.ffmpeg ?? saved?.ffmpeg ?? "";
  const available = !!(ffmpeg.trim() || saved?.detected);
  const needs = format !== "wav" || compression !== "none";
  const disabled = !saved || !desktop || !!pending;
  const reset = () => {
    show("");
    fail("");
  };
  function change(update: Partial<ExportDefaults>) {
    reset();
    edit({ ...draft, ...update });
  }
  async function apply(convert = false) {
    reset();
    busy(convert ? "convert" : "save");
    try {
      const source = convert
        ? await open({
            multiple: false,
            title: "Choose audio to convert",
            filters: [
              {
                name: "Audio",
                extensions: [
                  "wav",
                  "mp3",
                  "webm",
                  "m4a",
                  "aac",
                  "flac",
                  "aiff",
                  "ogg",
                  "opus",
                ],
              },
            ],
          })
        : undefined;
      if (convert && !source) return;
      const info = await command<{
        version?: string;
        path?: string;
        bytes?: number;
      }>("audio_settings", {
        format,
        compression,
        ffmpeg: ffmpeg.trim(),
        source,
      });
      if (info.path)
        show(
          "Created " +
            info.path.split(/[\\/]/).pop() +
            " · " +
            formatBytes(info.bytes ?? 0),
        );
      else {
        await refresh();
        show("Defaults saved" + (info.version ? " · FFmpeg verified" : ""));
        edit({});
      }
    } catch (e) {
      fail(String(e));
    } finally {
      busy("");
    }
  }
  async function browse() {
    try {
      const file = await open({
        title: "Choose the FFmpeg executable",
        multiple: false,
        filters: mac ? undefined : [{ name: "FFmpeg", extensions: ["exe"] }],
      });
      if (file) change({ ffmpeg: file });
    } catch (e) {
      fail(String(e));
    }
  }
  const hints =
    format === "wav"
      ? compression === "none"
        ? "Preserves the original speech samples."
        : "Smaller PCM files use a lower sample rate and lose detail."
      : compression === "none" && format !== "m4a"
        ? "Highest quality preset. This format always uses lossy compression."
        : "Higher compression reduces file size and may reduce voice detail.";
  return (
    <div className="permissions exports">
      <section className="panel">
        <div>
          <h2>
            <FileAudio2 />
            Audio defaults
          </h2>
          <p>Used by the CLI and MCP server. Playback stays unchanged.</p>
        </div>
        <div role="group" aria-label="Audio format" className="export-choices">
          {(Object.keys(formats) as AudioFormat[]).map((f) => (
            <button
              key={f}
              aria-pressed={format === f}
              onClick={() => change({ format: f })}
              disabled={!!pending}
            >
              <strong>{f === "webm" ? "WebM" : f.toUpperCase()}</strong>
              <small>{formats[f]}</small>
              {format === f && <Check />}
            </button>
          ))}
        </div>
        <div>
          <div className="perm-between">
            <h3>Compression</h3>
            <span className="export-rate">
              {saved?.profiles[format]?.[compression]}
            </span>
          </div>
          <div role="group" aria-label="Compression" className="export-levels">
            {levels.map((l) => (
              <button
                key={l}
                aria-pressed={compression === l}
                onClick={() => change({ compression: l })}
                disabled={!!pending}
              >
                {l}
              </button>
            ))}
          </div>
          <p>{hints}</p>
        </div>
        <div className="export-tool">
          <div className="inline">
            <h3>FFmpeg</h3>
            <span
              className={
                "perm-chip " +
                (available && !ffmpeg
                  ? "granted"
                  : needs && !available
                    ? "needed"
                    : "")
              }
            >
              {ffmpeg
                ? "Custom path"
                : available
                  ? "Detected"
                  : needs
                    ? "Required"
                    : "Optional"}
            </span>
          </div>
          <div className="inline">
            <input
              type="text"
              aria-label="FFmpeg executable path"
              spellCheck={false}
              value={ffmpeg}
              onChange={(e) => change({ ffmpeg: e.target.value })}
              disabled={!!pending}
              placeholder={
                saved?.detected ||
                (mac
                  ? "/opt/homebrew/bin/ffmpeg"
                  : "C:\\ffmpeg\\bin\\ffmpeg.exe")
              }
            />
            {ffmpeg && (
              <button
                className="perm-link"
                onClick={() => change({ ffmpeg: "" })}
                disabled={!!pending}
              >
                Use auto
              </button>
            )}
            <button className="secondary" onClick={browse} disabled={disabled}>
              <FolderOpen />
              Browse
            </button>
          </div>
          <p>
            {available
              ? "Save to verify the executable. Choose only a trusted FFmpeg installation."
              : mac
                ? "Install with brew install ffmpeg, then select the executable. Original WAV needs no FFmpeg."
                : "Install FFmpeg and select ffmpeg.exe. Original WAV needs no FFmpeg."}
          </p>
        </div>
        {(!saved || error || result) && (
          <p
            className={error ? "perm-message" : "export-ok"}
            role={error ? "alert" : "status"}
          >
            {error ||
              result ||
              (!desktop
                ? "Open the desktop app to configure exports."
                : "Waiting for the local engine…")}
          </p>
        )}
        <div className="perm-between export-buttons">
          <button
            className="perm-link inline"
            disabled={!desktop}
            onClick={() => run("mcp_action", { action: "open_folder" })}
          >
            <FolderOpen />
            Open exports
          </button>
          <div className="inline">
            <button
              className="secondary"
              disabled={disabled || !available}
              onClick={() => apply(true)}
            >
              {pending === "convert" ? (
                <LoaderCircle className="spin" />
              ) : (
                <AudioLines />
              )}
              Convert file…
            </button>
            <button
              className="primary"
              disabled={disabled || (needs && !available)}
              onClick={() => apply()}
            >
              {pending === "save" && <LoaderCircle className="spin" />}Save
              defaults
            </button>
          </div>
        </div>
      </section>
      <section className="panel export-cli">
        <div>
          <h2>
            <Terminal />
            Command line
          </h2>
          <p>
            Keep TTS Studio running. Add the CLI folder to your PATH or use the
            full command below.
          </p>
        </div>
        {data.health?.cli_error ? (
          <p role="alert">{data.health.cli_error}</p>
        ) : (
          <code>
            {mac
              ? '"' + (data.health?.cli ?? "$HOME/.tts-studio/bin/tts") + '"'
              : '& "' +
                (data.health?.cli ?? "$HOME\\.tts-studio\\bin\\tts.cmd") +
                '"'}{" "}
            run kokoro "Hello" --format {format} --compression {compression}
          </code>
        )}
      </section>
    </div>
  );
}
