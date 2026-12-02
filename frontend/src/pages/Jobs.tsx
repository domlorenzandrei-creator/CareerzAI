import { useState } from "react";
import type { FormEvent } from "react";
import { useSearchParams } from "react-router";
import { jobsApi } from "../api/endpoints";
import type { EmploymentType, JobCategory, JobFilters, JobSort, Seniority, WorkMode } from "../api/types";
import { SearchIcon } from "../components/icons";
import { JobCard, SampleNotice, SaveButton, useSavedIds } from "../components/jobs";
import { Button, EmptyState, ErrorState, Loading, PageHeader } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CATEGORIES, EMPLOYMENT_TYPES, SENIORITY, WORK_MODES } from "../lib/format";

const PAGE_SIZE = 10;
const SORTS: Record<JobSort, string> = {
  relevance: "Relevance",
  newest: "Newest",
  oldest: "Oldest",
  salary_high: "Salary: high to low",
  salary_low: "Salary: low to high",
  title: "Title",
};

function readFilters(params: URLSearchParams): JobFilters {
  const years = params.get("max_years_experience");
  return {
    q: params.get("q") ?? undefined,
    category: params.getAll("category") as JobCategory[],
    work_mode: params.getAll("work_mode") as WorkMode[],
    seniority: params.getAll("seniority") as Seniority[],
    employment_type: params.getAll("employment_type") as EmploymentType[],
    location: params.get("location") ?? undefined,
    max_years_experience: years ? Number(years) : undefined,
    sort: (params.get("sort") as JobSort) || undefined,
    offset: Number(params.get("offset") ?? 0) || 0,
    limit: PAGE_SIZE,
  };
}

function Chips<T extends string>({
  label,
  options,
  selected,
  onToggle,
}: {
  label: string;
  options: Record<T, string>;
  selected: string[];
  onToggle: (value: T) => void;
}) {
  return (
    <fieldset>
      <legend className="label">{label}</legend>
      <div className="flex flex-wrap gap-1.5">
        {(Object.keys(options) as T[]).map((value) => {
          const on = selected.includes(value);
          return (
            <button
              key={value}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle(value)}
              className={`rounded-full border px-3 py-1 text-xs transition ${
                on ? "border-electric-500/60 bg-electric-500/15 text-white" : "border-white/10 text-slate-400 hover:border-white/20 hover:text-slate-200"
              }`}
            >
              {options[value]}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function JobsPage() {
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const [q, setQ] = useState(filters.q ?? "");
  const [location, setLocation] = useState(filters.location ?? "");
  const saved = useSavedIds();
  const key = params.toString();
  const result = useAsync(() => jobsApi.list(readFilters(new URLSearchParams(key))), [key]);

  function update(mutate: (p: URLSearchParams) => void) {
    const next = new URLSearchParams(params);
    mutate(next);
    next.delete("offset");
    setParams(next, { replace: true });
  }
  function toggle(name: string, value: string) {
    update((p) => {
      const values = p.getAll(name);
      p.delete(name);
      for (const v of values.includes(value) ? values.filter((x) => x !== value) : [...values, value]) p.append(name, v);
    });
  }
  function submitSearch(e: FormEvent) {
    e.preventDefault();
    update((p) => {
      if (q.trim()) p.set("q", q.trim());
      else p.delete("q");
      if (location.trim()) p.set("location", location.trim());
      else p.delete("location");
    });
  }
  function goTo(offset: number) {
    const next = new URLSearchParams(params);
    if (offset) next.set("offset", String(offset));
    else next.delete("offset");
    setParams(next);
    window.scrollTo({ top: 0 });
  }

  const hasFilters = [...params.keys()].some((k) => k !== "offset");
  const page = result.data;

  return (
    <>
      <PageHeader
        title="Browse jobs"
        description="Search the catalogue with full-text search and filters. For scores against your profile, see Job matches."
      />
      <div className="grid gap-6 lg:grid-cols-[17rem_1fr]">
        <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
          <form onSubmit={submitSearch} className="card space-y-3 p-4">
            <div className="relative">
              <SearchIcon className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-500" />
              <input className="input pl-9" placeholder='python api -senior' value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search jobs" maxLength={200} />
            </div>
            <input className="input" placeholder="Location contains…" value={location} onChange={(e) => setLocation(e.target.value)} aria-label="Location" maxLength={100} />
            <Button type="submit" size="sm" className="w-full">Search</Button>
          </form>
          <div className="card space-y-5 p-4">
            <Chips label="Category" options={CATEGORIES} selected={filters.category ?? []} onToggle={(v) => toggle("category", v)} />
            <Chips label="Seniority" options={SENIORITY} selected={filters.seniority ?? []} onToggle={(v) => toggle("seniority", v)} />
            <Chips label="Work mode" options={WORK_MODES} selected={filters.work_mode ?? []} onToggle={(v) => toggle("work_mode", v)} />
            <Chips label="Type" options={EMPLOYMENT_TYPES} selected={filters.employment_type ?? []} onToggle={(v) => toggle("employment_type", v)} />
            <div>
              <label className="label" htmlFor="max-years">Max. years required</label>
              <select
                id="max-years"
                className="input"
                value={params.get("max_years_experience") ?? ""}
                onChange={(e) => update((p) => (e.target.value ? p.set("max_years_experience", e.target.value) : p.delete("max_years_experience")))}
              >
                <option value="">Any</option>
                {[0, 1, 2, 3, 5].map((n) => <option key={n} value={n}>{n === 0 ? "No experience" : `Up to ${n}`}</option>)}
              </select>
            </div>
            {hasFilters && (
              <Button variant="ghost" size="sm" className="w-full" onClick={() => { setQ(""); setLocation(""); setParams(new URLSearchParams()); }}>
                Clear all filters
              </Button>
            )}
          </div>
        </aside>

        <section className="min-w-0 space-y-4" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-400">{page ? `${page.total} listing${page.total === 1 ? "" : "s"}` : " "}</p>
            <select
              className="input w-auto py-1.5"
              aria-label="Sort"
              value={params.get("sort") ?? ""}
              onChange={(e) => update((p) => (e.target.value ? p.set("sort", e.target.value) : p.delete("sort")))}
            >
              <option value="">{filters.q ? "Relevance" : "Newest"} (default)</option>
              {Object.entries(SORTS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          {page?.notice && <SampleNotice text={page.notice} />}
          {result.loading && !page ? (
            <Loading />
          ) : result.error ? (
            <ErrorState error={result.error} onRetry={result.reload} />
          ) : page && page.items.length === 0 ? (
            <EmptyState icon={<SearchIcon />} title="No listings match">
              Try fewer filters or different search terms.
            </EmptyState>
          ) : (
            <div className={`space-y-3 transition-opacity ${result.loading ? "opacity-60" : ""}`}>
              {page?.items.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  to={`/app/jobs/${job.id}`}
                  aside={<SaveButton jobId={job.id} saved={saved.ids.has(job.id)} onChange={(s) => saved.set(job.id, s)} compact />}
                />
              ))}
            </div>
          )}
          {page && page.total > PAGE_SIZE && (
            <nav className="flex items-center justify-between pt-2" aria-label="Pagination">
              <Button variant="secondary" size="sm" disabled={page.offset === 0} onClick={() => goTo(Math.max(0, page.offset - PAGE_SIZE))}>
                Previous
              </Button>
              <span className="text-xs text-slate-500">
                {page.offset + 1}–{Math.min(page.offset + PAGE_SIZE, page.total)} of {page.total}
              </span>
              <Button variant="secondary" size="sm" disabled={page.offset + PAGE_SIZE >= page.total} onClick={() => goTo(page.offset + PAGE_SIZE)}>
                Next
              </Button>
            </nav>
          )}
        </section>
      </div>
    </>
  );
}
