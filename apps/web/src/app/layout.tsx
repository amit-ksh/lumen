import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MediGuard — Development",
  description: "Synthetic agentless network monitoring prototype",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
