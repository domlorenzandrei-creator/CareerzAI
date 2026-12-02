import { useState } from "react";
import { Link } from "react-router";
import { careersApi } from "../api/endpoints";
import type { CareerRecommendationSummary, CareerRoleSummary, FitLevel, JobCategory } from "../api/types";
import { RouteIcon } from "../components/icons";
import { isProfileMissing } from "../components/NoProfile";
import { SemanticBadge } from "../components/scoring";
import { Alert, Badge, Card, ErrorState, LinkButton, Loading, PageHeader, ProgressBar, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CATEGORIES, FIT_LEVELS, READINESS } from "../lib/format";

const FIT_TONE: Record<FitLevel, "green" | "blue" | "violet" | "neutral"> = {
  strong: "green",
  good: "blue",
  moderate: "violet",
  low: "neutral",
  unrated: "neutral",
};

function gapList(item: CareerRecommendationSummary): string {
  const core = item.skill_gaps.filter((g) => g.core);
  return (core.length ? core : item.skill_gaps)
    .map((g) => (g.alternatives.length ? `${g.name} (or ${g.alternatives.map((a) => a.name).join(", ")})` : g.name))
    .join(", ");
}

export function CareerRecommendationCard({ item }: { item: CareerRecommendationSummary }) {
  const href = `/app/careers/${item.role.slug}`;
  const unrated = item.fit_level === "unrated";
  return (
    <article className="card flex flex-col p-5 transition hover:border-violet-400/30">
      <div className="flex items-start gap-4">
        <ScoreRing score={unrated ? null : item.fit_score} label={unrated ? "Not enough data" : `Career fit ${Math.round(item.fit_score)} out of 100`} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap gap-1.5">
            <Badge tone={FIT_TONE[item.fit_level]}>{FIT_LEVELS[item.fit_level]}</Badge>
            {!unrated && <Badge title={READINESS[item.readiness].hint}>{READINESS[item.readiness].label}</Badge>}
          </div>
          <h3 className="mt-2 text-base font-semibold text-white">
            <Link to={href} className="hover:text-violet-300">{item.role.name}</Link>
          </h3>
          <p className="text-xs text-slate-500">{CATEGORIES[item.role.category]}</p>
        </div>
      </div>
      <p className="mt-3 text-sm text-slate-300">{item.summary}</p>
      <div className="mt-3">
        <div className="flex justify-between text-xs text-slate-400">
          <span>Core skills at entry level</span>
          <span>{item.core_skills_met} / {item.core_skills_total}</span>
        </div>
        <ProgressBar value={(item.core_skills_met / item.core_skills_total) * 100} className="mt-1" />
      </div>
      {item.matched_skills.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1">
          {item.matched_skills.slice(0, 6).map((s) => (
            <span key={s.slug} className="rounded-md bg-emerald-500/10 px-2 py-0.5 text-xs text-emerald-200">{s.name}</span>
          ))}
        </div>
      )}
      {item.skill_gaps.length > 0 && (
        <p className="mt-2 text-xs text-slate-400">
          To learn: {gapList(item)}
        </p>
      )}
      {item.stepping_stone && (
        <p className="mt-2 text-xs text-violet-300">
          Common first step: <Link className="underline underline-offset-2" to={`/app/careers/${item.stepping_stone.slug}`}>{item.stepping_stone.name}</Link> (fit {Math.round(item.stepping_stone.fit_score)})
        </p>
      )}
      <div className="mt-auto flex items-center justify-between pt-4 text-xs text-slate-500">
        <span>Potential {Math.round(item.potential_score)}/100</span>
        <LinkButton to={href} size="sm" variant="secondary">Explore path</LinkButton>
      </div>
    </article>
  );
}

function RoleCard({ role }: { role: CareerRoleSummary }) {
  return (
    <Link to={`/app/careers/${role.slug}`} className="card block p-5 transition hover:border-violet-400/30">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold text-white">{role.name}</h3>
        <Badge tone="blue">{CATEGORIES[role.category]}</Badge>
      </div>
      <p className="mt-2 text-sm text-slate-400">{role.summary}</p>
      <p className="mt-3 text-xs text-slate-500">Core: {role.core_skills.map((s) => s.name).join(", ")}</p>
    </Link>
  );
}

export function CareersPage() {
  const [category, setCategory] = useState<JobCategory | "">("");
  const recs = useAsync(
    () => careersApi.recommendations({ limit: 50, category: category ? [category] : [] }),
    [category],
  );
  const noProfile = isProfileMissing(recs.error);
  const roles = useAsync(() => (noProfile ? careersApi.roles() : Promise.resolve(null)), [noProfile]);

  const categories = (Object.keys(CATEGORIES) as JobCategory[]).filter((c) => c !== "other" && c !== "fullstack");

  return (
    <>
      <PageHeader
        title="Career paths"
        description="Careers ranked by how much your current profile overlaps with what each one typically asks for, with the skills to learn next."
        actions={recs.data && <SemanticBadge semantic={recs.data.semantic} />}
      />
      {noProfile ? (
        <>
          <Alert tone="blue" className="mb-5" title="Personal career fit needs a profile">
            Browse the career catalogue below, or{" "}
            <Link to="/app/profile" className="underline underline-offset-2">create your profile</Link> to see your fit,
            strengths and skill gaps for each career.
          </Alert>
          {roles.loading ? <Loading /> : roles.error ? <ErrorState error={roles.error} onRetry={roles.reload} /> : (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {roles.data?.items.map((role) => <RoleCard key={role.slug} role={role} />)}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap gap-1.5">
            {[["", "All fields"] as const, ...categories.map((c) => [c, CATEGORIES[c]] as const)].map(([value, label]) => (
              <button
                key={value || "all"}
                type="button"
                aria-pressed={category === value}
                onClick={() => setCategory(value as JobCategory | "")}
                className={`rounded-full border px-3 py-1 text-xs transition ${category === value ? "border-violet-400/60 bg-violet-500/15 text-white" : "border-white/10 text-slate-400 hover:text-slate-200"}`}
              >
                {label}
              </button>
            ))}
          </div>
          {recs.loading && !recs.data ? (
            <Loading label="Comparing your profile with each career…" />
          ) : recs.error ? (
            <ErrorState error={recs.error} onRetry={recs.reload} />
          ) : (
            <>
              {recs.data && recs.data.data_completeness < 0.6 && (
                <Alert tone="amber" className="mb-4" title="Your profile is still thin">
                  Only {Math.round(recs.data.data_completeness * 100)}% of the scoring could use your data. Add skills, target
                  roles and your field of study for a clearer picture. Missing details never count against you.
                </Alert>
              )}
              <div className={`grid gap-4 md:grid-cols-2 xl:grid-cols-3 ${recs.loading ? "opacity-60" : ""}`}>
                {recs.data?.items.map((item) => <CareerRecommendationCard key={item.role.slug} item={item} />)}
              </div>
              {recs.data && recs.data.items.length === 0 && (
                <Card className="text-center text-sm text-slate-400"><RouteIcon className="mx-auto mb-2 h-6 w-6" />No careers in this field.</Card>
              )}
              {recs.data && <p className="mt-6 text-xs text-slate-500">{recs.data.disclaimer}</p>}
            </>
          )}
        </>
      )}
    </>
  );
}
