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
        background: "#0b1a33",
      }}
    >
      <svg width="180" height="180" viewBox="0 0 32 32" fill="none">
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
    </div>,
    size,
  );
}
