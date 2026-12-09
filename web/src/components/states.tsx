import { AlertTriangle, Inbox } from "lucide-react";
import type { ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { t } from "@/lib/strings";
import { Button } from "./ui/button";

export function EmptyState({
  icon,
  title,
  body,
}: {
  icon?: ReactNode;
  title: string;
  body?: string;
}) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center px-6 py-20 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent-wash text-accent">
        {icon ?? <Inbox size={22} />}
      </div>
      <h2 className="text-base font-semibold text-ink">{title}</h2>
      {body && <p className="mt-1.5 text-[13px] leading-relaxed text-ink-2">{body}</p>}
    </div>
  );
}

/** Show the shape of the content straight away instead of a blank page (HIG, loading.md). */
export function Loading({
  label = t.loading,
  inline = false,
}: {
  label?: string;
  /** A single block, for use inside a card. */
  inline?: boolean;
}) {
  if (inline)
    return (
      <div role="status" aria-label={label} className="skeleton m-4 h-[calc(100%-2rem)] min-h-40">
        <span className="sr-only">{label}</span>
      </div>
    );
  return (
    <div role="status" aria-label={label} className="space-y-4 py-2">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="skeleton h-[104px]" />
        ))}
      </div>
      <div className="skeleton h-[360px]" />
      <span className="sr-only">{label}</span>
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const api = error instanceof ApiError ? error : null;
  const offline = api?.status === 0;
  return (
    <div role="alert" className="mx-auto flex max-w-xl flex-col items-center px-6 py-16 text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-critical-wash text-critical">
        <AlertTriangle size={22} />
      </div>
      <h2 className="text-base font-semibold text-ink">
        {offline ? t.errors.server : api?.issues.length ? t.errors.invalid : t.errors.title}
      </h2>
      <p className="mt-1.5 text-[13px] text-ink-2">
        {offline ? t.errors.serverHint : api?.message ?? String(error)}
      </p>
      {api && api.issues.length > 0 && (
        <ul className="mt-4 max-h-56 w-full overflow-auto rounded-xl border border-line bg-surface-2 p-3 text-left font-mono text-xs leading-relaxed text-ink">
          {api.issues.map((m, i) => (
            <li key={i}>{m}</li>
          ))}
        </ul>
      )}
      {onRetry && (
        <Button className="mt-5" onClick={onRetry}>
          {t.errors.retry}
        </Button>
      )}
    </div>
  );
}
