# Production readiness for the current code

[Documentation home](README.md) · [Test gates](testing-and-release.md)

The distinction that matters is what runs after installation. The binary embeds React and carries Python source as resources. At runtime Rust downloads uv if absent, provisions Python and installs dependencies. Python may install more packages and fetch source for a model when it loads. Signing the outer installer alone does not authenticate all future downloads.

## Current evidence

The initial development pass produced a locally signed Apple Silicon app, tested Kokoro synthesis over loopback including cancellation and a second request, and cross-checked the Windows Rust target. That evidence covers one model, device and local runtime. Reproduce it against a specific release commit before relying on it. Windows cross-compilation checks do not verify linking, the installer, audio, GPU drivers, Credential Manager or shortcut behavior.

## Engineering gates by channel

| Area and code | Current state | Work and acceptance evidence |
| --- | --- | --- |
| [Overlay configuration](../src-tauri/tauri.conf.json) and [Cargo features](../src-tauri/Cargo.toml) | Private macOS API enabled for transparency in both places | For the Mac App Store, exclude the feature from the resolved Cargo graph and turn off private API configuration. Replace transparency with a supported window. Verify the release binary and app review validation. |
| [Bootstrap](../src-tauri/src/sidecar.rs), [runtime](../sidecar/runtime.py) | Executable downloads at setup and on first model load | For the Mac App Store ship a self-contained runtime or replace it. No runtime installer, pip, package manager or remote Python source. For other channels pin and integrity-check dependencies, document network use and test blocked downloads. |
| [Model library](../sidecar/library.py) | Hub revision chosen at download, LFS SHA-256 checked when available | Approve exact revisions and record allowed filenames and hashes before release. Reject unexpected revisions and executable payloads. Validate auxiliary tokenizers and codecs. Re-run with denied network access after warm-up. |
| [Clipboard](../src-tauri/src/clipboard.rs) and [hotkeys](../src-tauri/src/hotkey.rs) | Right-side key polling, global shortcut plugin and synthesized Copy | Prove permission denial, rich-format restore, stale selection rejection and keyboard layout behavior. For sandbox builds, prioritize explicit paste or user-invoked Services. Do not promise capture in every app. |
| [Files and secrets](../src-tauri/src/models.rs) | Settings under the home directory, credential entries in the OS vault, reference file stored as a path | Use container-aware storage for Store editions. Test key persistence after upgrades and app identity changes. For sandboxed reference audio use a user-selected import or a supported security-scoped bookmark. |
| [Process lifecycle](../src-tauri/src/lib.rs) | Closing hides the window. Tray Quit stops playback and tears down the child tree. | Test quit, second launch, crash, interrupted install, Windows restart, sign-out and upgrade. No hidden child may survive quit. Explain tray behavior to reviewers. |
| [Cloud routing](../src-tauri/src/audio.rs) and [UI](../src/components/CloudSettings.tsx) | Credentials remain in the vault, selected text is sent to the active provider | Obtain informed permission, expose the active destination and a privacy link. Verify provider access, errors, pricing disclosures and cancellation with designated test accounts. |
| Windows packaging | Default Tauri settings, no shipping signing identity or Store-only installer configuration | Apply the offline WebView2 configuration for hosted Store installers. Audit every installed PE. For MSIX, create and validate a separate package. |
| AI features | Speech generation and reference audio cloning | Verify model and sample rights. Provide a reporting path, abuse response, reference consent and Store disclosures. Disable unapproved features in the actual build. |
| [CI](../.github/workflows/desktop.yml) | macOS and Windows test/build jobs, no signing or deployment | Check the run for the actual commit. Add protected release jobs only after validating manual builds. Require human approval before upload. |

## A practical Store edition

1. Start with one vetted engine and one redistributable voice. A small, supported offline model gives reviewers a working path without credentials. Keep a manifest of shipped native libraries and licenses.
2. Put the engine behind the existing model and speech interface. Compile out the download-and-execute paths for sandboxed builds. Bundle signed native helpers in appropriate code locations. If using loopback, prove it works inside the sandbox and justify any network entitlement. Consider pipes instead.
3. Make optional model packs inert data. Validate format, file count, paths, size and hashes. Do not allow pickle-based arbitrary code execution, dynamic imports from model folders, remote model code or feature-changing downloads. Obtain review guidance before including remotely delivered model families.
4. Offer a text field with an explicit Paste and Read action. Preserve shortcut-based capture only where it passes sandbox and permission tests. Replace unsupported overlays. Validate with a new user who has no permissions or existing runtime cache.
5. Record the differences between editions in screenshots, help, privacy policy and review notes. Removing a button while leaving an unreviewed code path available is insufficient.

## Release infrastructure

- Select long-lived identifiers and preserve prior values for upgrade tests. The GitHub name, display name, Apple bundle ID and Microsoft package identity serve different purposes.
- Use separate production and test credentials. Store private keys in the platform keychain, hardware-backed service or a restricted release runner. Require protected environments, trusted code and short-lived credentials. Never expose signing material to pull requests.
- Lock direct and transitive Python dependencies per supported target. The existing version ranges and dynamic adapter provisioning are not a reproducible lock. Validate native library loading under hardened runtime and Windows signing policies.
- Maintain a bill of materials covering Rust, npm, Python environments, runtime redistribution, model weights, voice files, icons and font licenses. Archive notices with each release.
- Build an update plan. There is no implemented Tauri updater here. Direct and hosted EXE users need a tested replacement workflow. If adopting an updater, keep its signing key separate from OS signing identities. Use Store delivery for Store-managed updates.

See [Apple App Review Guidelines, sections 2.4.5, 2.5 and 5.1](https://developer.apple.com/app-store/review/guidelines/) and [Microsoft Store Policies, sections 10.2, 10.3, 10.5 and 11.16](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies). The recommended implementation choices above are engineering guidance. Only the platform review teams can approve a submission.
