import { useState } from "react";
import {
  ChevronDown,
  Download,
  Globe2,
  Keyboard,
  LoaderCircle,
  Pause,
  Play,
  Search,
  SlidersHorizontal,
  Square,
  Trash2,
  X,
  TriangleAlert,
  AudioLines,
} from "lucide-react";
import {
  desktop,
  catalog,
  formatBytes,
  keys,
  providers,
  type Snapshot,
  type Model,
  type Save,
  type Run,
} from "../studio";
import { Wave } from "./Wave";
import { Brand } from "./Brand";

export function ModelHub({
  data,
  run,
  save,
  settings,
  error,
}: {
  error: string;
  data: Snapshot;
  run: Run;
  save: Save;
  settings: () => void;
}) {
  const { health: h, config: c } = data;
  const [query, search] = useState(""),
    [only, setOnly] = useState(false),
    [lang, setLang] = useState(""),
    [detail, inspect] = useState<Model>(),
    [remove, confirm] = useState<Model>(),
    [preview, open] = useState(false),
    [text, edit] = useState(
      "Welcome to TTS Studio. Select any text and use your shortcut to hear it read aloud.",
    ),
    [busy, lock] = useState("");
  const installed = catalog.filter(
    (m) => h?.models[m.id]?.state === "installed",
  );
  const source = only ? installed : catalog;
  const list = source.filter(
    (m) =>
      (!lang || m.languages.includes(lang)) &&
      [m.name, m.author, m.tag, ...m.languages]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase().trim()),
  );
  const active = catalog.find((m) => m.id === h?.model_id),
    loading = catalog.find((m) => m.id === h?.loading);
  const cloud = c.mode !== "local",
    ready = cloud || !!active;
  const variant = (m: Model) => (data.apple && m.mlx ? m.mlx : m.torch);
  async function act(m: Model, action: string) {
    lock(m.id);
    try {
      await run("model_action", { id: m.id, action });
    } finally {
      lock("");
    }
  }
  function controls(m: Model) {
    const e = h?.models[m.id],
      state = e?.state;
    const disabled = !!busy || !!h?.loading || (!h && desktop);
    if (loading === m || busy === m.id)
      return (
        <span className="inline">
          <LoaderCircle className="spin" />{" "}
          {loading === m ? "Loading" : "Working"}
        </span>
      );
    if (state === "updating")
      return (
        <span className="inline">
          <LoaderCircle className="spin" /> Updating…
        </span>
      );
    if (state === "installed")
      return (
        <div className="inline">
          {active !== m && (
            <button
              className="icon danger"
              aria-label={"Delete " + m.name}
              onClick={() => {
                inspect(undefined);
                confirm(m);
              }}
            >
              <Trash2 />
            </button>
          )}
          <button
            role="switch"
            aria-checked={active === m}
            className="toggle"
            disabled={disabled}
            onClick={() => act(m, active === m ? "unload" : "load")}
          >
            {active === m ? "Unload" : "Load"}
            <i />
          </button>
        </div>
      );
    if (
      state &&
      ["downloading", "paused", "error", "pausing", "cancelling"].includes(
        state,
      )
    ) {
      const running = state === "downloading",
        waiting = state === "pausing" || state === "cancelling",
        pct = Math.min(
          100,
          Math.round(((e?.done || 0) * 100) / (e?.total || Infinity)),
        );
      return (
        <div className="inline gap-1">
          <span className="mini">
            {state === "error"
              ? "Retry"
              : waiting
                ? "Stopping"
                : running
                  ? pct + "%"
                  : "Paused"}
          </span>
          <button
            className="icon"
            disabled={waiting}
            aria-label={running ? "Pause" : "Resume"}
            onClick={() => act(m, running ? "pause" : "download")}
          >
            {running ? <Pause /> : <Play />}
          </button>
          <button
            className="icon"
            disabled={waiting}
            aria-label="Cancel download"
            onClick={() => act(m, "cancel")}
          >
            <X />
          </button>
        </div>
      );
    }
    return (
      <button
        className="download"
        disabled={disabled}
        onClick={() => act(m, "download")}
      >
        <Download />
        Download
      </button>
    );
  }
  return (
    <>
      <section className={"hero " + (ready ? "loaded" : "")}>
        <Wave />
        <div className="relative">
          <div className="eyebrow">
            <i className={ready ? "light" : "light idle"} />
            {cloud ? "Cloud voice" : "Active model"}
          </div>
          <h2>
            {cloud
              ? providers[c.mode].name
              : loading
                ? "Loading " + loading.name
                : active?.name || "No model loaded"}
          </h2>
          <p>
            {cloud ? (
              c.providers[c.mode]?.model
            ) : loading ? (
              "Preparing the voice engine. The first load can take a few minutes."
            ) : active ? (
              <>
                {h?.device.toUpperCase()} · {formatBytes(h?.rss || 0)} in memory
                · {c.speed}× speed
              </>
            ) : (
              "Download and load a model below to start reading aloud."
            )}
          </p>
          <div className="hero-actions">
            {ready && (
              <button
                className="primary compact"
                onClick={() => (data.playing ? run("stop") : open(true))}
              >
                {data.playing ? (
                  <>
                    <Square />
                    Stop
                  </>
                ) : (
                  <>
                    <Play />
                    Test voice
                  </>
                )}
              </button>
            )}
            <button className="hotlink" onClick={settings}>
              <Keyboard />{" "}
              {c.selection_enabled ? "Read selection" : "Shortcut paused"}{" "}
              {c.selection_enabled &&
                keys(c.hotkey).map((k) => <kbd key={k}>{k}</kbd>)}
            </button>
          </div>
        </div>
      </section>
      <div className="toolbar">
        <div className="tabs">
          {["All models", "Downloaded"].map((title, i) => (
            <button
              key={title}
              aria-pressed={only === !!i}
              onClick={() => setOnly(!!i)}
            >
              {title}
              <b>{i ? installed.length : catalog.length}</b>
            </button>
          ))}
        </div>
        <div className="inline">
          <label className="search">
            <Search />
            <input
              placeholder="Search models"
              aria-label="Search models"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
            {query && (
              <button aria-label="Clear search" onClick={() => search("")}>
                <X />
              </button>
            )}
          </label>
          <label
            className={"filter " + (lang ? "selected" : "")}
            title={lang || "Filter by language"}
          >
            <SlidersHorizontal />
            {lang || "Filter"}
            <ChevronDown />
            <select
              aria-label="Filter by language"
              value={lang}
              onChange={(e) => setLang(e.target.value)}
            >
              <option value="">All languages</option>
              {[...new Set(catalog.flatMap((m) => m.languages))]
                .sort()
                .map((l) => (
                  <option key={l}>{l}</option>
                ))}
            </select>
          </label>
        </div>
      </div>
      <section className="library">
        <div className="model-row columns">
          <span>Model</span>
          <span>Languages</span>
          <span>Size</span>
          <span />
        </div>
        {list.map((m) => {
          const e = h?.models[m.id];
          return (
            <div
              className={"entry " + (m === active ? "current" : "")}
              key={m.id}
            >
              <div className="model-row">
                <button className="identity" onClick={() => inspect(m)}>
                  <Brand family={m.adapter} />
                  <div>
                    <strong>{m.name}</strong>
                    <small>
                      {m.author}
                      <em /> {m.tag}
                    </small>
                  </div>
                </button>
                <button
                  className="language"
                  title={m.languages.join(", ")}
                  onClick={() => inspect(m)}
                >
                  <Globe2 />
                  {m.languages.length} languages
                </button>
                <span className="size">
                  {e?.state === "installed"
                    ? formatBytes(e.bytes)
                    : e?.total
                      ? formatBytes(e.total)
                      : variant(m).size}
                </span>
                <div className="row-controls">{controls(m)}</div>
              </div>
              {e?.error && (
                <div className="warn">
                  <TriangleAlert />
                  {e.error}
                </div>
              )}
              {e?.state === "downloading" && (
                <progress value={e.done || 0} max={e.total || 1} />
              )}
            </div>
          );
        })}
        {!list.length && (
          <div className="empty">
            <AudioLines />
            <h3>
              {only && !installed.length
                ? "No downloads yet"
                : "No matching models"}
            </h3>
            <button
              onClick={() => {
                setOnly(false);
                setLang("");
                search("");
              }}
            >
              View all models
            </button>
          </div>
        )}
      </section>
      {(detail || remove || preview) && (
        <dialog
          ref={(el) => {
            if (el && !el.open) el.showModal();
          }}
          onCancel={() => {
            inspect(undefined);
            confirm(undefined);
            open(false);
          }}
          onClick={(e) => {
            if (e.currentTarget === e.target) {
              inspect(undefined);
              confirm(undefined);
              open(false);
            }
          }}
        >
          <div className="modal">
            <button
              className="icon close"
              aria-label="Close dialog"
              onClick={() => {
                inspect(undefined);
                confirm(undefined);
                open(false);
              }}
            >
              <X />
            </button>
            {detail ? (
              <>
                <Brand family={detail.adapter} />
                <h2>{detail.name}</h2>
                <p>{variant(detail).repo}</p>
                <h4>Supported languages</h4>
                <p>{detail.languages.join(", ")}</p>
                {detail.gated && (
                  <p className="warn">
                    Accept the model license on Hugging Face and set HF_TOKEN
                    before launching TTS Studio.
                  </p>
                )}
                <h4>{detail.clone ? "Reading language" : "Voice"}</h4>
                <select
                  aria-label="Voice"
                  value={c.voices[detail.id] || detail.voices[0]}
                  onChange={(e) =>
                    save({
                      voices: { ...c.voices, [detail.id]: e.target.value },
                    })
                  }
                >
                  {detail.voices.map((v, i) => (
                    <option key={v} value={v}>
                      {detail.clone ? detail.languages[i] : v}
                    </option>
                  ))}
                </select>
                <div className="flex justify-end">{controls(detail)}</div>
                {h?.models[detail.id]?.error && (
                  <p className="warn">{h.models[detail.id].error}</p>
                )}
              </>
            ) : remove ? (
              <>
                <h2>Delete {remove.name}?</h2>
                <p>
                  This will remove{" "}
                  {formatBytes(h?.models[remove.id].bytes || 0)} of model files
                  from this device.
                </p>
                <button
                  className="destructive"
                  onClick={() => {
                    act(remove, "delete");
                    confirm(undefined);
                  }}
                >
                  Delete model
                </button>
              </>
            ) : (
              <>
                <h2>Test voice</h2>
                <p>
                  {cloud
                    ? "Text will be sent to " + providers[c.mode].name
                    : active?.name}{" "}
                  · {c.speed}×
                </p>
                <textarea
                  aria-label="Preview text"
                  value={text}
                  onChange={(e) => edit(e.target.value)}
                />
                <button
                  className="primary"
                  disabled={!text.trim()}
                  onClick={() =>
                    data.playing ? run("stop") : run("preview", { text })
                  }
                >
                  {data.playing ? (
                    <>
                      <Square />
                      Stop
                    </>
                  ) : (
                    <>
                      <Play />
                      Read aloud
                    </>
                  )}
                </button>
              </>
            )}
            {error && (
              <p role="alert" className="warn">
                {error}
              </p>
            )}
          </div>
        </dialog>
      )}
    </>
  );
}
