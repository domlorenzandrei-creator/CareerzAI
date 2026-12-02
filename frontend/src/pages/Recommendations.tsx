import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { recommendationsApi } from "../api/endpoints";
import type { JobCategory, RecommendationSummary, WorkMode } from "../api/types";
import { SparkIcon } from "../components/icons";
import { JobBadges, JobMeta, SampleNotice, SaveButton } from "../components/jobs";
import { isProfileMissing, NoProfile } from "../components/NoProfile";
import { EligibilityBadge, FeedbackControls, SemanticBadge } from "../components/scoring";
import { Alert, Badge, Button, EmptyState, ErrorState, LinkButton, Loading, PageHeader, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CATEGORIES, WORK_MODES } from "../lib/format";

const PAGE_SIZE = 10;
const MATCH_LABEL = { strong: "Strong match", good: "Good match", partial: "Partial match", low: "Low match" } as const;

export function RecommendationCard({
  item,
  onChange,
}: {
  item: RecommendationSummary;
  onChange: (item: RecommendationSummary) => void;
}) {
  const href = `/app/recommendations/${item.job.id}`;
  return (
    <article className={`card p-5 transition hover:border-electric-500/30 ${item.feedback?.verdict === "not_relevant" ? "opacity-60" : ""}`}>
      <div className="flex gap-4">
        <div className="flex flex-col items-center gap-1">
          <ScoreRing score={item.compatibility_score} label={`Compatibility ${Math.round(item.compatibility_score)} out of 100`} />
          <span className="text-[10px] tracking-wide text-slate-500 uppercase">fit</span>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <EligibilityBadge status={item.eligibility.status} />
            <Badge tone="violet">{MATCH_LABEL[item.match_level]}</Badge>
            <JobBadges job={item.job} />
          </div>
          <h3 className="mt-2 text-base font-semibold text-white">
            <Link to={href} className="hover:text-electric-300">{item.job.title}</Link>
          </h3>
          <div className="mt-1"><JobMeta job={item.job} /></div>
          <p className="mt-3 text-sm text-slate-300">{item.summary}</p>
          <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
            {item.strengths.length > 0 && (
              <div>
                <p className="mb-1 font-medium text-emerald-300">Strengths</p>
                <ul className="space-y-0.5 text-slate-400">{item.strengths.map((s) => <li key={s}>• {s}</li>)}</ul>
              </div>
            )}
            {item.skill_gaps.length > 0 && (
              <div>
                <p className="mb-1 font-medium text-amber-200">Skill gaps</p>
                <div className="flex flex-wrap gap-1">
                  {item.skill_gaps.map((g) => (
                    <span key={g.skill} className="rounded-md border border-amber-400/20 bg-amber-500/[0.06] px-2 py-0.5 text-amber-100/90">
                      {g.name}
                      {g.kind === "below_level" && ` (${g.your_level}→${g.expected_level})`}
                      {!g.required && " · nice"}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
          {item.eligibility.status === "ineligible" && item.eligibility.reasons[0] && (
            <p className="mt-2 text-xs text-rose-300/90">{item.eligibility.reasons[0].message}</p>
          )}
          <p className="mt-2 text-xs text-slate-500">
            Potential after closing the listed gaps: <span className="text-slate-300">{Math.round(item.potential_score)}/100</span>
          </p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.05] pt-3">
        <FeedbackControls jobId={item.job.id} feedback={item.feedback} onChange={(feedback) => onChange({ ...item, feedback })} />
        <div className="flex items-center gap-2">
          <SaveButton jobId={item.job.id} saved={item.saved} onChange={(saved) => onChange({ ...item, saved })} />
          <LinkButton to={href} size="sm" variant="secondary">Full breakdown</LinkButton>
        </div>
      </div>
    </article>
  );
}

export function RecommendationsPage() {
  const [params, setParams] = useSearchParams();
  const [offset, setOffset] = useState(0);
  const category = params.getAll("category") as JobCategory[];
  const workMode = params.getAll("work_mode") as WorkMode[];
  const includeIneligible = params.get("include_ineligible") === "true";
  const includeDismissed = params.get("include_dismissed") === "true";
  const key = `${params.toString()}|${offset}`;

  const state = useAsync(
    () =>
      recommendationsApi.list({
        limit: PAGE_SIZE,
        offset,
        category,
        work_mode: workMode,
        include_ineligible: includeIneligible,
        include_dismissed: includeDismissed,
      }),
    [key],
  );

  function setParam(name: string, values: string[]) {
    const next = new URLSearchParams(params);
    next.delete(name);
    values.forEach((v) => next.append(name, v));
    setParams(next, { replace: true });
    setOffset(0);
  }
  const toggle = (name: string, current: string[], value: string) =>
    setParam(name, current.includes(value) ? current.filter((v) => v !== value) : [...current, value]);

  function replaceItem(updated: RecommendationSummary) {
    state.setData((page) => {
      if (!page) return page!;
      const hidden = updated.feedback?.verdict === "not_relevant" && !includeDismissed;
      return {
        ...page,
        items: hidden ? page.items.filter((i) => i.job.id !== updated.job.id) : page.items.map((i) => (i.job.id === updated.job.id ? updated : i)),
        total: hidden ? page.total - 1 : page.total,
        dismissed: hidden ? page.dismissed + 1 : page.dismissed,
      };
    });
  }

  if (state.error && isProfileMissing(state.error)) {
    return (
      <>
        <PageHeader title="Job matches" />
        <NoProfile what="Job matches" />
      </>
    );
  }

  const page = state.data;
  return (
    <>
      <PageHeader
        title="Job matches"
        description="Listings ranked for your profile: eligibility first, then compatibility. Open any match for the full breakdown."
        actions={page && <SemanticBadge semantic={page.semantic} />}
      />

      <div className="card mb-5 flex flex-col gap-4 p-4">
        <div className="flex flex-wrap gap-1.5">
          {(Object.keys(CATEGORIES) as JobCategory[]).filter((c) => c !== "other").map((c) => (
            <button
              key={c}
              type="button"
              aria-pressed={category.includes(c)}
              onClick={() => toggle("category", category, c)}
              className={`rounded-full border px-3 py-1 text-xs transition ${category.includes(c) ? "border-electric-500/60 bg-electric-500/15 text-white" : "border-white/10 text-slate-400 hover:text-slate-200"}`}
            >
              {CATEGORIES[c]}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-slate-300">
          {(Object.keys(WORK_MODES) as WorkMode[]).map((m) => (
            <label key={m} className="inline-flex items-center gap-2">
              <input type="checkbox" className="accent-electric-500" checked={workMode.includes(m)} onChange={() => toggle("work_mode", workMode, m)} />
              {WORK_MODES[m]}
            </label>
          ))}
          <span className="hidden h-4 w-px bg-white/10 sm:block" />
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" className="accent-electric-500" checked={includeIneligible} onChange={(e) => setParam("include_ineligible", e.target.checked ? ["true"] : [])} />
            Show jobs I'm not eligible for yet
          </label>
          <label className="inline-flex items-center gap-2">
            <input type="checkbox" className="accent-electric-500" checked={includeDismissed} onChange={(e) => setParam("include_dismissed", e.target.checked ? ["true"] : [])} />
            Show hidden matches
          </label>
        </div>
      </div>

      {page && (
        <div className="mb-4 space-y-2">
          <Alert tone="blue">{page.disclaimer}</Alert>
          {page.notice && <SampleNotice text={page.notice} />}
          {page.semantic.status !== "available" && <p className="text-xs text-slate-500">{page.semantic.detail}</p>}
          <p className="text-xs text-slate-500">
            {page.evaluated} active listings evaluated · {page.total} shown
            {!includeIneligible && page.ineligible > 0 && ` · ${page.ineligible} not eligible yet (hidden)`}
            {!includeDismissed && page.dismissed > 0 && ` · ${page.dismissed} hidden by you`}
          </p>
        </div>
      )}

      {state.loading && !page ? (
        <Loading label="Scoring listings against your profile…" />
      ) : state.error ? (
        <ErrorState error={state.error} onRetry={state.reload} />
      ) : page && page.items.length === 0 ? (
        <EmptyState icon={<SparkIcon />} title="No matches with these filters" action={<LinkButton to="/app/profile" variant="secondary">Improve my profile</LinkButton>}>
          Try including jobs you're not eligible for yet, removing filters, or adding skills to your profile.
        </EmptyState>
      ) : (
        <div className={`space-y-3 ${state.loading ? "opacity-60" : ""}`}>
          {page?.items.map((item) => <RecommendationCard key={item.job.id} item={item} onChange={replaceItem} />)}
        </div>
      )}

      {page && page.total > PAGE_SIZE && (
        <nav className="mt-4 flex items-center justify-between" aria-label="Pagination">
          <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</Button>
          <span className="text-xs text-slate-500">{offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}</span>
          <Button variant="secondary" size="sm" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</Button>
        </nav>
      )}
    </>
  );
}
