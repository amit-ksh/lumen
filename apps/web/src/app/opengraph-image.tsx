import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
export const alt = "Lumen: agentless visibility for medical-device networks";

export default function OpengraphImage() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: 80,
        color: "#e6ecf5",
        background:
          "radial-gradient(circle at 90% 0%, rgba(103,232,249,0.32), rgba(103,232,249,0) 55%), linear-gradient(135deg, #0b1a33, #0f3b57 60%, #0b6e78)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <svg width="96" height="96" viewBox="0 0 32 32" fill="none">
          <path
            d="M25.4 12.58A10 10 0 1 1 19.42 6.6"
            stroke="#e6ecf5"
            strokeWidth="2.6"
            strokeLinecap="round"
          />
          <path
            d="M16 16 26.5 5.5"
            stroke="#67e8f9"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <circle cx="16" cy="16" r="3.4" fill="#67e8f9" />
        </svg>
        <div style={{ fontSize: 72, fontWeight: 700 }}>Lumen</div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ fontSize: 64, fontWeight: 700, lineHeight: 1.1 }}>
          Light on blind spots.
        </div>
        <div style={{ fontSize: 34, color: "#b9c7da", lineHeight: 1.3 }}>
          Agentless visibility for medical-device networks, running alongside
          QNX 8.0 lab devices. Synthetic lab data.
        </div>
      </div>
    </div>,
    size,
  );
}
