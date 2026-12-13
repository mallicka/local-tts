const movie = document.querySelector("#movie");
const sample = document.querySelector("#sample");
const listen = document.querySelector(".listen");
const label = listen.querySelector("strong");
const wave = listen.querySelector(".signal");

for (const height of [
  6, 11, 8, 17, 25, 15, 9, 19, 31, 23, 14, 7, 10, 18, 25, 16, 12, 6, 10, 5,
]) {
  const bar = document.createElement("i");
  bar.style.height = height + "px";
  bar.style.animationDelay = -wave.childElementCount * 0.21 + "s";
  wave.append(bar);
}

function updatePlayer() {
  const active = !sample.paused;
  listen.classList.toggle("playing", active);
  label.textContent = active ? "Stop sample" : "Hear Kokoro";
  listen.setAttribute(
    "aria-label",
    active ? "Stop Kokoro voice sample" : "Play Kokoro voice sample",
  );
}
listen.setAttribute("role", "button");
listen.addEventListener("keydown", (e) => {
  if (e.key === " ") {
    e.preventDefault();
    listen.click();
  }
});
listen.addEventListener("click", async (e) => {
  e.preventDefault();
  if (!sample.paused) {
    sample.pause();
    return;
  }
  movie.pause();
  sample.currentTime = 0;
  try {
    await sample.play();
  } catch (error) {
    if (error.name !== "AbortError") location.href = listen.href;
  }
});
sample.addEventListener("play", updatePlayer);
sample.addEventListener("pause", updatePlayer);
movie.addEventListener("play", () => sample.pause());
document.querySelector(".watch").addEventListener("click", (e) => {
  if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  movie.scrollIntoView({ block: "center" });
  movie.focus({ preventScroll: true });
  movie.play().catch(() => {
    /* Native controls remain available. */
  });
});
const copy = document.querySelector("#copy");
const result = document.querySelector("#copied");
copy.hidden = !navigator.clipboard;
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(
      document.querySelector("pre").textContent,
    );
    result.textContent = "Copied";
    setTimeout(() => (result.textContent = ""), 2400);
  } catch {
    result.textContent = "Select the commands above to copy them.";
  }
});
