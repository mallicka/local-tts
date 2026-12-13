import { AudioLines, Heart, MessagesSquare, Fish } from "lucide-react";
export function Brand({ family }: { family: string }) {
  return (
    <span className={"brand " + family}>
      {family === "qwen3" ? (
        <svg width="28" height="28" viewBox="-16 -16 32 32" aria-hidden="true">
          {[0, 120, 240].map((angle) => (
            <path
              key={angle}
              fill="currentColor"
              transform={"rotate(" + angle + ")"}
              d="M-12 -2 -5 -14 2 -14 10 0 5 0 -2 -10 -6 -3 0 -3 -2 1 -10 1Z"
            />
          ))}
        </svg>
      ) : family === "kokoro" ? (
        <Heart fill="currentColor" size={22} />
      ) : family === "chatterbox" ? (
        <MessagesSquare size={24} />
      ) : family === "fish" ? (
        <Fish size={25} />
      ) : (
        <AudioLines />
      )}
    </span>
  );
}
