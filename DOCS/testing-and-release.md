# Testing, publication and rollback

[Documentation home](README.md) · [Release record](templates/release-record.md)

## Freeze the candidate

1. Decide which channel and architecture you will ship. Complete the corresponding [readiness gates](production-readiness.md).
2. Set one product version across package.json, package-lock.json, src-tauri/Cargo.toml, the root package entry in src-tauri/Cargo.lock and src-tauri/tauri.conf.json. Refresh lockfiles with the package managers and review changes. Set the Mac build number and MSIX package version separately. Keep immutable signed artifacts for every version.
3. Use a clean checkout of the reviewed commit. Run [development checks](development.md). Verify the macOS and Windows jobs in [desktop.yml](../.github/workflows/desktop.yml). Inspect the actual results for that SHA. The workflow runs tests and a release compile without packaging. It neither verifies store signatures nor submits packages.
4. Build on the target OS. Follow the [Developer ID](macos-direct.md), [Mac App Store](mac-app-store.md), [Windows Authenticode](windows-signing.md) or [Microsoft Store](microsoft-store.md) process. Only sign approved commits. Keep release secrets out of the repository and all untrusted builds.
5. Archive the version, commit, dependency inventory, test matrix, certificate identifiers, notarization receipt or Store build ID, SHA-256 and publication decision. Keep private review notes separate from public release notes.

## Release acceptance matrix

Test the actual signed package, including both clean install and an upgrade from the previous release. Use a fresh user profile without developer dependencies. Record OS build, hardware, locale, model, device and exact result. An untested target should remain unadvertised.

| Scenario | Procedure | Pass condition |
| --- | --- | --- |
| Distribution | Download from the intended channel and inspect its identity | Expected publisher and version, valid signature, matching hash for direct distribution, normal OS launch |
| First run | Launch without existing Python, uv or weights. Interrupt setup once. | Clear progress and recovery. No duplicate server. Store-safe Mac build never fetches executable code. |
| Offline | Test installer disconnected. Test first run and a warmed model separately. | Offline installation claims hold. Any required connection is disclosed. Warm local reading works for supported voices. |
| Model management | Pause a large download, restart, resume, cancel and delete | Byte counts are credible. Resume uses existing data. Incomplete files cannot be loaded. Active model deletion is blocked. |
| Swap | Load Kokoro, swap families, then attempt a known failing checkpoint in a disposable fixture | At most one model worker. Old worker exits before replacement. Failure is visible and recoverable. |
| Selection | Test plain and rich clipboard contents, an editor, browser and PDF viewer, empty selection, restricted copy and rejected permissions | The intended selection is spoken. Old clipboard text is never spoken as a fallback. Supported formats restore. Failures are explicit. |
| Permission recovery | Deny Accessibility, attempt reading, then open Accessibility from Settings. Verify the running copy via Finder. Grant, refocus, revoke and check again. | Denied Copy opens Permissions. Status follows system changes. No startup prompt. Windows shows privilege guidance without macOS actions. |
| Shortcut privacy | Check a combination and a standalone modifier. Test detection, cancel, timeout and switch tabs. Pause the shortcut, restart and enable it again. | The test does not read the clipboard. Paused shortcuts stay inactive across launches, voice previews work and the saved binding returns when enabled. |
| Keys | Test right-side modifier, ordinary chord, conflict, recording cancel, other keyboard layouts, typed accents and rapid repeat | No trigger during recording or ordinary modifier chords. Shortcut survives relaunch. A second press stops output promptly. |
| Playback | Test preview, long paragraphs, Unicode, three speeds, output change, interrupted network, multi-monitor overlay and cancellation | No clipped beginning, duplicated speech, stuck indicator or unbounded buffering. The foreground editor keeps focus. |
| Cloud | Test each advertised provider using dedicated accounts, invalid keys, rate limiting and a missing voice | Correct destination, useful errors, no unexpected fallback, cancellation and removal of saved credentials |
| Privacy | Inspect config, logs, process arguments, network traffic and vault with synthetic inputs | No stored key in plaintext, no selected text logged, no external inference in local mode, reference file remains local |
| Lifecycle | Close, reopen, use tray actions, start a second instance, quit mid-download and quit during speech | No extra UI instance, lingering speech or worker after quit. Next start can recover. |
| Upgrade and removal | Install over prior build, reboot, test shortcuts, keys and library, uninstall | Expected data migration, executable removal and documented treatment of user data and credentials |

Collect cold setup time, warm time to first audible sample, stop latency, resident memory and disk use. Report distributions across repeated tests. Set product thresholds before comparing candidates. Avoid extrapolating from one engine to all models.

## Direct downloads via GitHub Releases

The [v1.0.0 release](https://github.com/mallicka/local-tts/releases/tag/v1.0.0) provides a locally signed Apple Silicon test build. It lacks Developer ID signing and notarization. Keep the website source-only until the production artifacts pass verification.

For future releases, run these commands from a reviewed, authorized release commit. Replace the version and filenames with the final approved outputs. Include only direct-distribution artifacts. Never upload Apple Store PKGs, signing keys, provisioning profiles, raw setup logs, customer examples or unsigned test installers.

```sh
VERSION="$(node -p 'require("./package.json").version')"
TAG="v$VERSION"
SHA="$(git rev-parse HEAD)"
git status --short
gh run list --commit "$SHA"
git tag -a "$TAG" "$SHA" -m "TTS Studio $VERSION"
git push origin "$TAG"
gh release create "$TAG" --verify-tag --draft --title "TTS Studio $VERSION" --generate-notes
```

Inspect the exact release files. After transferring the Windows installer to the release machine, verify its original hash and give it the intended download filename. The example assumes a Mac release machine and two artifacts. Omit a platform if it is not approved.

```sh
MAC="TTS-Studio-$VERSION-macOS-arm64.zip"
WIN="TTS-Studio-$VERSION-x64-setup.exe"
(cd release && shasum -a 256 "$MAC" "$WIN" > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
gh release upload "$TAG" "release/$MAC" "release/$WIN" release/SHA256SUMS
gh release view "$TAG" --web
```

Review the draft. Explain CPU support, first-launch requirements, permissions, known issues, privacy and update instructions. Publish only after approval using the GitHub Release UI or `gh release edit "$TAG" --draft=false`. Download again and validate both signatures and checksums. Use appropriate stable hosting for Microsoft EXE/MSI submissions. A GitHub release page is not an installer URL.

## Incident response

- **Incorrect package or hash** — pause distribution, preserve the artifact and logs, identify the cause and issue a corrected version. Never replace a submitted installer at the same URL.
- **Bad upgrade** — freeze rollout where available. Restore access to a previously safe direct download if compatible with user data. For stores, submit a corrected higher version. Test downgrade and data recovery in a disposable environment before advising users.
- **Signing key exposure** — stop release jobs, contact the certificate issuer or signing service, revoke or rotate affected access, audit published builds and coordinate new signatures. Do not assume deleting a Git commit removes a leaked credential.
- **Provider or model incident** — advise switching to a verified local model. Disable affected functionality in a reviewed update, revalidate artifacts and communicate whether user data was involved.

For every incident record scope, affected hashes, exposure window, action taken, responsible owner and follow-up tests.
