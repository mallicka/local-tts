import { useState, useEffect } from "react";
import { Square } from "lucide-react";
import { command, subscribe } from "../studio";
export function Overlay() {
  const [now, update] = useState<{ name: string; speed: number } | null>(null);
  useEffect(() => subscribe("playback", update), []);
  return now ? (
    <div className="overlay">
      <div className="meter">
        {Array.from({ length: 7 }, (_, i) => (
          <i key={i} style={{ animationDelay: -i * 0.23 + "s" }} />
        ))}
      </div>
      <strong className="truncate">{now.name}</strong>
      <span>{now.speed}×</span>
      <button aria-label="Stop reading" onClick={() => command("stop")}>
        <Square fill="currentColor" />
      </button>
    </div>
  ) : null;
}
