// rustup can install cargo without changing an existing shell's PATH.
import { homedir } from "node:os";
import { delimiter, join } from "node:path";
process.env.PATH +=
  delimiter + join(process.env.CARGO_HOME || join(homedir(), ".cargo"), "bin");
await import("@tauri-apps/cli/tauri.js");
