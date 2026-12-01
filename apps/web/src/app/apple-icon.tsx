import { ImageResponse } from "next/og";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "#ffffff",
      }}
    >
      <svg width="140" height="140" viewBox="0 0 36 36">
        <rect x="2" y="11" width="21" height="21" rx="3" fill="#f5c2dc" />
        <rect x="11" y="3" width="22" height="22" rx="3" fill="#db2777" />
        <path
          d="M22 7.2 23.9 12.1 28.8 14 23.9 15.9 22 20.8 20.1 15.9 15.2 14 20.1 12.1Z"
          fill="#ffffff"
        />
      </svg>
    </div>,
    size,
  );
}
