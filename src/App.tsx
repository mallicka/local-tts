import { useState, useRef, useCallback, useEffect } from "react";
import {
  Boxes,
  Cloud,
  Keyboard,
  HardDrive,
  Monitor,
  AudioLines,
  X,
  Cpu,
  LoaderCircle,
  Square,
  Settings,
} from "lucide-react";
import {
  command,
  desktop,
  formatBytes,
  initial,
  subscribe,
  type Snapshot,
  type Run,
  type Save,
} from "./studio";
import { AudioSettings } from "./components/AudioSettings";
import { CloudSettings } from "./components/CloudSettings";
import { ModelHub } from "./components/ModelHub";
import { ExportSettings } from "./components/ExportSettings";
import { McpSettings } from "./components/McpSettings";
import { Permissions } from "./components/Permissions";

const pages = ["Model Hub", "Cloud APIs", "Shortcuts & Audio", "Settings"];
export default function App() {
  const [page, navigate] = useState(0),
    [data, set] = useState(initial),
    [section, setSection] = useState("permissions"),
    [denied, setDenied] = useState(0),
    [error, notify] = useState("");
  useEffect(() => {
    document.querySelector("main")?.scrollTo(0, 0);
  }, [page]);
  const openPermissions = useCallback(() => {
    setSection("permissions");
    navigate(3);
  }, []);
  const latest = useRef(initial),
    revision = useRef(0);
  const refresh = useCallback(async () => {
    if (!desktop) return;
    const r = ++revision.current;
    try {
      const v = await command<Snapshot>("snapshot");
      if (r === revision.current) {
        v.setup ??= {};
        latest.current = v;
        set(v);
      }
    } catch (e) {
      notify(String(e));
    }
  }, []);
  const run: Run = useCallback(
    async (name, args) => {
      try {
        notify("");
        await command(name, args);
        await refresh();
        return true;
      } catch (e) {
        notify(String(e));
        return false;
      }
    },
    [refresh],
  );
  const save: Save = useCallback(
    (patch, extra) =>
      run("configure", {
        config: { ...latest.current.config, ...patch },
        ...extra,
      }),
    [run],
  );
  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, 1300);
    const off = [
      subscribe("refresh", refresh),
      subscribe("playback", refresh),
      subscribe("setup-progress", refresh),
      subscribe("settings", () => navigate(2)),
      subscribe("permissions", openPermissions),
      subscribe("copy-denied", () => {
        notify("");
        setDenied((count) => count + 1);
        openPermissions();
        document.querySelector("main")?.scrollTo(0, 0);
      }),
      subscribe<string>("problem", notify),
    ];
    return () => {
      clearInterval(timer);
      off.forEach((f) => f());
    };
  }, [refresh, openPermissions]);
  const { health: h, config: c, setup } = data;
  const bytes = Object.values(h?.models || {}).reduce((s, m) => s + m.bytes, 0);
  const local = c.mode === "local";
  return (
    <div className="app">
      <aside>
        <div className="logo">
          <span>
            <AudioLines size={24} strokeWidth={2.4} />
          </span>
          TTS Studio
        </div>
        <nav>
          {[Boxes, Cloud, Keyboard, Settings].map((Icon, i) => (
            <button
              key={i}
              aria-current={page === i ? "page" : undefined}
              onClick={() => navigate(i)}
            >
              <Icon />
              {pages[i]}
            </button>
          ))}
        </nav>
        <div className="grow" />
        <div className="storage">
          <strong>
            <HardDrive />
            Model storage
          </strong>
          <div className="track">
            <div
              style={{
                width: (h ? (100 * bytes) / (bytes + h.free) : 0) + "%",
              }}
            />
          </div>
          <small>
            {formatBytes(bytes)} used
            {h ? " · " + formatBytes(h.free) + " free" : ""}
          </small>
        </div>
        <div className="engine">
          <div className="chip">
            <Cpu />
          </div>
          <div>
            <strong>Local engine</strong>
            <small>
              <i className={"light " + (h ? "" : "idle")} />
              {h
                ? "Ready · " + h.device.toUpperCase()
                : !desktop
                  ? "Desktop only"
                  : setup.phase === "error"
                    ? "Offline"
                    : "Starting…"}
            </small>
          </div>
        </div>
      </aside>
      <main>
        <div className="content">
          <header>
            <h1>{pages[page]}</h1>
            <div className="inline">
              {data.playing && (
                <button className="secondary" onClick={() => run("stop")}>
                  <Square />
                  Stop
                </button>
              )}
              <div className="mode">
                <button
                  aria-pressed={local}
                  onClick={() => !local && save({ mode: "local" })}
                >
                  <Monitor />
                  Local
                </button>
                <button aria-pressed={!local} onClick={() => navigate(1)}>
                  <Cloud />
                  Cloud
                </button>
              </div>
            </div>
          </header>
          {desktop && !h && setup.message && (
            <div className="banner">
              {setup.phase === "error" ? (
                <button onClick={() => run("start_engine")}>Retry</button>
              ) : (
                <LoaderCircle className="spin" />
              )}
              {setup.message}
            </div>
          )}
          {data.shortcut_error && page !== 3 && (
            <div className="warn">{data.shortcut_error}</div>
          )}
          {page === 0 ? (
            <ModelHub
              data={data}
              save={save}
              run={run}
              settings={() =>
                c.selection_enabled ? navigate(2) : openPermissions()
              }
              error={error}
            />
          ) : page === 1 ? (
            <CloudSettings config={c} save={save} />
          ) : page === 2 ? (
            <AudioSettings
              config={c}
              save={save}
              permissions={openPermissions}
            />
          ) : (
            <>
              <div
                className="tabs settings-tabs"
                role="group"
                aria-label="Settings section"
              >
                <button
                  aria-pressed={section === "permissions"}
                  onClick={() => setSection("permissions")}
                >
                  Permissions
                </button>
                <button
                  aria-pressed={section === "mcp"}
                  onClick={() => setSection("mcp")}
                >
                  MCP server{" "}
                  {h?.mcp?.running && (
                    <i aria-label="Running" className="light" />
                  )}
                </button>
                <button
                  aria-pressed={section === "audio"}
                  onClick={() => setSection("audio")}
                >
                  Audio exports
                </button>
              </div>
              {section === "audio" ? (
                <ExportSettings data={data} run={run} refresh={refresh} />
              ) : section === "mcp" ? (
                <McpSettings data={data} run={run} models={() => navigate(0)} />
              ) : (
                <Permissions
                  data={data}
                  save={save}
                  denied={denied}
                  shortcuts={() => navigate(2)}
                />
              )}
            </>
          )}
        </div>
      </main>
      {error && (
        <div className="toast" role="alert">
          {error}
          <button
            className="icon"
            aria-label="Dismiss"
            onClick={() => notify("")}
          >
            <X />
          </button>
        </div>
      )}
    </div>
  );
}
