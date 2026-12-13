import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import raw from "../sidecar/catalog.json";

export const desktop = isTauri();
export const mac = /Mac/.test(navigator.platform);
export const catalog = raw;
export type Model = (typeof raw)[number];
export interface Provider {
  model: string;
  voice: string;
  url: string;
  keyed: boolean;
}
export interface Config {
  selection_enabled: boolean;
  speed: number;
  hotkey: string;
  mode: string;
  reference: string;
  providers: Record<string, Provider>;
  voices: Record<string, string>;
}
export interface Entry {
  state: string;
  bytes: number;
  error?: string;
  total?: number;
  done?: number;
}
export type AudioFormat = "wav" | "mp3" | "webm" | "m4a";
export type Compression = "none" | "low" | "medium" | "high";
export interface ExportDefaults {
  format: AudioFormat;
  compression: Compression;
  ffmpeg: string;
  detected: string;
  profiles: Record<AudioFormat, Record<Compression, string>>;
}
export interface Snapshot {
  config: Config;
  apple: boolean;
  playing: boolean;
  shortcut_error?: string;
  setup: { message?: string; phase?: string };
  health: null | {
    audio?: ExportDefaults;
    cli?: string;
    cli_error?: string | null;
    mcp?: {
      enabled: boolean;
      running: boolean;
      exporting: boolean;
      port: number;
      error: string | null;
      folder: string;
      last_file: string | null;
    };
    models: Record<string, Entry>;
    free: number;
    rss: number;
    device: string;
    model_id: string | null;
    loading: string | null;
  };
}
export const initial: Snapshot = {
  config: {
    selection_enabled: true,
    mode: "local",
    hotkey: mac ? "AltRight" : "ControlRight",
    speed: 1,
    reference: "",
    providers: {},
    voices: {},
  },
  apple: mac,
  playing: false,
  setup: {},
  health: null,
};
export const providers: Record<
  string,
  { name: string; model: string; voice: string }
> = {
  fish: { name: "Fish Audio", model: "s2-pro", voice: "" },
  openrouter: {
    name: "OpenRouter",
    model: "fish-audio/s3-pro:free",
    voice: "alloy",
  },
  vercel: { name: "Vercel AI Gateway", model: "openai/tts-1", voice: "alloy" },
  custom: { name: "Custom OpenAI-compatible", model: "tts-1", voice: "alloy" },
};
export const formatBytes = (bytes: number) => {
  if (!bytes) return "0 B";
  const unit = Math.min(4, Math.floor(Math.log(bytes) / Math.log(1000)));
  return (
    +(bytes / 1000 ** unit).toFixed(unit > 2 ? 2 : 1) +
    " " +
    ["B", "KB", "MB", "GB", "TB"][unit]
  );
};
export function keys(h: string) {
  return h
    .replace("AltRight", mac ? "Right Option" : "Right Alt")
    .replace("ControlRight", "Right Ctrl")
    .replace("ShiftRight", "Right Shift")
    .replace("MetaRight", mac ? "Right Command" : "Right Win")
    .replace("Super", mac ? "⌘" : "Win")
    .replace("Control", "Ctrl")
    .replace("Alt", mac ? "Option" : "Alt")
    .replace("Semicolon", ";")
    .replace(/Key([A-Z])/, "$1")
    .replace("Digit", "")
    .split("+");
}
export function command<T = void>(
  name: string,
  args?: Record<string, unknown>,
) {
  return desktop
    ? invoke<T>(name, args)
    : Promise.reject(new Error("Open the Tauri app to use desktop features."));
}
export function subscribe<T>(event: string, fn: (data: T) => void) {
  if (!desktop) return () => {};
  const off = listen<T>(event, (e) => fn(e.payload));
  return () => {
    void off.then((f) => f());
  };
}
export type Save = (
  patch: Partial<Config>,
  extra?: Record<string, unknown>,
) => Promise<boolean>;
export type Run = (
  name: string,
  args?: Record<string, unknown>,
) => Promise<boolean>;
