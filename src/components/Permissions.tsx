import { useCallback, useEffect, useRef, useState } from "react";
import {
  Accessibility,
  ArrowUpRight,
  Check,
  CircleAlert,
  CircleCheck,
  FolderOpen,
  Keyboard,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  ChevronDown,
} from "lucide-react";
import {
  command,
  desktop,
  keys,
  mac,
  subscribe,
  type Save,
  type Snapshot,
} from "../studio";
import "./permissions.css";

interface Access {
  accessibility: boolean;
  post_events: boolean;
  input_monitoring: boolean;
  app_path: string;
}
type Pane = "accessibility" | "input_monitoring";
type Action = Pane | "reveal" | "restart";
const labels = {
  accessibility: "Accessibility",
  input_monitoring: "Input Monitoring",
};

function ShortcutTest({
  data,
  shortcuts,
  blocked,
}: {
  data: Snapshot;
  shortcuts: () => void;
  blocked: boolean;
}) {
  const [phase, set] = useState<"idle" | "listening" | "success" | "missed">(
    "idle",
  );
  const [error, problem] = useState("");
  const listening = phase === "listening";
  const enabled = data.config.selection_enabled;
  const failed = data.shortcut_error;

  useEffect(() => {
    if (!listening || !enabled) return;
    let active = true;
    const end = (result: "idle" | "success" | "missed") => {
      if (active) set(result);
    };
    const off = subscribe("shortcut-detected", () => end("success"));
    const blur = () => end("idle");
    window.addEventListener("blur", blur);
    const timer = window.setTimeout(() => end("missed"), 12000);
    void command("test_shortcut", { enabled: true }).catch((e) => {
      if (active) {
        problem(String(e));
        set("idle");
      }
    });
    return () => {
      active = false;
      off();
      window.clearTimeout(timer);
      window.removeEventListener("blur", blur);
      void command("test_shortcut", { enabled: false }).catch(() => {});
    };
  }, [listening, enabled]);

  if (!enabled) return null;
  return (
    <section className="panel test-panel">
      <div className="perm-between">
        <div>
          <h2>
            <Keyboard />
            Test your shortcut
          </h2>
          <p role="status">
            {failed ||
              error ||
              (listening
                ? "Press your shortcut in this window. Switching apps cancels the test."
                : phase === "success"
                  ? blocked
                    ? "Shortcut detected. Allow Accessibility above to read a selection."
                    : "Shortcut detected. Load a voice, then select text in another app and press it again."
                  : phase === "missed"
                    ? "No shortcut detected. Try a different combination or check keyboard access."
                    : "Check whether the app detects your keys without reading the clipboard.")}
          </p>
        </div>
        {phase === "success" && <CircleCheck className="perm-good" />}
      </div>
      <div className="binding">
        <span>
          {keys(data.config.hotkey).map((k) => (
            <kbd key={k}>{k}</kbd>
          ))}
        </span>
        <div className="inline">
          {!listening && (
            <button className="perm-link" onClick={shortcuts}>
              Change shortcut
            </button>
          )}
          {!failed && (
            <button
              className="secondary"
              disabled={!desktop || data.playing}
              onClick={() => {
                problem("");
                set(listening ? "idle" : "listening");
              }}
            >
              {listening
                ? "Cancel test"
                : phase === "idle"
                  ? "Test shortcut"
                  : "Test again"}
            </button>
          )}
        </div>
      </div>
      {data.playing && <small>Stop playback to test your shortcut.</small>}
    </section>
  );
}

export function Permissions({
  data,
  save,
  denied,
  shortcuts,
}: {
  data: Snapshot;
  save: Save;
  denied: number;
  shortcuts: () => void;
}) {
  const [access, update] = useState<Access | null>();
  const [error, report] = useState("");
  const [pending, setPending] = useState(false);
  const [checking, setChecking] = useState(false);
  const [guide, showGuide] = useState<Pane>("accessibility");
  const [restart, confirmRestart] = useState(false);
  const [checked, setChecked] = useState(false);
  const revision = useRef(0);
  const enabled = data.config.selection_enabled;
  const isMac = access === undefined ? mac : access !== null;
  const canCopy = access && access.accessibility && access.post_events;
  const check = useCallback(async (manual = false) => {
    if (!desktop) return;
    const id = ++revision.current;
    if (manual) setChecking(true);
    try {
      const result = await command<Access | null>("permission_status");
      if (id !== revision.current) return;
      update(result);
      report("");
      if (manual) setChecked(true);
    } catch (e) {
      if (id === revision.current) {
        update(undefined);
        report("Couldn’t check access. " + String(e));
      }
    } finally {
      if (id === revision.current) setChecking(false);
    }
  }, []);
  useEffect(() => {
    showGuide("accessibility");
    const refresh = () => void check();
    refresh();
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      ++revision.current;
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [check, denied]);
  useEffect(() => {
    if (!checked) return;
    const timer = setTimeout(() => setChecked(false), 2200);
    return () => clearTimeout(timer);
  }, [checked]);

  const action = async (target: Action) => {
    report("");
    setChecked(false);
    setPending(true);
    if (target === "accessibility" || target === "input_monitoring")
      showGuide(target);
    try {
      await command("permission_action", { action: target });
    } catch (e) {
      report(String(e));
    } finally {
      setPending(false);
      confirmRestart(false);
    }
  };
  const toggle = async () => {
    setPending(true);
    try {
      await save({ selection_enabled: !enabled });
    } finally {
      setPending(false);
    }
  };
  const appName = access?.app_path.split("/").pop() || "TTS Studio.app";
  const current =
    guide === "accessibility" ? canCopy : access?.input_monitoring;
  const needsHelp = enabled && access && !current;
  const busy =
    data.playing ||
    data.health?.loading ||
    Object.values(data.health?.models || {}).some((m) =>
      ["downloading", "pausing", "cancelling", "updating"].includes(m.state),
    );
  return (
    <div className="permissions">
      <section className="panel perm-panel" aria-labelledby="permissions-title">
        <div className="perm-between">
          <h2 id="permissions-title">
            <ShieldCheck />
            Permissions
          </h2>
          {isMac && (
            <button
              className="perm-link inline"
              disabled={!desktop || checking}
              onClick={() => check(true)}
            >
              {checked ? (
                <Check />
              ) : (
                <RefreshCw className={checking ? "spin" : ""} />
              )}
              <span aria-live="polite">
                {checking
                  ? "Checking…"
                  : checked
                    ? "Checked just now"
                    : "Check again"}
              </span>
            </button>
          )}
        </div>
        <div className="perm-between perm-toggle">
          <div>
            <h3 id="selection-title">Read selections across apps</h3>
            <p>
              {enabled
                ? "Use your global shortcut to copy and read selected text."
                : "Shortcut paused. Test voice still works in Model Hub."}
            </p>
          </div>
          <button
            className="toggle"
            role="switch"
            aria-checked={enabled}
            aria-labelledby="selection-title"
            disabled={!desktop || pending}
            onClick={toggle}
          >
            <i />
          </button>
        </div>
        {!desktop && (
          <p className="perm-message">
            Open the desktop app to check and manage permissions.
          </p>
        )}
        {error && (
          <p className="perm-message" role="alert">
            {error}
          </p>
        )}
        {isMac ? (
          <>
            <div className="perm-caption">
              macOS access{" "}
              <span>Change these switches in System Settings.</span>
            </div>
            {(["accessibility", "input_monitoring"] as const).map((pane) => {
              const required = pane === "accessibility";
              const Icon = required ? Accessibility : Keyboard;
              const available = required ? canCopy : access?.input_monitoring;
              const attention = required && enabled && available === false;
              return (
                <div key={pane} className="perm-row">
                  <span className="perm-icon">
                    <Icon />
                  </span>
                  <div>
                    <div className="perm-heading">
                      <h3>{labels[pane]}</h3>
                      <span
                        className={
                          "perm-chip " +
                          (available ? "granted" : attention ? "needed" : "")
                        }
                      >
                        {available ? (
                          <CircleCheck />
                        ) : attention ? (
                          <CircleAlert />
                        ) : null}
                        {available
                          ? "Available"
                          : available === false
                            ? attention
                              ? "Action needed"
                              : "Off"
                            : desktop && !error
                              ? "Checking…"
                              : "Unknown"}
                      </span>
                    </div>
                    <p>
                      {required
                        ? access?.accessibility && !access.post_events
                          ? "Access is listed, but macOS still blocks ⌘C. Restart TTS Studio and check again."
                          : "Required to send ⌘C to the app you’re reading from."
                        : "Optional. Check this if a key like Right Option goes undetected."}
                    </p>
                  </div>
                  <button
                    className={attention ? "primary" : "secondary"}
                    disabled={!desktop || pending}
                    aria-label={"Open " + labels[pane] + " in System Settings"}
                    onClick={() => action(pane)}
                  >
                    {attention ? "Open Accessibility" : "Manage"}
                    <ArrowUpRight />
                  </button>
                </div>
              );
            })}
            <div className={"perm-guide " + (needsHelp ? "attention" : "")}>
              <div role="status">
                <h3>
                  {!enabled
                    ? "The shortcut is off in TTS Studio"
                    : !access
                      ? "System Settings → Privacy & Security"
                      : needsHelp
                        ? guide === "accessibility"
                          ? denied
                            ? "macOS blocked Copy. Allow access to read selections."
                            : "Allow TTS Studio to copy your selection"
                          : "Enable keyboard access if needed"
                        : !canCopy
                          ? "Accessibility is still needed to copy text"
                          : "You’re ready to copy selections"}
                </h3>
                <p>
                  {!enabled ? (
                    "To revoke system access too, choose Manage and turn off TTS Studio in each pane."
                  ) : !access ? (
                    "Choose a permission above to open its controls."
                  ) : needsHelp || !canCopy ? (
                    <>
                      In Privacy &amp; Security →{" "}
                      <strong>
                        {needsHelp ? labels[guide] : "Accessibility"}
                      </strong>
                      , turn on <strong>TTS Studio</strong>. Return here to
                      check automatically.
                    </>
                  ) : (
                    "Select text in another app and try your shortcut. To revoke access, choose Manage and turn off TTS Studio."
                  )}
                </p>
              </div>
              <details key={String(denied)} open={!!needsHelp}>
                <summary>
                  <ChevronDown />
                  Already enabled or missing from the list?
                </summary>
                <p>
                  Use Show in Finder to locate this copy. Remove any outdated
                  TTS Studio entry with −, then use + to add the current app. If
                  macOS asks, quit and reopen it.
                </p>
                <div className="app-location">
                  <code title={access?.app_path}>
                    {access?.app_path || appName}
                  </code>
                  <button
                    className="perm-link"
                    disabled={!desktop || pending}
                    onClick={() => action("reveal")}
                  >
                    <FolderOpen />
                    Show in Finder
                  </button>
                </div>
                {restart ? (
                  <div className="perm-confirm">
                    <p>
                      Restart TTS Studio? You’ll need to load your model again.
                    </p>
                    <button
                      className="secondary"
                      onClick={() => confirmRestart(false)}
                    >
                      Cancel
                    </button>
                    <button
                      className="primary"
                      disabled={pending || !!busy}
                      onClick={() => action("restart")}
                    >
                      Restart now
                    </button>
                  </div>
                ) : (
                  <button
                    className="perm-link"
                    disabled={!desktop || pending || !!busy}
                    onClick={() => confirmRestart(true)}
                  >
                    <RotateCcw />
                    Restart TTS Studio
                  </button>
                )}
                {busy && (
                  <p>
                    Stop playback and finish or pause model operations before
                    restarting.
                  </p>
                )}
              </details>
            </div>
          </>
        ) : (
          <div className="perm-guide">
            <h3>Windows app access</h3>
            <p>
              Windows uses the access level of each app. Run TTS Studio and the
              app you’re reading from as a standard user. Check that Ctrl+C
              works in that app.
            </p>
          </div>
        )}
      </section>
      <ShortcutTest
        key={String(enabled) + data.config.hotkey}
        data={data}
        blocked={!!access && !canCopy}
        shortcuts={shortcuts}
      />
    </div>
  );
}
