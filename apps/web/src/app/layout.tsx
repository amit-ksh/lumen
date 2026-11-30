import type { Metadata, Viewport } from "next";
import "./globals.css";
import "./investigations.css";
import "./pages.css";
import "./lists.css";

export const metadata: Metadata = {
  title: { default: "Lumen · Agentless visibility", template: "Lumen · %s" },
  description:
    "Lumen is agentless network-metadata monitoring and human investigation for medical-device lab networks. Synthetic lab data only.",
  applicationName: "Lumen",
  metadataBase: new URL(
    process.env.NEXT_PUBLIC_SITE_URL ?? "http://127.0.0.1:3010",
  ),
  openGraph: {
    title: "Lumen · Agentless visibility",
    description:
      "Agentless visibility for medical-device networks, running alongside QNX 8.0 lab devices.",
    siteName: "Lumen",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f6fa" },
    { media: "(prefers-color-scheme: dark)", color: "#0a1120" },
  ],
};

// Applies the stored theme before first paint so there is no flash.
const themeScript = `try{var t=localStorage.getItem("lumen-theme");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
