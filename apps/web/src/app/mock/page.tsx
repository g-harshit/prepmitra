import { Suspense } from "react";

import { MockScreen } from "@/components/mock-screen";

export default function MockPage() {
  return (
    <Suspense fallback={<p className="hint">Loading…</p>}>
      <MockScreen />
    </Suspense>
  );
}
