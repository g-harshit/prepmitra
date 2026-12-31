import type { Metadata } from "next";
import Link from "next/link";

import { CONTACT_EMAIL, LegalPage } from "@/components/legal";

export const metadata: Metadata = {
  title: "Terms of use: PrepMitra",
  description: "The terms on which PrepMitra is offered.",
};

export default function TermsPage() {
  return (
    <LegalPage title="Terms of use" updated="31 December 2026">
      <p>
        PrepMitra is run by Harshit Gupta, an individual in India. By signing in and using it you agree to
        these terms. If you do not agree, do not use it.
      </p>

      <h2>What PrepMitra is</h2>
      <p>
        A study tool that reads mock test papers you upload, scores them and helps you practise. It is not
        connected to, or approved by, UPSC, UPPSC or any coaching institute or test series.
      </p>

      <h2>It can be wrong</h2>
      <p>
        Answer keys, topic tags, explanations, statements and practice questions are produced by AI. They are
        checked where that is possible, and they can still be wrong. Reading of papers and pen marks can also
        be wrong. Check anything important against your own sources. Practice questions are practice, not
        predictions of any exam, and nothing here promises a result.
      </p>

      <h2>What you upload</h2>
      <ul>
        <li>Upload only papers you are allowed to use for your own study.</li>
        <li>
          You keep whatever rights you have in what you upload. You allow PrepMitra to store and process it to
          give you the service, as the <Link href="/privacy">privacy policy</Link> describes.
        </li>
        <li>Do not upload anything unlawful, or anything containing other people&apos;s private information.</li>
      </ul>

      <h2>Fair use</h2>
      <ul>
        <li>Use it for your own preparation. One account is for one person.</li>
        <li>Do not try to break it, overload it, get at other people&apos;s data, or copy its question bank in bulk.</li>
        <li>An account that does these things can be limited or closed.</li>
      </ul>

      <h2>Cost and availability</h2>
      <p>
        PrepMitra is free while it is being tested. It may be slow or unavailable at times, features may
        change, limits may be added, and it may be withdrawn. If charges are ever introduced you will be told
        before you are asked to pay anything.
      </p>

      <h2>Responsibility</h2>
      <p>
        PrepMitra is provided as it is, without any warranty. To the extent the law allows, the person who
        runs it is not liable for losses that come from using it or relying on what it shows, including
        marks, ranks or exam results.
      </p>

      <h2>Ending</h2>
      <p>
        You can stop using PrepMitra at any time and ask for your account to be deleted by writing to{" "}
        <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
      </p>

      <h2>Law</h2>
      <p>These terms are governed by the laws of India.</p>

      <h2>Changes</h2>
      <p>
        If these terms change in a way that matters, the date at the top changes and the new version is shown
        here. Using PrepMitra after that means you accept it.
      </p>
    </LegalPage>
  );
}
