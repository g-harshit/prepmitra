import type { Metadata, Viewport } from "next";

import { ServerWake } from "@/components/server-wake";
import { SessionGate } from "@/components/session";

// Anek is designed as one family across Latin and Devanagari, so English and
// Hindi question text sit together. The files are bundled, not fetched.
import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-devanagari/wdth.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "PrepMitra: what your mock answers say about what you believe",
  description:
    "Upload any UPSC or UPPCS Prelims mock with your ticks on it. PrepMitra scores it, shows where the marks went, lists the statements you took the wrong way and makes a practice test on your weak topics.",
};

// Someone who has signed in on this browser before should not be shown the landing
// page while their session is checked. This runs before anything is drawn and marks
// the document, and globals.css hides the landing page for a marked document.
const RETURNING =
  "try{if(localStorage.getItem('pm_signed_in'))document.documentElement.classList.add('returning')}catch(e){}";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The class "returning" is added before the first paint (see RETURNING below),
    // so the server's markup and the browser's can differ on this one element.
    <html lang="en" className="h-full antialiased" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: RETURNING }} />
      </head>
      <body className="flex min-h-full flex-col">
        <ServerWake />
        <SessionGate>{children}</SessionGate>
      </body>
    </html>
  );
}
