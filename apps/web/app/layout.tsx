import type { Metadata, Viewport } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import "./globals.css";

const ui = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-ui" });
const reading = Literata({ subsets: ["latin"], variable: "--font-reading", style: ["normal", "italic"] });

export const metadata: Metadata = {
  title: { default: "NEXUS", template: "%s · NEXUS" },
  description: "Ask your documents. Open the exact page behind every answer.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Runs before the first paint, so the page never flashes the wrong theme.
const theme = `try{var t=localStorage.theme||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");document.documentElement.dataset.theme=t}catch{}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${ui.variable} ${reading.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: theme }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
