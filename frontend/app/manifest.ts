import type { MetadataRoute } from "next";

// Lets owners add Cashflow Copilot to their phone's home screen and open it
// full screen. Colours are the paper and teal tokens from DESIGN.md §15.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Cashflow Copilot",
    short_name: "Cashflow",
    description: "Manage stock and payments by simply asking.",
    start_url: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#f8f7f2",
    theme_color: "#fefdfb",
    lang: "en-IN",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
