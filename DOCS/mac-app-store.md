# Mac App Store submission

[Documentation home](README.md) · [Direct distribution](macos-direct.md)

**Status for 0.1.0 — engineering changes required.** Do not upload the existing app. The commands below are for a Store-ready revision. Apple requires App Sandbox and public APIs, and restricts runtime downloads of executable code. Review [App Review Guidelines 2.4.5, 2.5.1, 2.5.2 and 5.1](https://developer.apple.com/app-store/review/guidelines/).

## 1. Create a Store-compatible build

- In [Cargo.toml](../src-tauri/Cargo.toml) move `tauri/macos-private-api` out of unconditional dependencies into a feature enabled only for the direct build. Verify the Store graph with `cargo tree --manifest-path src-tauri/Cargo.toml -e features -i tauri`. Remove any other feature that enables private APIs. Set `app.macOSPrivateApi` to false and make the overlay opaque or redesign it. An options file by itself cannot undo a Rust feature.
- Replace [uv setup](../src-tauri/src/sidecar.rs) and [per-engine pip/source installation](../sidecar/runtime.py) with reviewed, self-contained code. Package and sign embedded runtimes, dynamic libraries and helpers properly. Prefer a single in-process engine or pipes if practical. Verify every executable's signature and sandbox behavior. No separate installation wizard, self-update flow or package fetch at runtime.
- Move the model library, caches and preferences to sandbox-approved locations using platform paths. Rework the reference-audio picker to copy the selected file into the container or manage security-scoped access. Delete imported data on user request. Test relaunch and file access under the distribution sandbox.
- Replace synthetic Copy and keyboard polling wherever sandbox tests fail. Provide explicit paste and read as a functional path. Test a sandbox-signed development build with denied permissions. Do not rely on temporary exception entitlements for a shipping design.
- Ship a complete reviewable speech path without requiring a paid account, external model terms or customer API keys. Treat remote model downloads as an eligibility question. Prove they are validated, non-executable data and explain them in review notes. Make Store updates exclusive to Apple.
- Add working privacy and support links in-app. Disclose the destination and obtain permission before sending personal text to third-party AI. Review external service access, paid functionality and any purchase links against the current rules for each market. Complete [privacy and rights review](privacy-and-rights.md).

## 2. Register the product

1. Enroll the intended publisher, finish identity checks and accept agreements. Select the correct team in Xcode and [Apple Developer](https://developer.apple.com/account/).
2. Under **Certificates, Identifiers & Profiles → Identifiers → + → App IDs → App**, register an explicit bundle ID. Use `studio.tts.reader` only if available and appropriate. If distributing separate editions, decide on distinct IDs before the first release. Record the App ID prefix and team ID separately.
3. Set that exact identifier in the Store build configuration. Check bundle name, display name, copyright and primary category. Use the same public version in package.json, Cargo.toml and tauri.conf.json. Choose an increasing build number for each upload, including rejected-build replacements.
4. In [App Store Connect](https://appstoreconnect.apple.com/) select **Apps → + → New App**. Select macOS, enter the reserved name, primary language, matching bundle ID, an internal SKU such as `TTSSTUDIO-MAC-001` and user access. Set up contracts, banking and tax details if selling. Complete trader status and regional disclosures as applicable.

## 3. Create certificates and the provisioning profile

1. Use Xcode's account certificate manager or the CSR procedure in [direct distribution](macos-direct.md#2-obtain-the-signing-identity). Create **Apple Distribution** for app signing and **Mac Installer Distribution** for signing the submission PKG. Use a separate CSR for each when requested.
2. Install the certificates in the signing user's login keychain. Confirm both have private keys. The installer identity can appear as `3rd Party Mac Developer Installer: …`. Use its actual name. The codesigning policy filter alone may omit installer certificates.
3. In **Profiles → + → Distribution**, choose **Mac App Store Connect**, select the explicit App ID and the app distribution certificate. Generate and download the profile. Store it outside source control.
4. On the signing Mac, start at the repository root. Create a private working directory and save the downloaded profile there under the filename shown.

```sh
mkdir -p signing
chmod 700 signing
security find-identity -v -p codesigning
security find-identity -v
security cms -D -i signing/store.provisionprofile > signing/profile.plist
plutil -extract Entitlements xml1 -o - signing/profile.plist
plutil -extract ExpirationDate raw -o - signing/profile.plist
```

Confirm the profile is current and authorizes the app's actual identity and restricted entitlements. If a prefix differs from the team ID, copy the exact application identifier from the profile. Do not commit the decoded profile.

## 4. Configure entitlements and bundle settings

Copy [the starter entitlement file](templates/mac-store.entitlements.plist) to `signing/store.entitlements.plist`. Replace the entire `APP_ID_PREFIX.BUNDLE_IDENTIFIER` string with the actual authorized identifier. Replace `TEAM_ID`. The template assumes outgoing network access. Remove that entitlement if unnecessary. Only add user-selected file access if the implemented picker requires it. An embedded listener may require network server permission. Assess it separately for the process that listens. This template does not grant cross-app capture or allow code downloads.

Create `src-tauri/tauri.store.local.conf.json` using the following structure. Substitute absolute paths on the build machine. The windows array can replace the base array, so keep both labels and preserve any future window requirements.

```json
{
  "identifier": "studio.tts.reader",
  "app": {
    "macOSPrivateApi": false,
    "windows": [
      {"label":"main","title":"TTS Studio","width":1200,"height":820,"minWidth":880,"minHeight":650},
      {"label":"overlay","url":"index.html?overlay","width":380,"height":74,"visible":false,"decorations":false,"transparent":false,"alwaysOnTop":true,"focus":false}
    ]
  },
  "bundle": {
    "category": "Productivity",
    "macOS": {
      "bundleVersion": "1",
      "entitlements": "/ABSOLUTE/PATH/signing/store.entitlements.plist",
      "files": {
        "embedded.provisionprofile": "/ABSOLUTE/PATH/signing/store.provisionprofile"
      }
    }
  }
}
```

Verify the category fits the shipping product. Review the generated Info.plist, privacy manifests, required-reason APIs, third-party SDK declarations and encryption/export compliance. Report actual encryption use. Do not copy a blanket exemption from an example.

## 5. Build the app and sign the installer

Use a full Xcode installation accepted by [Apple's upload requirements](https://developer.apple.com/help/app-store-connect/manage-builds/upload-builds/). Use a fresh shell with no Developer ID notarization variables. This example assumes an Apple Silicon host and a revised project where the default build is Store-safe. Run from the repo root and replace both identity strings.

```sh
npm ci
mkdir -p release
plutil -lint signing/store.entitlements.plist
export APPLE_SIGNING_IDENTITY='Apple Distribution: YOUR LEGAL NAME (YOURTEAMID)'
INSTALLER_ID='3rd Party Mac Developer Installer: YOUR LEGAL NAME (YOURTEAMID)'
npm run tauri build -- --bundles app --config src-tauri/tauri.store.local.conf.json
APP="src-tauri/target/release/bundle/macos/TTS Studio.app"
PKG="release/TTS-Studio-Mac-App-Store.pkg"
test -s "$APP/Contents/embedded.provisionprofile"
codesign --verify --deep --strict --verbose=2 "$APP"
codesign --display --verbose=4 "$APP" 2>&1
codesign --display --entitlements - "$APP"
plutil -p "$APP/Contents/Info.plist"
xcrun productbuild --sign "$INSTALLER_ID" --component "$APP" /Applications "$PKG"
pkgutil --check-signature "$PKG"
shasum -a 256 "$PKG"
```

Stop on any failure. Inspect the actual embedded profile, app identifier, team, version, build number, sandbox flag, helper entitlements, distribution authority and installer signature. Ensure debug entitlements are absent. Do not use Developer ID, ad-hoc signing or the direct-download notarization step for this Store submission. Preserve this PKG before producing a different edition in the same output directory.

## 6. Upload, test and submit

1. Install **Transporter** from the Mac App Store. Sign in as an authorized App Store Connect user, choose the correct provider, add the signed PKG, verify it and click **Deliver**. Save the delivery log. Wait for processing and resolve validation errors. A delivered build is not yet submitted for review.
2. Use macOS TestFlight where available to test the processed build on a separate account. For local debugging use a sandboxed development build with the appropriate development identity. Do not rely on double-clicking a Store distribution build as a local installation test.
3. Complete App Information, age rating, App Privacy, pricing, availability and the macOS version page. Provide real screenshots in the dimensions requested, description, keywords, copyright, support URL, privacy URL and release notes. Supply compliance responses and attach the processed build.
4. In App Review Information enter a reachable contact, working review credentials only if needed, permission instructions and a short reproducible test from [reviewer notes](templates/reviewer-notes.md). Explain local model packaging, external services, tray exit and how to test without private user content.
5. Choose manual release for the first version. Select **Add for Review**, check the submission contents, then **Submit to App Review**. Watch App Store Connect for questions. For binary fixes increment the build number, rebuild, sign and deliver again.
6. After approval, release through App Store Connect. Install the store copy on a clean Mac, retest and archive the release evidence. For a regression use the availability controls or pause a phased update if offered, then deliver a corrected higher build. You cannot replace an approved binary in place.

See [Tauri's App Store guide](https://v2.tauri.app/distribute/app-store/), [Apple App Sandbox](https://developer.apple.com/documentation/security/app-sandbox) and [App Store Connect Help](https://developer.apple.com/help/app-store-connect/).
