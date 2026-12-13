# Website and launch video

[Live page](https://mallicka.github.io/local-tts/) · [Demo](https://mallicka.github.io/local-tts/#demo) · [Pages runs](https://github.com/mallicka/local-tts/actions/workflows/pages.yml)

## Edit the site

The static site lives in [site/](../site/). It ships separately from the desktop bundle. The app build uses the root HTML and Vite's dist directory. The website needs no package install, backend, tracking or API keys. Its relative URLs keep it portable under a repository prefix. Native video controls, a text transcript, a link to the sample and the source setup instructions work without JavaScript.

From the repository root run the checks and serve the public directory.

```sh
node --check site/site.js
node video/check-site.mjs
python3 -m http.server 8080 --bind 127.0.0.1 --directory site
```

Open http://127.0.0.1:8080/. Also test on a project path using the normal Vite dev command and /site/. Check a narrow phone, a tablet and desktop. Verify keyboard focus, the sample and video taking turns, optional English captions, transcript, copy commands, all links and horizontal overflow. Check that opening the page alone does not start playback.

## Deploy or roll back

[pages.yml](../.github/workflows/pages.yml) validates changes on pull requests. Main branch pushes affecting the site, validator or workflow deploy only the site directory. Settings → Pages → Source should be **GitHub Actions**. Keep deployment permissions on the deploy job. The workflow never signs software, builds installers or publishes the editing project to the site. If a deployment fails, inspect the first failed step and check repository Pages settings and environment permissions.

For a manual redeploy run `gh workflow run pages.yml --ref main`, then `gh run list --workflow pages.yml`. Verify the public page, MP4, captions, poster and MP3 after success. To roll back, restore the site and related validator from the known good revision in a reviewed commit and push it to main. A historical artifact may expire.

## Switch from source to signed downloads

The current page intentionally offers source only. The manual [packaging workflow](../.github/workflows/preview.yml) validates native packaging without uploading files. It does not confer trust. Keep the website source-only until a verified release is available.

1. Follow [production readiness](production-readiness.md), [Mac signing and notarization](macos-direct.md), [Windows signing](windows-signing.md) and [release tests](testing-and-release.md). Confirm application identity, actual OS and CPU support, entitlements, installer upgrade behavior and model redistribution terms.
2. Publish final signed assets and SHA-256 sums for a tagged release after approval. Check `gh release view TAG --json isDraft,isPrerelease,assets,url`. Verify the downloaded bytes and signatures on clean devices. A successful CI package build or a release title alone is insufficient.
3. Edit the hero actions, status and setup section in [index.html](../site/index.html). Keep a source link. Add only verified platform links, with version, processor, file type, size and checksum link. Use the exact immutable release asset URLs or approved store listings. Never point at CI artifacts. Keep the other platform's source path until its release qualifies.
4. Replace the source-only assertion in [check-site.mjs](../video/check-site.mjs) with a check for the exact reviewed release URLs. Keep binaries out of the Pages artifact. Validate the page and download each asset again from the live link. If signing fails, restore the source-only page.

## Edit and render the HyperFrames project

The [film](../video/film/index.html) uses six seekable scenes, a 27-second timeline, the project icon, Inter Variable with its license, and an original soundtrack. The HTML uses GSAP 3.15.0 from jsDelivr during authoring. The published video has no external runtime. [Shot list](../video/film/SPEC.md) and [review](../video/film/REVIEW.md) describe the cut. Captions are a separate [WebVTT file](../site/launch.vtt). Update those and the transcript if changing speech.

Install the authoring skills from the repo root if needed. Use Node 22.19+ and FFmpeg with ffprobe. A fresh checkout includes the recordings, so no model install is needed just to edit and render.

```sh
npx --yes skills add heygen-com/hyperframes --skill hyperframes hyperframes-cli --agent codex --yes
cd video/film
npm run check
npm run dev
```

After previewing, stop the foreground server and render from video/film. The package scripts pin the renderer. On limited memory reduce the worker count.

```sh
mkdir -p ../../release
npm run render -- --quality delivery --workers 3 --fps 30 -o ../../release/launch-master.mp4
ffmpeg -y -i ../../release/launch-master.mp4 -c copy -movflags +faststart ../../site/launch.mp4
ffmpeg -y -ss 25.2 -i ../../site/launch.mp4 -frames:v 1 -vf scale=1280:720 -q:v 2 ../../site/poster.jpg
ffprobe -v error -show_entries stream=codec_name,width,height,pix_fmt,duration,r_frame_rate ../../site/launch.mp4
```

Check for H.264 yuv420p at 1920×1080, 30 fps and AAC. Review the decoded frames across cuts. Recheck sensitive data, voice synchronization, the last URL, duration labels, phone readability, audio peak and browser playback. Commit the edited source, public render and captions together. Only the web version belongs in site/.

## Refresh app captures or regenerate sound

- [capture.html](../video/capture.html) imports the real React UI with representative local state for reproducible illustrations. Start the root Vite server with `npm run dev` and visit http://localhost:1420/video/capture.html at 1200×820. Capture the Model Hub and Shortcuts & Audio viewport without browser chrome. Export lossless WebP. Update both copies of hub.webp. For the slider, capture increments of 0.05 from 1.05× through 1.25× and crop 888×210 pixels at (268, 308) for speed-1 through speed-5. Recheck geometry when the app changes. The passage, highlight and playback overlay illustrate a reading session. The video skips model setup time.
- The voice is a local Kokoro-82M render of original text. No cloned voice or hosted speech service is used. The backing track and keyboard sounds are synthesized by [mix.py](../video/mix.py). To regenerate, install and load Kokoro once in the desktop app, quit the app, and use its Python runtime. Use the managed Python executable under the user's home directory on Windows. These examples use a Mac shell from the repository root.

```sh
(cd sidecar && ~/.tts-studio/.venv/bin/python ../video/narrate.py)
~/.tts-studio/.venv/bin/python video/mix.py
ffmpeg -y -i video/mix.wav -c:a flac video/film/assets/score.flac
ffmpeg -y -i video/sample.wav -b:a 96k site/kokoro.mp3
```

The seven start times are explicit in the mix. If the model or script changes, check the printed durations, adjust placements and ducking, sync the captions and render the film again. The short standalone sample uses the ocean sentence without accompaniment.
