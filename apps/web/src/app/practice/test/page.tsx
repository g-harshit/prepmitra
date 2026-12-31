import { Suspense } from "react";

import { PracticeScreen } from "@/components/practice-screen";

export default function PracticePage() {
  return (
    <Suspense fallback={<p className="hint">Loading…</p>}>
      <PracticeScreen />
    </Suspense>
  );
}
