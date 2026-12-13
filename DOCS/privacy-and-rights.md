# Privacy, consent and release rights

[Documentation home](README.md) · [Production checklist](production-readiness.md)

This is an engineering inventory for preparing the actual policy and store disclosures. It is not a published privacy policy. The publisher must confirm legal identity, provider agreements, retention, user support and applicable requirements before publishing.

## Map the actual data flows

| Data | Current path | Release checks |
| --- | --- | --- |
| Highlighted text | On shortcut, the reader saves the clipboard, sends Copy to the foreground app, reads new text and attempts restoration. | Test denied access, failed Copy, slow apps, identical contents and clipboard managers. Explain that OS history or third-party tools can retain copies. |
| Preview and selection in local mode | Rust sends text to a token-protected loopback endpoint. The worker returns audio to the local output. | Confirm no inference text leaves the device via logs, exceptions, telemetry, online fallback or third-party library behavior. Test offline after setup. |
| Preview and selection in cloud mode | Rust sends the text, selected voice and generation settings to the chosen provider or user-configured endpoint. | Disclose the named recipient, onward routing, possible retention, pricing and withdrawal controls. Obtain affirmative permission before the first transfer and when the destination changes. |
| CLI and MCP | Same-account CLI access includes model deletion. The optional MCP listener allows a trusted client to load voices and create audio. Generated files persist until removed. | Keep session files, bearer tokens, prompt text and audio out of logs and support bundles. Use stdin for private text. Test revocation and shutdown. |
| FFmpeg | A user-selected executable processes local files. The executable path and audio preferences persist in audio.json. | Choose a trusted installation. Document which outputs are lossy. Review licensing before redistributing any encoder. |
| Reference audio | A path is persisted in settings. The local cloning adapter reads the file. Fish cloud uses a provider reference ID. | Verify no reference bytes or local path are included in outbound requests. Require permission to use the voice. Explain how to remove the reference and where the original remains. |
| API credentials | A new key passes through the form to Rust and is stored in the platform credential vault. Custom account names include the base URL. | Never include a key in the URL, logs or issue reports. Test removal, credential denial, URL changes and upgrades. Delete a saved custom key before changing its URL so the old entry is not left behind. |
| Model access and setup | Requests to GitHub, Astral distribution endpoints, package indexes, Hugging Face and auxiliary hosts can expose network metadata. Gated model access may use a Hub login. | Inventory all domains and caches on a clean install. Record downloaded versions. Do not promise fully offline first launch. |
| Preferences and diagnostics | Home-directory settings, package caches and setup.log can contain filenames, paths, provider IDs and errors. | Provide deletion and recovery instructions. Check runtime logs, OS reports and screenshots for sensitive content. |

## Before release

1. Publish a stable HTTPS privacy page and support page under the publisher's control. Identify the publisher, contact, effective date, data categories, purposes, locations, recipients, retention, security measures, rights requests, deletion steps and changes. Use the same policy in the app and both listings.
2. Document how to turn cloud mode off, delete saved keys and models, remove references, quit the tray app and clear remaining local state. Explain which data a third-party provider may retain. Verify those providers' terms and subprocessors for the specific services used.
3. Give users a clear destination before sending personal text to an external AI service. Avoid accidental cloud activation through shortcut use. Offer a local alternative. Review the exact customer experience with fresh settings and previously saved credentials.
4. Complete App Store Connect privacy answers from the final release and third-party SDK inventory. Review privacy manifests, required-reason APIs, age ratings, export compliance and regional requirements. Do not choose a blanket no-data response solely because a local model exists.
5. In Partner Center review the AI declaration and provide a working reporting path for inappropriate generated output. Define who receives reports, what evidence is required and how to respond without automatically collecting private speech or text.
6. Document permitted voice cloning use, consent, abuse response and any restrictions. Avoid misleading impersonation, unlicensed recordings and identifiable demo voices without permission. Disable cloning in editions where these controls have not been validated.

## Rights inventory

Create a row for each component of the exact release. A model identifier, an accessible repository or a permissive engine license does not establish rights to every weight file, sample or voice.

| Inventory item | Evidence to retain |
| --- | --- |
| Rust, npm, Python and runtime binaries | Exact version, source, checksum, license, required notices, modifications and redistribution obligations |
| Kokoro | [Upstream checkpoint](https://huggingface.co/hexgrad/Kokoro-82M), MLX variant, individual voices, phonemizer and dictionary terms |
| Chatterbox | [Upstream model](https://huggingface.co/ResembleAI/chatterbox), multilingual conversion, supplemental conditionals, tokenizer and reference consent |
| Qwen | [0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice), [1.7B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice), converted weights, speakers and codec |
| Fish | [S1-Mini](https://huggingface.co/fishaudio/s1-mini), [S2-Pro](https://huggingface.co/fishaudio/s2-pro), gating, commercial permission, code, codec and redistribution restrictions |
| Cloud providers | API access terms, key ownership, paid features, brand permissions, retention and model availability |
| Design and marketing | Icons, Inter font, sample text, screenshots, test audio, creator permission and trademark clearance |

For every row identify the right to run, redistribute, modify and use commercially. Record whether files are bundled, fetched after installation or provided by users. Block any unapproved artifact from the affected edition. Have the publisher choose a source license deliberately. Making a repository public does not select one.

References include [Apple App Privacy](https://developer.apple.com/app-store/app-privacy-details/), [Apple Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) and [Microsoft Store Policies](https://learn.microsoft.com/en-us/windows/apps/publish/store-policies).
