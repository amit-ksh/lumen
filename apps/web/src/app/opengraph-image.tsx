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
        color: "#18181b",
        background:
          "radial-gradient(circle at 92% 8%, #fbcfe0, rgba(251,207,224,0) 55%), radial-gradient(circle at 80% 100%, #fcd9c4, rgba(252,217,196,0) 55%), #f7f7f8",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <svg width="96" height="96" viewBox="0 0 36 36">
          <rect x="2" y="11" width="21" height="21" rx="3" fill="#f5c2dc" />
          <rect x="11" y="3" width="22" height="22" rx="3" fill="#db2777" />
          <path
            d="M22 7.2 23.9 12.1 28.8 14 23.9 15.9 22 20.8 20.1 15.9 15.2 14 20.1 12.1Z"
            fill="#ffffff"
          />
        </svg>
        <div style={{ fontSize: 72, fontWeight: 800, letterSpacing: -2 }}>
          Lumen
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div style={{ fontSize: 72, fontWeight: 700, lineHeight: 1.05 }}>
          Every device, seen.
        </div>
        <div
          style={{
            fontSize: 72,
            fontWeight: 700,
            lineHeight: 1.05,
            color: "#be185d",
          }}
        >
          Nothing installed.
        </div>
        <div style={{ fontSize: 30, color: "#52525b", lineHeight: 1.3 }}>
          Agentless visibility for medical-device networks, built alongside QNX
          8.0. Synthetic lab data.
        </div>
      </div>
    </div>,
    size,
  );
}
