import { BeliefsBoard } from "@/components/beliefs";

export default function BeliefsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-4xl">Beliefs to fix</h1>
        <p className="mt-1 max-w-[62ch] text-ink-soft">
          Every statement your mock answers show you took the wrong way, or left open. Each comes back as a
          true or false check until you get it right twice in a row.
        </p>
      </div>
      <BeliefsBoard />
    </div>
  );
}
