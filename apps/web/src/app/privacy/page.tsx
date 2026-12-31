import type { Metadata } from "next";

import { CONTACT_EMAIL, LegalPage } from "@/components/legal";

export const metadata: Metadata = {
  title: "Privacy policy: PrepMitra",
  description: "What PrepMitra collects, why, who else handles it and how to have it deleted.",
};

export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy" updated="31 December 2026">
      <p>
        PrepMitra reads the mock test papers you upload and tells you where your marks went. This page says
        what it keeps about you, why, who else handles it, and how to have it deleted. PrepMitra is run by
        Harshit Gupta, an individual in India. Write to <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>{" "}
        about anything here.
      </p>

      <h2>What is collected</h2>
      <ul>
        <li>
          <strong>From Google, when you sign in:</strong> your name, your email address and the id Google gives
          your account. PrepMitra never sees your Google password and keeps nothing else from Google.
        </li>
        <li>
          <strong>What you upload:</strong> the question papers, answer keys and response sheets you choose to
          upload, including any marks you made on them.
        </li>
        <li>
          <strong>What you do in PrepMitra:</strong> your answers, corrections to questions or keys, scores,
          practice tests, true or false checks, the explanation language you chose, reports you send about a
          question, and exams you ask for.
        </li>
        <li>
          <strong>Technical records:</strong> the hosting provider logs requests to the server, including IP
          address and time, for a limited period.
        </li>
      </ul>

      <h2>What is kept in your browser</h2>
      <p>
        After you sign in, your browser&apos;s storage holds a session token that keeps you signed in, and a
        note that you have signed in before. PrepMitra uses no advertising or analytics cookies and no
        trackers. Signing in loads Google&apos;s sign-in script, which is covered by Google&apos;s own policy.
      </p>

      <h2>What it is used for</h2>
      <ul>
        <li>To read your papers, score them and show you the analysis, practice tests and checks.</li>
        <li>To keep your mocks and progress in your account so you can come back to them.</li>
        <li>To find and fix faults, and to stop misuse.</li>
      </ul>
      <p>It is not sold, and it is not used for advertising.</p>

      <h2>Artificial intelligence</h2>
      <p>
        Answer keys, topic tags, explanations, the statements under &quot;Beliefs to fix&quot; and practice
        questions are produced by an AI model from OpenAI. To do that, the text of questions from your papers,
        images of pages where needed, the option you chose and the correct option are sent to OpenAI&apos;s
        service. Your account name and email address are not sent with them. Anything printed on a page you
        upload, such as a name on a response sheet, is part of that page.
      </p>
      <p>
        Practice questions come from a bank shared by all users. They are written by the AI, not copied from
        anyone&apos;s uploads. The bank keeps a count of how often each question was answered and answered
        right, without recording who answered.
      </p>

      <h2>Who else handles it</h2>
      <p>PrepMitra runs on services from other companies, which store or process the data on its behalf:</p>
      <ul>
        <li>Render, which runs the website and the server.</li>
        <li>Aiven, which hosts the database.</li>
        <li>Cloudflare, which stores uploaded files.</li>
        <li>OpenAI, which runs the AI model.</li>
        <li>Google, for sign-in.</li>
      </ul>
      <p>
        Their computers may be outside India. Beyond these, your data is shared only if the law requires it.
      </p>

      <h2>Who can see your mocks</h2>
      <p>
        Your papers, answers and results are visible only in your account. The person who runs PrepMitra can
        reach the stored data in order to operate and repair the service, and does not look at it otherwise.
      </p>

      <h2>Keeping and deleting</h2>
      <ul>
        <li>Deleting a mock deletes its files, questions, answers and the statements made from it.</li>
        <li>Everything else is kept until you ask for it to be deleted.</li>
        <li>
          To delete your account and everything in it, or to get a copy of your data, write to{" "}
          <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a> from the email address you sign in with.
        </li>
      </ul>

      <h2>Security</h2>
      <p>
        Connections are encrypted, and each account can reach only its own data. No service can promise that
        nothing will ever go wrong, so do not upload anything you could not bear to have exposed.
      </p>

      <h2>Age</h2>
      <p>PrepMitra is made for adults preparing for these exams. It is not meant for children.</p>

      <h2>Changes</h2>
      <p>
        If this policy changes in a way that matters, the date at the top changes and the new version is shown
        here.
      </p>
    </LegalPage>
  );
}
