# Windows Authenticode signing and direct distribution

[Documentation home](README.md) · [Microsoft Store submission](microsoft-store.md)

This procedure targets **Windows x64** and the existing Tauri NSIS or WiX installer. Use it for downloads and the hosted Microsoft Store installer route. For a Store-hosted MSIX product, read [route B](microsoft-store.md#route-b--store-hosted-msix) before purchasing a certificate. That route uses Microsoft signing for Store distribution.

## 1. Prepare a Windows release machine

1. Use a clean Windows x64 machine or trusted runner. Install current Visual Studio Build Tools with **Desktop development with C++**, MSVC and Windows SDK signing tools. Install WebView2, Git, Node.js 22.12+ and Rust stable MSVC. Check the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).
2. Open **Developer PowerShell for Visual Studio**. Verify installing and building as a normal user first. Install the Windows SDK Signing Tools component if SignTool is missing. A Mac cross-check cannot replace this build.
3. Check out the reviewed release commit. Use a fresh checkout so the artifact selection step contains exactly one matching installer. Verify the [release gates](testing-and-release.md).

```powershell
git clone https://github.com/mallicka/local-tts.git
Set-Location local-tts
git status --short
git rev-parse HEAD
Get-Command node, npm, cargo, rustc, signtool.exe
rustup show active-toolchain
node --version
npm ci
npm run build
cargo test --locked --manifest-path src-tauri/Cargo.toml
```

Select the intended tag or commit before building. The native host example assumes `x86_64-pc-windows-msvc` and no custom Cargo target directory.

## 2. Establish a trusted publisher

Choose one approach. Keep the publisher's legal name consistent with your website and Partner Center records.

### A. Certificate accessible through the Windows certificate store

1. Obtain a publicly trusted code signing certificate issued to the publisher through a provider accepted by the Microsoft Trusted Root Program. Complete validation, initialize the vendor's supported hardware token or managed key service and install the provider middleware. A locally self-signed certificate is suitable only for controlled testing.
2. Ensure the certificate and its associated signing key are available to the actual build user. Open **Manage user certificates → Personal → Certificates** or list the current user's identities below. Verify the subject, expiration, Code Signing purpose and private key association.
3. Obtain the provider's RFC 3161 timestamp URL. Use the provider's current instructions. The thumbprint selects the certificate. The signature digest is SHA-256.

```powershell
Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert |
  Select-Object Subject, Thumbprint, NotAfter, HasPrivateKey
```

In the repository root, replace both example values below. The resulting local config is ignored. This uses the current user's certificate store. If middleware requires a different store or a remote signer, use approach B.

```powershell
$thumb = 'REPLACE_WITH_CERTIFICATE_THUMBPRINT' -replace '\s',''
$timestamp = 'https://REPLACE-WITH-PROVIDER-RFC3161-ENDPOINT'
$cert = Get-Item "Cert:\CurrentUser\My\$thumb" -ErrorAction Stop
if (-not $cert.HasPrivateKey -or $cert.NotAfter -le (Get-Date)) {
  throw 'A valid signing key is required'
}
$config = @{
  bundle = @{
    windows = @{
      certificateThumbprint = $thumb
      digestAlgorithm = 'sha256'
      timestampUrl = $timestamp
      tsp = $true
    }
  }
}
$signPath = Join-Path $PWD 'src-tauri/tauri.sign.local.conf.json'
[System.IO.File]::WriteAllText($signPath, ($config | ConvertTo-Json -Depth 6))
```

### B. Managed signing service

If the publisher qualifies for [Microsoft Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/) or a compatible commercial service, create its signing account, complete public identity verification, create a public-trust certificate profile and grant signing permissions only to the release identity. Install and authenticate the provider's CLI. Verify a test signature with SignTool before connecting it to Tauri.

For the Artifact Signing CLI shown in [Tauri's Windows signing guide](https://v2.tauri.app/distribute/sign/windows/), create `src-tauri/tauri.sign.local.conf.json` with this structure. Replace the endpoint, account and profile with the exact values from your service. Check your installed CLI's help and ensure it uses timestamping. The literal `%1` is Tauri's binary path substitution.

```json
{
  "bundle": {
    "windows": {
      "signCommand": "artifact-signing-cli -e https://REGION.codesigning.azure.net -a ACCOUNT -c PROFILE -d TTSStudio %1"
    }
  }
}
```

Keep tokens and passwords out of this file and the command line. Prefer short-lived, narrowly scoped authentication. Neither approach needs a signing key in Git.

## 3. Build the Windows installer

The [offline WebView2 override](templates/windows-offline.json) instructs the bundler to embed the WebView2 installer. The build machine needs network access to collect dependencies. The customer installer must then be tested without a network. This setting does not bundle the Python inference runtime.

```powershell
npm run tauri build -- --bundles nsis --config DOCS/templates/windows-offline.json --config src-tauri/tauri.sign.local.conf.json
if ($LASTEXITCODE -ne 0) { throw 'NSIS build failed' }
$release = Join-Path $PWD 'src-tauri/target/release'
$exe = Join-Path $release 'tts-studio.exe'
$files = @(Get-ChildItem (Join-Path $release 'bundle/nsis') -Filter '*-setup.exe' -File)
if ($files.Count -ne 1) { throw 'Expected exactly one NSIS installer in a clean build' }
$installer = $files[0].FullName
```

For MSI instead, run the following. Enable the WiX prerequisites from the [Tauri Windows installer guide](https://v2.tauri.app/distribute/windows-installer/) if requested by the build.

```powershell
npm run tauri build -- --bundles msi --config DOCS/templates/windows-offline.json --config src-tauri/tauri.sign.local.conf.json
if ($LASTEXITCODE -ne 0) { throw 'MSI build failed' }
$release = Join-Path $PWD 'src-tauri/target/release'
$exe = Join-Path $release 'tts-studio.exe'
$files = @(Get-ChildItem (Join-Path $release 'bundle/msi') -Filter '*.msi' -File)
if ($files.Count -ne 1) { throw 'Expected exactly one MSI' }
$installer = $files[0].FullName
```

Expect signing operations for the application executable before packaging and the completed installer afterward. If the inner EXE is unsigned, correct the signing configuration and rebuild. Signing the outer installer does not repair its payload.

## 4. Verify the exact release bytes

```powershell
foreach ($path in @($exe, $installer)) {
  signtool.exe verify /pa /all /v /tw "$path"
  if ($LASTEXITCODE -ne 0) { throw "Signature verification failed for $path" }
  $sig = Get-AuthenticodeSignature -FilePath $path
  if ($sig.Status -ne 'Valid' -or $null -eq $sig.TimeStamperCertificate) {
    throw "Missing valid timestamped signature on $path"
  }
  $sig.SignerCertificate | Select-Object Subject, Thumbprint, NotAfter
}
Get-FileHash -Algorithm SHA256 -Path $installer
```

Confirm the signer matches the intended publisher and the timestamp chain is trusted. Install on a clean VM. Set the path below to the **actual** install location shown by the installer or Start menu shortcut. For hosted Store submission inspect every included PE, including helpers, native modules and the uninstaller. This extension-based screen is a starting point. Use a PE inventory tool for a final audit, including unusual file extensions.

```powershell
$installRoot = 'C:\REPLACE_WITH_ACTUAL_INSTALL_DIRECTORY'
Get-ChildItem -LiteralPath $installRoot -Recurse -File |
  Where-Object { $_.Extension -in '.exe','.dll','.pyd','.node','.sys','.ocx' } |
  ForEach-Object {
    $s = Get-AuthenticodeSignature -FilePath $_.FullName
    [PSCustomObject]@{ Path=$_.FullName; Status=$s.Status; Publisher=$s.SignerCertificate.Subject }
  }
```

For missing third-party signatures, obtain a compliant build or replace the component. Do not impersonate another publisher. Inventory executable files installed by first-run provisioning separately. Resolve that architecture with Partner Center before claiming compliance.

## 5. Publish or submit

- **Direct download** — publish the tested installer and SHA-256 via the [release procedure](testing-and-release.md). Re-download and verify from a separate PC. A valid signature does not guarantee SmartScreen reputation.
- **Microsoft Store** — continue with [the hosted installer checklist](microsoft-store.md#route-a--hosted-exe-or-msi). Do not submit a release page URL, a redirect to the latest version or a ZIP.
- **Updates** — keep the installer family, identifier, architecture, install scope and upgrade identity stable. Test upgrading an installed previous release. Never overwrite the bytes at an already submitted URL.

If SignTool reports no matching certificate, verify the user, certificate store, middleware, token connection and expiration. If timestamps fail, check network access and the provider's endpoint. If the installed binary differs from your tested one, inspect the exact packaging inputs and rerun verification.

Official references include [SignTool](https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool) and the [Windows Store package requirements](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msi/app-package-requirements).
