import { useEffect, useState } from "react";
import {
  Boxes,
  Check,
  Copy,
  FileAudio2,
  FolderOpen,
  KeyRound,
  Link2,
  LockKeyhole,
  PlugZap,
  ArrowUpRight,
} from "lucide-react";
import { catalog, desktop, type Run, type Snapshot } from "../studio";
import "./mcp.css";

type Action =
  | "enable"
  | "disable"
  | "copy_token"
  | "copy_url"
  | "copy_config"
  | "open_folder";

export function McpSettings({
  data,
  run,
  models,
}: {
  data: Snapshot;
  run: Run;
  models: () => void;
}) {
  const status = data.health?.mcp;
  const enabled = !!status?.enabled;
  const online = !!status?.running;
  const [port, edit] = useState<string>();
  const [working, setWorking] = useState<Action>();
  const [copied, setCopied] = useState<Action>();
  const [confirm, setConfirm] = useState(false);
  const value = port ?? String(status?.port ?? 17843);
  const valid =
    /^\d+$/.test(value) && Number(value) >= 1024 && Number(value) <= 65535;
  const url = "http://127.0.0.1:" + status?.port + "/mcp";
  const loaded = catalog.find((m) => m.id === data.health?.model_id);
  const installed = Object.values(data.health?.models || {}).filter(
    (m) => m.state === "installed",
  ).length;
  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(undefined), 2200);
    return () => window.clearTimeout(timer);
  }, [copied]);
  async function perform(action: Action) {
    setWorking(action);
    setCopied(undefined);
    try {
      const ok = await run("mcp_action", {
        action,
        ...(action === "enable" ? { port: Number(value) } : {}),
      });
      if (ok && action.startsWith("copy_")) setCopied(action);
      if (ok && action === "enable") edit(undefined);
      if (ok) setConfirm(false);
    } finally {
      setWorking(undefined);
    }
  }
  function copy(action: Action, label: string) {
    return (
      <button
        className="perm-link inline"
        onClick={() => perform(action)}
        disabled={!!working}
      >
        {copied === action ? <Check /> : <Copy />}
        <span aria-live="polite">{copied === action ? "Copied" : label}</span>
      </button>
    );
  }
  return (
    <div className="permissions mcp">
      <section className="panel">
        <div className="perm-between">
          <div>
            <h2 id="server-title">
              <PlugZap />
              Local MCP server
              <span
                role="status"
                className={
                  "perm-chip " + (online ? "granted" : enabled ? "needed" : "")
                }
              >
                {online && <i className="light" />}
                {working === "enable"
                  ? "Starting…"
                  : working === "disable"
                    ? "Stopping…"
                    : online
                      ? "Running"
                      : enabled
                        ? "Unavailable"
                        : "Off"}
              </span>
            </h2>
            <p>
              Let trusted agents on this computer load installed models and
              create audio files.
            </p>
          </div>
          <button
            className="toggle"
            role="switch"
            aria-labelledby="server-title"
            aria-checked={enabled}
            disabled={!desktop || !status || !!working || (!enabled && !valid)}
            onClick={() => (enabled ? setConfirm(!confirm) : perform("enable"))}
          >
            <i />
          </button>
        </div>
        {!status && (
          <p className="perm-message">
            {!desktop
              ? "Open TTS Studio on your desktop to start the server."
              : "Waiting for the local engine. Complete setup in Model Hub."}
          </p>
        )}
        {status?.error && (
          <p className="perm-message" role="alert">
            {status.error} Turn off MCP to change the port.
          </p>
        )}
        {confirm && (
          <div className="perm-confirm" role="group" aria-label="Stop server">
            <p>
              Stop MCP and revoke the token? Agents will need a new token to
              reconnect.
            </p>
            <button
              className="secondary"
              disabled={!!working}
              onClick={() => setConfirm(false)}
            >
              Cancel
            </button>
            <button
              className="destructive"
              disabled={!!working}
              onClick={() => perform("disable")}
            >
              Stop server
            </button>
          </div>
        )}
        {!enabled && (
          <div className="mcp-section">
            <div className="perm-between">
              <div>
                <h3>Local port</h3>
                <p>Use the default unless another app needs this port.</p>
              </div>
              <input
                type="number"
                aria-label="Local port"
                min={1024}
                max={65535}
                value={value}
                disabled={!!working}
                aria-invalid={!valid}
                onChange={(e) => edit(e.target.value)}
              />
            </div>
            {!valid && (
              <p className="perm-message" role="alert">
                Enter a port from 1024 to 65535.
              </p>
            )}
            <div className="perm-guide">
              <h3 className="inline">
                <LockKeyhole />
                Private by default
              </h3>
              <p>
                Turn on the server to get a local URL and a bearer token. It
                starts with TTS Studio until you turn it off. Quitting the app
                closes the connection.
              </p>
            </div>
          </div>
        )}
        {online && (
          <div className="mcp-section">
            <div className="perm-between">
              <h3>Connect an agent</h3>
              {copy("copy_config", "Copy JSON with token")}
            </div>
            <p>
              Choose Streamable HTTP in your agent and enter these details. Keep
              the token and copied JSON private.
            </p>
            <div className="mcp-fields">
              <div>
                <span>
                  <Link2 />
                  Server URL
                </span>
                <code>{url}</code>
                {copy("copy_url", "Copy URL")}
              </div>
              <div>
                <span>
                  <KeyRound />
                  Bearer token
                </span>
                <code aria-label="Token hidden">••••••••••••••••</code>
                {copy("copy_token", "Copy token")}
              </div>
            </div>
            <details>
              <summary>Set up Codex</summary>
              <p>
                Set the <code>TTS_STUDIO_TOKEN</code> environment variable to
                the copied token where Codex runs. Add this to{" "}
                <code>~/.codex/config.toml</code> and restart Codex.
              </p>
              <pre>
                {'[mcp_servers.tts_studio]\nurl = "' +
                  url +
                  '"\nbearer_token_env_var = "TTS_STUDIO_TOKEN"'}
              </pre>
            </details>
          </div>
        )}
      </section>
      <section className="panel">
        <h2>
          <Boxes />
          Models &amp; audio
        </h2>
        <div className="perm-between">
          <div>
            <h3>
              {loaded
                ? loaded.name + " loaded"
                : installed
                  ? installed +
                    " installed model" +
                    (installed === 1 ? "" : "s")
                  : "Download a model to get started"}
            </h3>
            <p>
              {installed
                ? "Agents share one local model with the reader. Loading a different model replaces it."
                : "Start with Kokoro in Model Hub. Agents can only load installed models."}
            </p>
          </div>
          <button className="secondary" onClick={models}>
            Model Hub <ArrowUpRight />
          </button>
        </div>
        <div className="perm-between mcp-files">
          <div>
            <h3 className="inline">
              <FileAudio2 />
              {status?.exporting ? "Generating audio…" : "Audio exports"}
            </h3>
            <p>{status?.folder ?? "~/.tts-studio/exports"}</p>
            {status?.last_file && <small>Latest · {status.last_file}</small>}
          </div>
          <button
            className="secondary"
            onClick={() => perform("open_folder")}
            disabled={!desktop || !!working}
          >
            <FolderOpen />
            Open folder
          </button>
        </div>
        {online && installed > 0 && (
          <div className="perm-guide">
            <h3>Try this in your agent</h3>
            <p>
              “Use TTS Studio to list installed models, load{" "}
              {loaded?.name ??
                (data.health?.models.kokoro?.state === "installed"
                  ? "Kokoro"
                  : "one")}
              , and synthesize ‘Hello from my local voice’ as a WAV. Give me the
              file path.”
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
