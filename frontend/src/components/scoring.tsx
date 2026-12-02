import { useState } from "react";
import { errorMessage } from "../api/client";
import { recommendationsApi } from "../api/endpoints";
import type { Eligibility, Feedback, FeedbackReason, ScoreComponent, SemanticStatus } from "../api/types";
import { FEEDBACK_REASONS } from "../lib/format";
import { ThumbDownIcon, ThumbUpIcon } from "./icons";
import { Badge, Button, cx, scoreTone } from "./ui";

export const ELIGIBILITY: Record<Eligibility, { label: string; tone: "green" | "amber" | "red"; hint: string }> = {
  eligible: { label: "Eligible", tone: "green", hint: "You meet the listing's hard requirements" },
  stretch: { label: "Stretch", tone: "amber", hint: "Some gaps, but within reach" },
  ineligible: { label: "Not eligible yet", tone: "red", hint: "A hard requirement isn't met" },
};

export function EligibilityBadge({ status }: { status: Eligibility }) {
  const e = ELIGIBILITY[status];
  return <Badge tone={e.tone} title={e.hint}>{e.label}</Badge>;
}

/** Per-component table: score bar, weight, points added and the reasons behind it. */
export function ScoreBreakdown({ components, total }: { components: ScoreComponent[]; total: number }) {
  const sorted = [...components].sort((a, b) => b.contribution - a.contribution || a.label.localeCompare(b.label));
  return (
    <div>
      <div className="hidden grid-cols-[1fr_6rem_4.5rem] gap-3 px-1 pb-2 text-[11px] tracking-wide text-slate-500 uppercase sm:grid">
        <span>Component</span>
        <span className="text-right">Weight</span>
        <span className="text-right">Points</span>
      </div>
      <ul className="divide-y divide-white/[0.05]">
        {sorted.map((c) => (
          <li key={c.name} className="py-3">
            <div className="grid grid-cols-[1fr_auto] items-center gap-3 sm:grid-cols-[1fr_6rem_4.5rem]">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-slate-100">{c.label}</span>
                  {c.status === "unknown" && <Badge>unknown</Badge>}
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-white/[0.07]">
                  {c.score !== null && (
                    <div className="h-full rounded-full" style={{ width: `${c.score * 100}%`, background: scoreTone(c.score * 100) }} />
                  )}
                </div>
              </div>
              <span className="hidden text-right font-mono text-xs text-slate-400 sm:block" title="Configured weight → after redistributing unknown components">
                {(c.weight * 100).toFixed(0)}% → {(c.effective_weight * 100).toFixed(1)}%
              </span>
              <span className="text-right font-mono text-sm text-slate-200">+{c.contribution.toFixed(1)}</span>
            </div>
            {c.reasons.length > 0 && (
              <ul className="mt-1.5 space-y-0.5 text-xs text-slate-400">
                {c.reasons.map((r) => <li key={r}>{r}</li>)}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <div className="flex justify-between border-t border-white/10 px-1 pt-3 text-sm">
        <span className="text-slate-400">Total</span>
        <span className="font-mono font-semibold text-white">{total.toFixed(1)} / 100</span>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Unknown components (missing profile data) are left out, and their weight is shared among the rest; they
        never count as zero.
      </p>
    </div>
  );
}

const SEMANTIC_TONE: Record<SemanticStatus["status"], "green" | "amber" | "neutral"> = {
  available: "green",
  warming_up: "amber",
  unavailable: "neutral",
  disabled: "neutral",
  no_profile_text: "amber",
};
const SEMANTIC_LABEL: Record<SemanticStatus["status"], string> = {
  available: "Semantic matching on",
  warming_up: "Semantic model warming up",
  unavailable: "Semantic matching unavailable",
  disabled: "Semantic matching off",
  no_profile_text: "Semantic matching needs profile text",
};

export function SemanticBadge({ semantic }: { semantic: SemanticStatus }) {
  return (
    <Badge tone={SEMANTIC_TONE[semantic.status]} title={semantic.detail}>
      <span className={cx("h-1.5 w-1.5 rounded-full", semantic.status === "available" ? "bg-emerald-400" : "bg-current opacity-60")} />
      {SEMANTIC_LABEL[semantic.status]}
    </Badge>
  );
}

/** Relevant / not relevant buttons backed by PUT/DELETE /me/recommendations/{id}/feedback. */
export function FeedbackControls({
  jobId,
  feedback,
  onChange,
}: {
  jobId: string;
  feedback: Feedback | null;
  onChange: (feedback: Feedback | null) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [reason, setReason] = useState<FeedbackReason | "">("");
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<Feedback | null>) {
    setBusy(true);
    setError(null);
    try {
      onChange(await action());
      setChoosing(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const relevant = feedback?.verdict === "relevant";
  const dismissed = feedback?.verdict === "not_relevant";

  if (choosing) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <select className="input w-auto py-1 text-xs" value={reason} onChange={(e) => setReason(e.target.value as FeedbackReason | "")} aria-label="Reason (optional)">
          <option value="">Reason (optional)</option>
          {Object.entries(FEEDBACK_REASONS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <Button size="sm" variant="danger" loading={busy} onClick={() => run(() => recommendationsApi.setFeedback(jobId, "not_relevant", reason || null))}>
          Hide this match
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setChoosing(false)} disabled={busy}>Cancel</Button>
        {error && <span className="text-xs text-rose-300">{error}</span>}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="mr-1 text-xs text-slate-500">Relevant to you?</span>
      <Button
        size="sm"
        variant={relevant ? "secondary" : "ghost"}
        aria-pressed={relevant}
        disabled={busy}
        title="Mark as relevant"
        aria-label="Mark as relevant"
        onClick={() => run(() => (relevant ? recommendationsApi.clearFeedback(jobId).then(() => null) : recommendationsApi.setFeedback(jobId, "relevant")))}
      >
        <ThumbUpIcon className={cx("h-4 w-4", relevant && "text-emerald-300")} /> {relevant ? "Relevant" : "Yes"}
      </Button>
      <Button
        size="sm"
        variant={dismissed ? "secondary" : "ghost"}
        aria-pressed={dismissed}
        disabled={busy}
        title={dismissed ? "Show this match again" : "Not relevant: hide it from my matches"}
        aria-label={dismissed ? "Hidden: show this match again" : "Not relevant: hide it from my matches"}
        onClick={() => (dismissed ? run(() => recommendationsApi.clearFeedback(jobId).then(() => null)) : setChoosing(true))}
      >
        <ThumbDownIcon className={cx("h-4 w-4", dismissed && "text-rose-300")} /> {dismissed ? "Hidden · undo" : "No"}
      </Button>
      {error && <span className="text-xs text-rose-300">{error}</span>}
    </div>
  );
}
