import { memo } from "react";

// Sample a family of phase-shifted curves. The wave stays crisp at any window size.
function curve(row: number) {
  const t = row / 52;
  const points = [];
  for (let i = 0; i <= 300; i++) {
    const x = i / 300,
      a = 2 * Math.PI * x;
    const env = Math.sin(Math.PI * x) ** 1.15;
    const y =
      96 +
      0.91 *
        env *
        (Math.sin(a * 2.45 - 1.8 * t - 0.8) * 54 +
          Math.sin(a * 1.3 + 2 * t) * 23 +
          Math.cos(a * 3.5 + 1.7 * t) * 12 +
          (t - 0.5) * 49) +
      18 * Math.sin(a + t * 2);
    points.push((i ? "L" : "M") + (x * 660).toFixed(1) + " " + y.toFixed(1));
  }
  return points.join("");
}
export const Wave = memo(function Wave() {
  return (
    <svg
      aria-hidden="true"
      className="wave"
      viewBox="0 0 660 190"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id="ribbon">
          <stop stopColor="#1bb591" stopOpacity="0" />
          <stop offset=".28" stopColor="#28d7bb" stopOpacity=".55" />
          <stop offset=".55" stopColor="#71ffe1" />
          <stop offset=".8" stopColor="#39dbd2" />
          <stop offset="1" stopColor="#28b3d9" stopOpacity=".25" />
        </linearGradient>
        <pattern id="grid" width="12" height="12" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r=".7" fill="#4de0cd" opacity=".27" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#grid)" />
      {Array.from({ length: 53 }, (_, i) => (
        <path
          key={i}
          d={curve(i)}
          stroke="url(#ribbon)"
          strokeWidth={i % 13 === 0 ? 1.25 : 0.78}
          opacity={0.33 + 0.63 * (1 - i / 52) ** 2}
          fill="none"
        />
      ))}
    </svg>
  );
});
