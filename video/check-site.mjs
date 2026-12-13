// A static site must work at /local-tts/ without a router or a build step.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const site = new URL("../site/", import.meta.url);
const read = (name) => readFileSync(new URL(name, site), "utf8");
const html = read("index.html");
const css = read("style.css");
const assets = new Set(["index.html", "inter-license.txt"]);
const referenced = [
  ...html.matchAll(/(?:href|src|poster)="([^"]+)"/g),
  ...css.matchAll(/url\(["']?([^"')]+)["']?\)/g),
];
for (const [, url] of referenced) {
  if (url.startsWith("#")) {
    assert(html.includes('id="' + url.slice(1) + '"'), "Unknown anchor " + url);
  } else if (url !== "./" && !url.startsWith("https://")) {
    assert(
      /^[a-z0-9_-]+\.[a-z0-9]+$/i.test(url),
      "Unexpected asset path " + url,
    );
    assets.add(url);
  }
}
const files = readdirSync(site, { withFileTypes: true });
for (const file of files) {
  assert(
    file.isFile() && assets.has(file.name),
    "Unexpected file in public site: " + file.name,
  );
  assert(!/\.(zip|exe|msi|pkg|dmg|pfx|pem|key)$/i.test(file.name));
  assert(readFileSync(new URL(file.name, site)).length > 0);
}
assert.deepEqual(new Set(files.map((f) => f.name)), assets);
assert(html.includes("https://github.com/mallicka/local-tts#run-from-source"));
assert(
  !html.includes("/releases/download/"),
  "Review signed downloads before replacing the source-only page.",
);
assert(read("launch.vtt").startsWith("WEBVTT"));
const video = readFileSync(new URL("launch.mp4", site));
assert.equal(video.toString("ascii", 4, 8), "ftyp");
assert(
  video.indexOf("moov") > 0 && video.indexOf("moov") < video.indexOf("mdat"),
  "Use MP4 faststart",
);
console.log(
  "Verified site files, anchors, source link, captions and web video.",
);
