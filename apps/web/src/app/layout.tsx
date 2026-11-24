import type { Metadata } from "next";
import "./globals.css";
import "./investigations.css";
import "./pages.css";
import "./lists.css";

export const metadata: Metadata = {
  title: "MediGuard — Lab workspace",
  description: "Synthetic agentless network monitoring and human investigation",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
