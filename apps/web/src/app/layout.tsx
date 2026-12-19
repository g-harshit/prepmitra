import type { Metadata, Viewport } from "next";

import { SessionGate } from "@/components/session";

import "./globals.css";

export const metadata: Metadata = {
  title: "PrepMitra: mock test analyzer",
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
        <SessionGate>{children}</SessionGate>
      </body>
    </html>
  );
}
