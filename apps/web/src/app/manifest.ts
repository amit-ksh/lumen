import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Lumen",
    short_name: "Lumen",
    description: "Agentless network-metadata monitoring. Synthetic lab data.",
    start_url: "/",
    display: "standalone",
    background_color: "#f7f7f8",
    theme_color: "#f2ecef",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
