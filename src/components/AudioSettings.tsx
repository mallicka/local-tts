import { useEffect, useState } from "react";
import { Keyboard, Gauge, FileAudio2, FolderOpen, X } from "lucide-react";
import { open } from "@tauri-apps/plugin-dialog";
import { keys, mac, command, desktop, type Config, type Save } from "../studio";

export function AudioSettings({
  config: c,
  save,
  permissions,
}: {
  config: Config;
  save: Save;
  permissions: () => void;
}) {
  const [record, set] = useState(false),
    [speed, slide] = useState(c.speed),
    [error, problem] = useState("");
  useEffect(() => {
    if (!record) return;
    const cancel = () => set(false);
    const take = (event: KeyboardEvent) => {
      event.preventDefault();
      if (event.key === "Escape") {
        cancel();
        return;
      }
      const single = [
        "AltRight",
        "ControlRight",
        "ShiftRight",
        "MetaRight",
      ].includes(event.code);
      if (event.type === "keyup" && !single) return;
      if (
        event.type === "keydown" &&
        /^(Alt|Control|Shift|Meta)/.test(event.code)
      )
        return;
      const combo = [
        event.ctrlKey ? "Control" : "",
        event.metaKey ? "Super" : "",
        event.altKey ? "Alt" : "",
        event.shiftKey ? "Shift" : "",
        event.code,
      ].filter(Boolean);
      if (!single && combo.length === 1 && !/^F\d+$/.test(event.code)) {
        problem("Use a modifier with this key.");
        return;
      }
      problem("");
      void save({ hotkey: single ? event.code : combo.join("+") });
      cancel();
    };
    window.addEventListener("blur", cancel);
    window.addEventListener("keydown", take);
    window.addEventListener("keyup", take);
    if (desktop) void command("recording", { enabled: true });
    return () => {
      window.removeEventListener("blur", cancel);
      window.removeEventListener("keydown", take);
      window.removeEventListener("keyup", take);
      if (desktop) void command("recording", { enabled: false });
    };
  }, [record, save]);
  async function pick() {
    try {
      if (!desktop) throw Error("Use the desktop app to select audio.");
      const reference = await open({
        multiple: false,
        filters: [
          { name: "Reference audio", extensions: ["wav", "mp3", "flac"] },
        ],
      });
      if (reference) void save({ reference });
    } catch (e) {
      problem(String(e));
    }
  }
  return (
    <div className="settings">
      <p>Control reading across all your apps.</p>
      <section className="panel">
        <h2>
          <Keyboard />
          Read selection
        </h2>
        <p>
          Select text anywhere and press your shortcut. Press it again to stop.
        </p>
        <div className="binding">
          <span>
            {record
              ? "Listening… Esc to cancel"
              : keys(c.hotkey).map((k) => <kbd key={k}>{k}</kbd>)}
          </span>
          <button className="secondary" onClick={() => set(!record)}>
            {record ? "Cancel" : "Record shortcut"}
          </button>
        </div>
        <div className="permission-link">
          <small>
            {!c.selection_enabled
              ? "Selection reading is paused."
              : mac
                ? "Can’t read a selection? Check access for this copy of TTS Studio."
                : "Run both apps at the same privilege level."}
          </small>
          <button onClick={permissions}>Manage permissions →</button>
        </div>
        {error && <p className="warn">{error}</p>}
      </section>
      <section className="panel">
        <h2>
          <Gauge />
          Playback speed <span className="pill">{speed.toFixed(2)}×</span>
        </h2>
        <input
          aria-label="Playback speed"
          type="range"
          min=".75"
          max="2"
          step=".05"
          value={speed}
          onChange={(e) => slide(+e.target.value)}
          onPointerUp={(e) => save({ speed: +e.currentTarget.value })}
          onKeyUp={(e) => save({ speed: +e.currentTarget.value })}
        />
        <div className="flex justify-between">
          <small>0.75×</small>
          <button
            onClick={() => {
              slide(1);
              save({ speed: 1 });
            }}
          >
            Reset to 1×
          </button>
          <small>2×</small>
        </div>
      </section>
      <section className="panel">
        <h2>
          <FileAudio2 />
          Reference audio
        </h2>
        <p>
          Optional for Chatterbox voice cloning. Choose a clean recording you
          have permission to use. Audio stays on this device.
        </p>
        <div className="inline">
          <button className="secondary" onClick={pick}>
            <FolderOpen />
            {c.reference
              ? c.reference.split(/[\\/]/).pop()
              : "Choose audio file"}
          </button>
          {c.reference && (
            <button
              className="icon"
              aria-label="Remove reference"
              onClick={() => save({ reference: "" })}
            >
              <X />
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
