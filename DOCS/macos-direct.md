# macOS direct distribution

[Documentation home](README.md) · [Mac App Store instead](mac-app-store.md)

Use this route for an app distributed through a website or GitHub Releases. It retains the desktop architecture while you evaluate sandbox compatibility. A **Developer ID Application** signature identifies the publisher. Apple notarization evaluates the submitted software. Stapling attaches the ticket for offline verification. A local ad-hoc signature is useful for development only.

## 1. Set up your Mac and Apple team

1. [Enroll in the Apple Developer Program](https://developer.apple.com/programs/enroll/) under the intended publisher and accept outstanding agreements. In Membership details record the team ID. Confirm who has Account Holder access.
2. Install the current supported full Xcode. Open it, accept its license and finish installing components. Confirm `xcode-select -p` points at the selected Xcode developer directory. If necessary select Xcode in **Settings → Locations → Command Line Tools**. Check `xcodebuild -version`, `xcrun --find notarytool` and `xcrun --find stapler`.
3. Prepare the development dependencies from [Development](development.md). Use an Apple Silicon build initially. A universal shell does not guarantee that the Intel inference stack works.
4. Review the existing ID `studio.tts.reader`. If changing it, update the Tauri identifier and review the hardcoded keychain service in [models.rs](../src-tauri/src/models.rs). Decide how to migrate existing settings and keys. Keep the identifier and signing team stable for subsequent releases.

## 2. Obtain the signing identity

1. In **Keychain Access → Certificate Assistant → Request a Certificate From a Certificate Authority**, enter your email and common name, select **Saved to disk**, and keep the CSR outside the checkout.
2. Have the Account Holder go to [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources/certificates/list) → **+ → Developer ID Application**. Submit that CSR and download the issued certificate.
3. Open the certificate on the machine that created the CSR. In **Keychain Access → My Certificates**, expand the certificate and verify the corresponding private key is present. Install the appropriate [Apple intermediate certificate](https://www.apple.com/certificateauthority/) if the chain is incomplete.
4. Run the following in Terminal. Copy the complete quoted Developer ID Application identity, including the team suffix. A certificate with no matching private key cannot sign a build.

```sh
security find-identity -v -p codesigning
```

Keep encrypted backups in the team's approved vault. A second machine needs access to the private key as well as the certificate. Do not commit a P12, password, or keychain. A Developer ID Installer identity is for a direct-distribution installer PKG. The ZIP flow below needs only Developer ID Application.

## 3. Configure notarization once

Generate an app-specific password for your Apple Account or use an authorized App Store Connect API key. This guide uses the interactive keychain profile to avoid putting secrets in a shell command. Enter your Apple Account email, team ID and app-specific password when prompted.

```sh
xcrun notarytool store-credentials "local-tts-notary"
xcrun notarytool history --keychain-profile "local-tts-notary"
```

A successful history response verifies authentication. If the team uses API keys, follow the key-specific options in `xcrun notarytool store-credentials --help`. Store the P8 away from the repo. Use one notarization method per build. The following procedure performs notarization explicitly, so use a fresh shell without Tauri's automatic notarization credentials.

## 4. Build and inspect the signed app

From the repository root on an Apple Silicon Mac, replace the example signing identity with the exact name from Keychain. Begin with a clean release commit. The shell variables in this guide are used by later commands in the same session.

```sh
git status --short
git rev-parse HEAD
npm ci
export APPLE_SIGNING_IDENTITY='Developer ID Application: YOUR LEGAL NAME (YOURTEAMID)'
npm run tauri build -- --bundles app --config '{"bundle":{"macOS":{"hardenedRuntime":true}}}'
APP="src-tauri/target/release/bundle/macos/TTS Studio.app"
VERSION="$(node -p 'require("./package.json").version')"
mkdir -p release
codesign --verify --deep --strict --verbose=2 "$APP"
codesign --display --verbose=4 "$APP" 2>&1
plutil -p "$APP/Contents/Info.plist"
file "$APP/Contents/MacOS/tts-studio"
```

Verify **Authority** names Developer ID Application, **TeamIdentifier** matches your team, flags include **runtime**, a secure timestamp is present, and the version and ID match the release record. Inspect the shipped sidecar folder. If the app contains nested executable helpers, sign them inside out with appropriate entitlements before signing the outer bundle. Never use recursive signing to suppress a nested signing error. If a step fails, stop before upload.

For a universal build install both targets with `rustup target add aarch64-apple-darwin x86_64-apple-darwin` and add `--target universal-apple-darwin` to the build command. Use `src-tauri/target/universal-apple-darwin/release/bundle/macos/TTS Studio.app` and label the archive accordingly. Test every advertised engine on both architectures first.

## 5. Submit, staple and package

```sh
ditto -c -k --keepParent "$APP" "release/notary-input-$VERSION.zip"
xcrun notarytool submit "release/notary-input-$VERSION.zip" \
  --keychain-profile "local-tts-notary" --wait
```

Record the submission ID and wait for **Accepted**. If invalid, inspect the transcript with `xcrun notarytool log SUBMISSION_ID --keychain-profile local-tts-notary`. Correct signing, hardened-runtime or nested-code errors and rebuild. Do not publish the input ZIP.

```sh
xcrun stapler staple "$APP"
xcrun stapler validate "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"
spctl --assess --type execute --verbose=4 "$APP"
FINAL="release/TTS-Studio-$VERSION-macOS-arm64.zip"
ditto -c -k --keepParent "$APP" "$FINAL"
unzip -tq "$FINAL"
shasum -a 256 "$FINAL"
```

Expect successful validation and a Gatekeeper assessment of **accepted** from a notarized Developer ID. Staple the app and create the customer ZIP afterward. If distributing a DMG, build and sign the actual DMG, submit that final container with notarytool, staple and validate the DMG, then hash it. A ticket for a different archive cannot validate a modified app.

## 6. Download and test as a customer

Use a clean Mac user and a browser download that preserves quarantine. Extract, move to Applications and launch normally. Check Gatekeeper, first-run setup, permissions, test voice, clipboard restoration, cloud opt-in, tray and exit. Test the app copied from the actual archive. Verify the notarization ticket offline separately from the network-dependent model provisioning. Do not remove quarantine or disable Gatekeeper to get a release test to pass.

If the publisher changes, test whether users need to grant Accessibility or Input Monitoring again. If the signed app opens but the engine fails, inspect setup logs, check the CPU target and check which helper failed. Do not add broad entitlements just to make the error disappear.

Follow [publication and rollback](testing-and-release.md) to publish the final archive and checksum. Apple notarization does not review or sign packages installed later by the runtime. Resolve dependency integrity and licensing separately.

Official references include [Tauri macOS signing](https://v2.tauri.app/distribute/sign/macos/), [Apple Developer ID](https://developer.apple.com/developer-id/) and [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution).
