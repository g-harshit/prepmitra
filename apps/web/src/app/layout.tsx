import type { Metadata, Viewport } from "next";

import { ServerWake } from "@/components/server-wake";
import { SessionGate } from "@/components/session";

// Anek is designed as one family across Latin and Devanagari, so English and
// Hindi question text sit together. The files are bundled, not fetched.
import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-devanagari/wdth.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "PrepMitra: see where your mock marks went",
  description: "Upload a mock test and see which topics and question types cost you marks.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <ServerWake />
        <SessionGate>{children}</SessionGate>
      </body>
    </html>
  );
}
