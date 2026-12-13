# TTS Studio documentation

**Start here if you own the release.** The repository is called `local-tts`. The app name is **TTS Studio**, the Rust binary is `tts-studio`, and the current bundle ID is `studio.tts.reader`. Confirm ownership and name availability before registering permanent identities. The code currently declares version 1.1.0.

## Choose the distribution channel first

| Desired result | Account and signing material | What to submit or publish | Runbook |
| --- | --- | --- | --- |
| Full-featured Mac app on your website or GitHub | Apple Developer Program, Developer ID Application, notarization credentials | Signed, notarized, stapled app in a ZIP or notarized DMG | [Direct macOS](macos-direct.md) |
| Mac App Store listing | Apple Developer Program, Apple Distribution, Mac Installer Distribution, Mac App Store Connect profile | Signed sandboxed app inside a signed PKG via Transporter | [Mac App Store](mac-app-store.md) |
| Windows app on your website or GitHub | Trusted Windows code signing identity | Timestamped, verified NSIS EXE or MSI | [Windows signing](windows-signing.md) |
| Microsoft Store with the existing installer format | Partner Center plus trusted Windows code signing | Versioned HTTPS URL to a signed standalone EXE or MSI | [Microsoft Store, route A](microsoft-store.md#route-a--hosted-exe-or-msi) |
| Microsoft Store with Microsoft hosting, signing and updating | Partner Center and Store package identity | MSIX package or upload bundle | [Microsoft Store, route B](microsoft-store.md#route-b--store-hosted-msix) |

**Suggested order.** Qualify the Developer ID Mac build first. On Windows, use the hosted installer path if you already have signing and reliable hosting. Otherwise evaluate MSIX before buying a certificate. Plan a separate sandboxed Mac App Store edition. Signing the current implementation alone will not make it eligible for that store.

## Owner checklist

1. Decide who will legally publish the product, who can accept agreements and who can release it. Register the developer accounts in that identity. Enable multifactor authentication and establish recovery access.
2. Reserve the names in the relevant dashboards. Decide whether the direct and Store builds can coexist. Record the chosen IDs, signing subjects and platform-specific upgrade paths privately.
3. Work through the [production gap assessment](production-readiness.md). Each channel has different engineering gates.
4. Prepare the [privacy, consent and rights inventory](privacy-and-rights.md). Publish accessible HTTPS support and privacy pages. Review the listing against the actual edition.
5. Build from an identified clean commit. Follow the matching signing guide. Never submit the development build, a local ad-hoc signature or a test certificate.
6. Run the [release test matrix](testing-and-release.md) on clean physical or virtual systems. Record hashes and results in a private copy of the [release record](templates/release-record.md).
7. Start with manual release controls. Submit with [reviewer instructions](templates/reviewer-notes.md). Release the approved build, verify installation from each channel and monitor support.

## Engineering references

- [CLI and audio exports](cli.md) covers model management, scripted speech, FFmpeg and compression presets.
- [MCP server setup](mcp.md) connects Codex and other local agents to installed models and audio exports.
- [Website and launch video](website.md) covers GitHub Pages, HyperFrames and how to switch to signed downloads.

- [Development and troubleshooting](development.md) covers prerequisites, local commands and runtime state.
- [Architecture and contracts](architecture.md) covers Tauri, IPC, downloads, inference, audio, credentials and failure handling.
- [Adding a model](adding-models.md) walks through a catalog variant and a new engine.
- [Testing, publication and rollback](testing-and-release.md) separates source pushes, signed releases and store submissions.

The public repository contains source and build checks. A Git push does not sign binaries, publish a GitHub Release, or submit to either store. The project does not include a distribution certificate, an approved listing or a license grant for third-party model weights. Recheck the linked vendor rules for every submission. The procedures were reviewed on 2026-12-13.
