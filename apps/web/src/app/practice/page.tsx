import { PracticeList } from "@/components/practice-panel";

export default function PracticeIndexPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-4xl">Practice tests</h1>
        <p className="mt-1 max-w-[60ch] text-ink-soft">
          Short tests on the topics where your mocks lost marks. Open a mock&apos;s report to make one.
        </p>
      </div>
      <PracticeList empty="You have not made a practice test yet." />
    </div>
  );
}
