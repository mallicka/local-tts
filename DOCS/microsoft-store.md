# Microsoft Store submission

[Documentation home](README.md) · [Windows build and signing](windows-signing.md)

Choose the product type before creating a listing. This project emits traditional Windows installers. A Store-hosted MSIX needs an additional packaging step. Do not assume you can change product type or merge installed identities after launch.

| Question | Hosted EXE or MSI | Store-hosted MSIX |
| --- | --- | --- |
| Who signs for public distribution? | Publisher via a trusted code signing provider | Microsoft signs the accepted Store package |
| Who hosts the artifact? | Publisher at a versioned HTTPS URL | Microsoft |
| What do I submit? | Installer URL, architecture, silent switches and metadata | Package or upload file matching the reserved identity |
| Who delivers updates? | Publisher maintains new installer URLs and the app's update path | Microsoft Store |
| Main project risk | PE signatures, offline installer, first-run provisioning and updates | Packaged app identity, writable directories, runtime installation, full-trust capability and app lifecycle |

See Microsoft's [EXE/MSI requirements](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msi/app-package-requirements), [MSIX requirements](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/app-package-requirements) and [Store policies](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies).

## 1. Enroll and prepare

1. Use the intended publisher's Microsoft account to enroll as a Windows developer in [Partner Center](https://partner.microsoft.com/dashboard). Select the appropriate individual or company account. Finish identity verification, publisher profile, agreements and any required tax or payout details. Assign submission roles and enable multifactor authentication.
2. Open **Apps and games → New product**. For route A choose **EXE or MSI app**. For route B choose the regular packaged app product. Reserve the public-facing name, for example **TTS Studio** if available. Record the Store ID, publisher name and identity details.
3. Check certification policy before packaging. Section 10.2.9 covers hosted installers. Sections 10.2.2 and 10.2.4 address dynamic code and non-integrated dependencies. Document the actual runtime installation and required downloads at the beginning of the listing when applicable. Consider shipping a bounded, verified runtime so initial review does not require installing arbitrary packages.
4. Treat generated speech and voice cloning as features requiring live generative AI review. For applicable products, section 11.16 requires disclosure in the listing and Partner Center, policy-compliant content and a way to report inappropriate output with follow-up. Implement and test the report flow before submission. Provide a publicly accessible privacy policy and real support contact.

## Route A — hosted EXE or MSI

### Build and certify the installer

1. Follow [Windows signing](windows-signing.md). Use the offline WebView2 override. Validate all signatures and the SHA-256 of the exact installer.
2. Start a clean Windows VM with no Python, uv, local weights or prior TTS Studio install. Test disconnected from the network. Copy the installer locally. Use only the command corresponding to the package. Change the file path first.

```powershell
$installer = 'C:\QA\TTS-Studio-x64-setup.exe'
$result = Start-Process -FilePath $installer -ArgumentList '/S' -Wait -PassThru
$result.ExitCode
```

```powershell
$installer = 'C:\QA\TTS-Studio-x64.msi'
$arguments = '/i "' + $installer + '" /quiet /norestart /L*v "' + $env:TEMP + '\tts-install.log"'
$result = Start-Process -FilePath 'msiexec.exe' -ArgumentList $arguments -Wait -PassThru
$result.ExitCode
```

3. Expect a successful exit, installed shortcut and no interactive setup, download or unexpected launch. A UAC prompt is permitted by the cited policy. Record actual success and restart codes. Treat an MSI restart status such as 3010 separately from a normal zero. Confirm uninstall, no orphan processes and upgrade from the prior release.
4. Test **first run** separately. Today the local engine requires runtime downloads. An offline installer does not make inference offline on first launch. Document dependencies, model sizes, recovery and a reviewer-accessible path. If the dependency or signature requirements cannot be satisfied, resolve them before submission. Do not move installer work into first launch merely to pass a silent-install test.
5. Verify the downloaded runtime and auxiliary files against the intended trust and licensing model. The hosted package must comply with the PE signature rule. Ask Microsoft for guidance about dynamically provisioned components if needed. Validate the update path. The existing code does not implement automatic app updates.

### Host and enter the package

1. Upload to a stable, public HTTPS location you control, for example `https://downloads.example.org/tts-studio/0.1.0/TTS-Studio-0.1.0-x64-setup.exe`. Use a permanent versioned direct file URL. Avoid cookies, expiring links, HTML, authentication, geographic blocking and redirects. Keep the bytes immutable.
2. Test from a separate network. Verify the SHA-256 matches the original and repeat signature verification.

```powershell
$url = 'https://downloads.example.org/tts-studio/0.1.0/TTS-Studio-0.1.0-x64-setup.exe'
$copy = Join-Path $env:TEMP 'store-install-check.exe'
Invoke-WebRequest -Uri $url -OutFile $copy -MaximumRedirection 0
Get-FileHash -Algorithm SHA256 -Path $copy
signtool.exe verify /pa /all /v /tw "$copy"
```

3. In the product's new submission open **Packages**. Add the exact URL, select EXE or MSI and the actual x64 architecture. Enter **/S** for Tauri NSIS, with uppercase S. For MSI use the Store's MSI defaults or **/quiet** when a silent parameters field is available. Do not paste the entire local command line. Add supported languages, return codes and restart behavior where requested.
4. Save and resolve URL, publisher and silent installation validation errors. Keep the original URL working. Every new binary needs a new versioned URL and updated submission.

## Route B — Store-hosted MSIX

1. Under **Product management → Product identity** record Package/Identity/Name, Package/Identity/Publisher and publisher display name. Match values exactly. The publisher is usually a distinguished name, not the account email. Confirm the listing's package identity, architecture and version before conversion.
2. Install Microsoft's [MSIX Packaging Tool](https://learn.microsoft.com/en-us/windows/msix/packaging-tool/create-app-package) on a clean packaging VM. Snapshot it. Install WebView2 in the base image if needed so a system-wide runtime is not accidentally captured as part of the app. Define and test prerequisites for customer machines.
3. Build a Windows x64 installer or stage the application payload. In the tool choose **Application package → Create package on this computer**. Prepare the machine and select the installer. Use the tested silent switches. Skip local production signing for a Store-only upload if the tool offers that choice.
4. Set the package identity from step 1, display name, x64 architecture, install location and an increasing four-part package version such as `0.1.0.0`. Keep the final field zero for Store-managed revisions. Follow the current validation rules shown in Partner Center.
5. Capture only the app installation. Avoid launching the runtime bootstrapper during capture. Never include developer caches, user credentials, downloaded model data, user-specific paths or unrelated system updates. Verify the entry point resolves to the packaged `tts-studio.exe`. Inspect the generated manifest and package contents in Package Editor.
6. Review restricted capabilities such as `runFullTrust` and explain the actual desktop functionality to Microsoft. Check the application uses writable per-user locations outside the read-only package. Test the server, spawned processes, keychain, tray, hotkey, WebView2 and local model path after conversion. Re-engineer incompatible behavior before proceeding.
7. Produce the MSIX and run the Windows App Certification Kit where applicable. For local sideload testing, use a separate test copy signed with a certificate whose subject matches the manifest publisher and trust it only on controlled test devices. You can also use a private Store test audience or package flight where offered. Microsoft signs the package it distributes via the Store.
8. Upload the matching MSIX, bundle or upload file under **Packages**. Resolve identity, version, capability and validation warnings. Check the installed Store build. Disable alternate in-app app updates for the Store-managed product.

## Complete either submission

1. Set markets, availability, pricing, category, system requirements and discoverability. Complete age ratings, declarations, privacy URL and support details. Select only architectures and operating systems you have tested.
2. Provide a listing for each supported language. Include real screenshots of the submitted edition, download requirements, optional API charges and cloud data flows. Avoid implying affiliation with model vendors. Upload the requested visual assets using the current dashboard dimensions.
3. Include [reviewer notes](templates/reviewer-notes.md) with a non-sensitive sample, installation behavior, a working test path, any AI disclosures and the quit procedure. Provide temporary reviewer access only through the private submission field when needed.
4. Review warnings, set manual publication or a controlled release schedule when offered, then submit for certification. Track results in Partner Center. Fix the exact failed rule and retest from a clean VM. Replace binaries through a new submission.
5. After publication install from the Store on another PC. Verify the displayed publisher and version, launch, speech, permissions, stop, upgrade and uninstall. For a bad release pause rollout or restrict availability when possible, then publish a fixed higher version.

The [Tauri Microsoft Store guide](https://v2.tauri.app/distribute/microsoft-store/) covers the hosted installer workflow. The Microsoft packaging tool is separate from the Tauri CLI.
