import { useEffect, useId, useRef } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";
import type { LinkProps } from "react-router";
import { errorMessage } from "../api/client";
import { wholeScore } from "../lib/format";
import { AlertIcon, CheckIcon, InfoIcon } from "./icons";

const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(" ");

// --- buttons ---------------------------------------------------------------------------------

type Variant = "primary" | "secondary" | "ghost" | "danger";
type Size = "sm" | "md" | "lg";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-zinc-50 text-ink-900 hover:bg-zinc-200",
  secondary: "border border-ink-600 bg-transparent text-zinc-100 hover:border-ink-500 hover:bg-white/[0.04]",
  ghost: "text-zinc-300 hover:bg-white/[0.05] hover:text-zinc-50",
  danger: "border border-rose-500/30 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20",
};
const SIZES: Record<Size, string> = {
  sm: "h-8 px-3 text-xs gap-1.5 max-sm:h-10",
  md: "h-10 px-4 text-sm gap-2",
  lg: "h-12 px-6 text-base gap-2",
};

export function buttonClass(variant: Variant = "primary", size: Size = "md", extra?: string) {
  return cx(
    "inline-flex items-center justify-center rounded-md font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
    VARIANTS[variant],
    SIZES[size],
    extra,
  );
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
}

export function Button({ variant, size, loading, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={buttonClass(variant, size, className)}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && <Spinner className="h-4 w-4" />}
      {children}
    </button>
  );
}

export function LinkButton({
  variant,
  size,
  className,
  ...rest
}: LinkProps & { variant?: Variant; size?: Size }) {
  return <Link className={buttonClass(variant, size, className)} {...rest} />;
}

// --- surfaces --------------------------------------------------------------------------------

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cx("card p-5 sm:p-6", className)}>{children}</div>;
}

/** Sets the browser tab title (also what screen readers announce on navigation). */
export function useDocumentTitle(title: string | undefined) {
  useEffect(() => {
    if (title) document.title = `${title} · CareerzAI`;
  }, [title]);
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  useDocumentTitle(title);
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-sm text-zinc-400">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

// Tones name a role, not a hue: "strong" and "neutral" are the zinc ranks; green, amber and red
// carry meaning (eligible, caution, failure) and never decorate.
type Tone = "neutral" | "strong" | "info" | "green" | "amber" | "red";
const TONES: Record<Tone, string> = {
  neutral: "border-ink-600 text-zinc-400",
  strong: "border-ink-500 bg-white/[0.04] text-zinc-100",
  info: "border-ink-600 bg-ink-800 text-zinc-300",
  green: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  amber: "border-amber-400/30 bg-amber-500/10 text-amber-200",
  red: "border-rose-400/30 bg-rose-500/10 text-rose-300",
};

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className={cx("inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap", TONES[tone])}
    >
      {children}
    </span>
  );
}

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: "info" | "amber" | "red" | "green";
  title?: string;
  children?: ReactNode;
  className?: string;
}) {
  const Icon = tone === "red" || tone === "amber" ? AlertIcon : tone === "green" ? CheckIcon : InfoIcon;
  return (
    <div role={tone === "red" ? "alert" : "status"} className={cx("flex gap-3 rounded-lg border p-3.5 text-sm", TONES[tone], className)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className={cx(title && "mt-0.5", "opacity-90")}>{children}</div>}
      </div>
    </div>
  );
}

// --- states ----------------------------------------------------------------------------------

export function Spinner({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg className={cx("animate-spin", className)} viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.25" strokeWidth="3" />
      <path d="M21 12a9 9 0 00-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-sm text-zinc-400" role="status">
      <Spinner /> {label}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <Card className="flex flex-col items-center gap-3 py-10 text-center">
      <AlertIcon className="h-7 w-7 text-rose-300" />
      <p className="max-w-md text-sm text-zinc-300">{errorMessage(error)}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Try again
        </Button>
      )}
    </Card>
  );
}

export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center gap-3 py-12 text-center">
      {icon && <div className="text-3xl text-zinc-400">{icon}</div>}
      <h2 className="text-lg font-semibold text-white">{title}</h2>
      {children && <div className="max-w-md text-sm text-zinc-400">{children}</div>}
      {action}
    </Card>
  );
}

// --- data display ----------------------------------------------------------------------------

/** Fit ramp: emerald only for a strong fit; below that the zinc ranks step down. */
export function scoreTone(score: number): string {
  if (score >= 75) return "#10b981";
  if (score >= 55) return "#e4e4e7";
  if (score >= 35) return "#a1a1aa";
  return "#71717a";
}

export function ScoreRing({ score, size = 64, label }: { score: number | null; size?: number; label?: string }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  const value = score ?? 0;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={label ?? `Score ${score === null ? "not available" : wholeScore(value)} out of 100`}>
      <svg viewBox="0 0 64 64" className="h-full w-full -rotate-90">
        <circle cx="32" cy="32" r={r} stroke="#27272a" strokeWidth="5" fill="none" />
        {score !== null && (
          <circle
            cx="32"
            cy="32"
            r={r}
            stroke={scoreTone(value)}
            strokeWidth="5"
            fill="none"
            strokeLinecap="butt"
            strokeDasharray={c}
            strokeDashoffset={c * (1 - Math.min(100, value) / 100)}
          />
        )}
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-mono text-sm font-medium text-zinc-50 tabular-nums">
        {score === null ? "–" : wholeScore(value)}
      </span>
    </div>
  );
}

export function ProgressBar({ value, className, color }: { value: number; className?: string; color?: string }) {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={cx("h-1.5 overflow-hidden rounded-full bg-ink-600", className)} role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <div
        className="h-full rounded-full bg-zinc-200 transition-[width] duration-500 ease-out"
        style={{ width: `${pct}%`, ...(color ? { background: color } : {}) }}
      />
    </div>
  );
}

// --- forms -----------------------------------------------------------------------------------

export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string;
  hint?: ReactNode;
  error?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="label">
        {label}
      </label>
      {children(id)}
      {error ? (
        <p className="mt-1 text-xs text-rose-300">{error}</p>
      ) : (
        hint && <p className="mt-1 text-xs text-zinc-500">{hint}</p>
      )}
    </div>
  );
}

// --- dialog ----------------------------------------------------------------------------------

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  danger,
  busy,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal?.();
    if (!open && dialog.open) dialog.close?.();
  }, [open]);
  if (!open) return null;
  return (
    <dialog
      ref={ref}
      open={open || undefined}
      onCancel={(e) => {
        e.preventDefault();
        onCancel();
      }}
      className="fixed inset-0 m-auto w-[min(28rem,calc(100%-2rem))] rounded-lg border border-ink-600 bg-ink-800 p-0 text-zinc-200 shadow-[0_24px_48px_-12px_rgb(0_0_0/0.6)] backdrop:bg-black/70"
      aria-labelledby="confirm-title"
    >
      <div className="p-6">
        <h2 id="confirm-title" className="text-lg font-semibold text-white">
          {title}
        </h2>
        <div className="mt-2 text-sm text-zinc-400">{children}</div>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm} loading={busy}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </dialog>
  );
}

export { cx };
