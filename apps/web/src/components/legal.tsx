import Link from "next/link";

import { Wordmark } from "@/components/ui";

/** The frame around the privacy and terms pages, which anyone can read without signing in. */
export function LegalPage({
  title,
  updated,
  children,
}: {
  title: string;
  updated: string;
  children: React.ReactNode;
}) {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-5 pb-20 pt-8">
      <Link href="/" aria-label="PrepMitra, home" className="self-start">
        <Wordmark />
      </Link>
      <div>
        <h1 className="display text-4xl">{title}</h1>
        <p className="hint mt-1">Last updated {updated}</p>
      </div>
      <div className="legal flex max-w-[70ch] flex-col gap-4">{children}</div>
      <p className="hint flex gap-4 border-t border-rule pt-6">
        <Link href="/privacy" className="underline underline-offset-4">
          Privacy
        </Link>
        <Link href="/terms" className="underline underline-offset-4">
          Terms
        </Link>
        <Link href="/" className="underline underline-offset-4">
          PrepMitra home
        </Link>
      </p>
    </main>
  );
}

export const CONTACT_EMAIL = "gharshit1237@gmail.com";
