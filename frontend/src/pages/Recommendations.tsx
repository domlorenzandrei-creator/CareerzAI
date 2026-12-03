import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { recommendationsApi } from "../api/endpoints";
import type { JobCategory, RecommendationSummary, WorkMode } from "../api/types";
import { GitMergeIcon } from "../components/icons";
import { JobBadges, JobMeta, SampleNotice, SaveButton } from "../components/jobs";
import { isProfileMissing, NoProfile } from "../components/NoProfile";
import { EligibilityBadge, FeedbackControls, SemanticBadge } from "../components/scoring";
import { Alert, Badge, Button, EmptyState, ErrorState, LinkButton, Loading, PageHeader, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CATEGORIES, WORK_MODES, wholeScore } from "../lib/format";

const PAGE_SIZE = 10;
// Fit wording is deliberately different from the eligibility words ("Eligible", "Stretch"): fit says how
// closely the profile matches the listing, eligibility says whether the hard requirements are met.
const FIT_LABEL = { strong: "High fit", good: "Good fit", partial: "Partial fit", low: "Low fit" } as const;
const MAX_GAP_CHIPS = 3;

export function RecommendationCard({
  item,
  onChange,
}: {
  item: RecommendationSummary;
  onChange: (item: RecommendationSummary) => void;
}) {
  const href = `/app/recommendations/${item.job.id}`;
  return (
    <article className={`card p-5 transition hover:border-ink-500 ${item.feedback?.verdict === "not_relevant" ? "opacity-60" : ""}`}>
      <div className="flex gap-4">
        <div className="flex flex-col items-center gap-1">
          <ScoreRing score={item.compatibility_score} label={`Compatibility ${wholeScore(item.compatibility_score)} out of 100`} />
          <span className="text-[11px] tracking-wide text-zinc-500 uppercase">fit</span>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <EligibilityBadge status={item.eligibility.status} />
            <Badge tone="strong" title="How closely your profile matches what the listing asks for">{FIT_LABEL[item.match_level]}</Badge>
            <JobBadges job={item.job} />
          </div>
          <h2 className="mt-2 text-base font-semibold text-white">
            <Link to={href} className="hover:text-zinc-50">{item.job.title}</Link>
          </h2>
          <div className="mt-1"><JobMeta job={item.job} /></div>
          <p className="mt-3 text-sm text-zinc-300">{item.summary}</p>
          {item.skill_gaps.length > 0 && (
            <div className="mt-3 text-xs">
              <p className="mb-1 font-medium text-amber-200">Skill gaps</p>
              <div className="flex flex-wrap gap-1">
                {item.skill_gaps.slice(0, MAX_GAP_CHIPS).map((g) => (
                  <span key={g.skill} className="rounded-md border border-amber-400/20 bg-amber-500/[0.06] px-2 py-0.5 text-amber-100/90">
                    {g.name}
                    {g.kind === "below_level" && ` (${g.your_level}→${g.expected_level})`}
                    {!g.required && " · nice"}
                  </span>
                ))}
                {item.skill_gaps.length > MAX_GAP_CHIPS && (
                  <span className="px-1 py-0.5 text-zinc-400">+{item.skill_gaps.length - MAX_GAP_CHIPS} more in the breakdown</span>
                )}
              </div>
            </div>
          )}
          {item.eligibility.status === "ineligible" && item.eligibility.reasons[0] && (
            <p className="mt-2 text-xs text-rose-300/90">{item.eligibility.reasons[0].message}</p>
          )}
          <p className="mt-2 text-xs text-zinc-500">
            Potential after closing the listed gaps: <span className="text-zinc-300">{wholeScore(item.potential_score)}/100</span>
          </p>
          {item.strengths.length > 0 && (
            <details className="group mt-2 text-xs">
              <summary className="inline-flex cursor-pointer items-center py-1 font-medium text-emerald-300 hover:text-emerald-200">
                Why it fits ({item.strengths.length})
              </summary>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-zinc-400">{item.strengths.map((s) => <li key={s}>{s}</li>)}</ul>
            </details>
          )}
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

  const activeFilters = category.length + workMode.length + (includeIneligible ? 1 : 0) + (includeDismissed ? 1 : 0);
  function clearFilters() {
    setParams(new URLSearchParams(), { replace: true });
    setOffset(0);
  }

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
        description="Listings you qualify for or could stretch to come first, then ranked by fit. Open any match for the full breakdown."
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
              className={`rounded-full border px-3 py-1 text-xs transition ${category.includes(c) ? "border-zinc-400 bg-white/[0.07] text-white" : "border-white/10 text-zinc-400 hover:text-zinc-200"}`}
            >
              {CATEGORIES[c]}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-zinc-300">
          {(Object.keys(WORK_MODES) as WorkMode[]).map((m) => (
            <label key={m} className="inline-flex items-center gap-2 py-1">
              <input type="checkbox" className="h-4 w-4 accent-zinc-200" checked={workMode.includes(m)} onChange={() => toggle("work_mode", workMode, m)} />
              {WORK_MODES[m]}
            </label>
          ))}
          <span className="hidden h-4 w-px bg-white/10 sm:block" />
          <label className="inline-flex items-center gap-2 py-1">
            <input type="checkbox" className="h-4 w-4 accent-zinc-200" checked={includeIneligible} onChange={(e) => setParam("include_ineligible", e.target.checked ? ["true"] : [])} />
            Show jobs I'm not eligible for yet
          </label>
          <label className="inline-flex items-center gap-2 py-1">
            <input type="checkbox" className="h-4 w-4 accent-zinc-200" checked={includeDismissed} onChange={(e) => setParam("include_dismissed", e.target.checked ? ["true"] : [])} />
            Show hidden matches
          </label>
          {activeFilters > 0 && (
            <button type="button" onClick={clearFilters} className="ml-auto inline-flex items-center py-1 text-xs font-medium text-zinc-100 underline-offset-2 hover:underline">
              Clear {activeFilters} {activeFilters === 1 ? "filter" : "filters"}
            </button>
          )}
        </div>
      </div>

      {page && (
        <div className="mb-4 space-y-2">
          <Alert tone="info">{page.disclaimer}</Alert>
          {page.notice && <SampleNotice text={page.notice} />}
          {page.semantic.status !== "available" && <p className="text-xs text-zinc-500">{page.semantic.detail}</p>}
          <p className="text-xs text-zinc-500">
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
        <EmptyState icon={<GitMergeIcon />} title="No matches with these filters" action={<LinkButton to="/app/profile" variant="secondary">Improve my profile</LinkButton>}>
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
          <span className="text-xs text-zinc-500">{offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} of {page.total}</span>
          <Button variant="secondary" size="sm" disabled={offset + PAGE_SIZE >= page.total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</Button>
        </nav>
      )}
    </>
  );
}
