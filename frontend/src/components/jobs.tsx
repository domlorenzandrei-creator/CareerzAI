import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { errorMessage } from "../api/client";
import { savedJobsApi } from "../api/endpoints";
import type { JobSummary } from "../api/types";

/** Fields shared by list items and full listings. */
type JobBasics = Omit<JobSummary, "description_snippet" | "required_skills" | "nice_to_have_skills">;
import { CATEGORIES, EMPLOYMENT_TYPES, salary, SENIORITY, WORK_MODES } from "../lib/format";
import { BookmarkIcon, BriefcaseIcon, InfoIcon, MapPinIcon } from "./icons";
import { Badge, Button, cx } from "./ui";

export function SampleNotice({ text }: { text?: string | null }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-amber-400/20 bg-amber-500/[0.07] px-3 py-2 text-xs text-amber-200/90">
      <InfoIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      <span>
        {text ??
          "Sample listings are synthetic demo data from fictional companies. They are not real job openings and cannot be applied to."}
      </span>
    </div>
  );
}

export function JobMeta({ job }: { job: JobBasics }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
      <span className="inline-flex items-center gap-1">
        <BriefcaseIcon className="h-3.5 w-3.5" /> {job.company_name}
      </span>
      {job.location && (
        <span className="inline-flex items-center gap-1">
          <MapPinIcon className="h-3.5 w-3.5" /> {job.location}
        </span>
      )}
      <span>{WORK_MODES[job.work_mode]}</span>
      <span>{EMPLOYMENT_TYPES[job.employment_type]}</span>
      <span>{SENIORITY[job.seniority]}</span>
      <span className="text-slate-300">{salary(job.salary_min, job.salary_max, job.salary_currency)}</span>
    </div>
  );
}

export function JobBadges({ job }: { job: JobBasics }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      <Badge tone="blue">{CATEGORIES[job.category]}</Badge>
      {job.is_sample ? (
        <Badge tone="amber" title={job.listing_notice}>Sample listing</Badge>
      ) : (
        <Badge tone="green" title={job.listing_notice}>External listing</Badge>
      )}
    </div>
  );
}

export function JobCard({ job, to, aside, footer }: { job: JobSummary; to: string; aside?: ReactNode; footer?: ReactNode }) {
  return (
    <article className="card group p-5 transition hover:border-electric-500/30">
      <div className="flex gap-4">
        <div className="min-w-0 flex-1">
          <JobBadges job={job} />
          <h3 className="mt-2 text-base font-semibold text-white">
            <Link to={to} className="hover:text-electric-300">
              {job.title}
            </Link>
          </h3>
          <div className="mt-1.5">
            <JobMeta job={job} />
          </div>
          <p className="mt-3 line-clamp-2 text-sm text-slate-400">{job.description_snippet}</p>
          {job.required_skills.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {job.required_skills.map((s) => (
                <span key={s} className="rounded-md bg-white/[0.05] px-2 py-0.5 text-xs text-slate-300">{s}</span>
              ))}
            </div>
          )}
        </div>
        {aside && <div className="shrink-0">{aside}</div>}
      </div>
      {footer && <div className="mt-4 border-t border-white/[0.05] pt-3">{footer}</div>}
    </article>
  );
}

/** The set of job ids the caller has saved (paged through; at most 200 exist per user). */
export function useSavedIds() {
  const [ids, setIds] = useState<Set<string>>(new Set());
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const all: string[] = [];
      for (let offset = 0; offset < 200; offset += 100) {
        const page = await savedJobsApi.list(100, offset);
        all.push(...page.items.map((i) => i.job.id));
        if (all.length >= page.total) break;
      }
      if (!cancelled) setIds(new Set(all));
    })().catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);
  const set = useCallback((id: string, saved: boolean) => {
    setIds((current) => {
      const next = new Set(current);
      if (saved) next.add(id);
      else next.delete(id);
      return next;
    });
  }, []);
  return { ids, set };
}

export function SaveButton({
  jobId,
  saved,
  onChange,
  compact,
}: {
  jobId: string;
  saved: boolean;
  onChange: (saved: boolean) => void;
  compact?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function toggle() {
    setBusy(true);
    setError(null);
    try {
      if (saved) await savedJobsApi.remove(jobId);
      else await savedJobsApi.save(jobId);
      onChange(!saved);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col items-end gap-1">
      <Button
        variant={saved ? "secondary" : "ghost"}
        size="sm"
        onClick={toggle}
        loading={busy}
        aria-pressed={saved}
        title={saved ? "Remove from saved jobs" : "Save this job"}
        aria-label={saved ? "Remove from saved jobs" : "Save this job"}
      >
        <BookmarkIcon className={cx("h-4 w-4", saved && "fill-violet-400 text-violet-300")} />
        {!compact && (saved ? "Saved" : "Save")}
      </Button>
      {error && <span className="max-w-40 text-right text-xs text-rose-300">{error}</span>}
    </div>
  );
}
