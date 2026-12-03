import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";
import { ApiError } from "../api/client";
import { careersApi, profileApi, recommendationsApi, savedJobsApi } from "../api/endpoints";
import type { Profile } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ArrowRightIcon, BookmarkIcon, FileIcon, RouteIcon, GitMergeIcon, UserIcon } from "../components/icons";
import { NoProfile } from "../components/NoProfile";
import { EligibilityBadge, SemanticBadge } from "../components/scoring";
import { Alert, Card, ErrorState, LinkButton, Loading, PageHeader, ProgressBar, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CAREER_STAGES, completeness, EDUCATION, FIT_LEVELS, profileChecklist, READINESS, wholeScore } from "../lib/format";

function Section({ title, to, linkLabel, children }: { title: string; to: string; linkLabel: string; children: ReactNode }) {
  return (
    <Card>
      <div className="mb-4 flex items-center justify-between">
        <h2 className="font-semibold text-white">{title}</h2>
        <Link to={to} className="inline-flex items-center gap-1 text-xs font-medium text-zinc-100 hover:text-zinc-50">
          {linkLabel} <ArrowRightIcon className="h-3.5 w-3.5" />
        </Link>
      </div>
      {children}
    </Card>
  );
}

export function DashboardPage() {
  const { user } = useAuth();
  const converted = (useLocation().state as { converted?: boolean } | null)?.converted;
  const profile = useAsync<Profile | null>(
    () => profileApi.get().catch((e) => (e instanceof ApiError && e.code === "profile_not_found" ? null : Promise.reject(e))),
    [],
  );
  const hasProfile = !!profile.data;
  const recs = useAsync(() => (hasProfile ? recommendationsApi.list({ limit: 4 }) : Promise.resolve(null)), [hasProfile]);
  const careers = useAsync(() => (hasProfile ? careersApi.recommendations({ limit: 3 }) : Promise.resolve(null)), [hasProfile]);
  const saved = useAsync(() => savedJobsApi.list(3), []);

  if (profile.loading && profile.data === undefined) return <Loading />;
  if (profile.error) return <ErrorState error={profile.error} onRetry={profile.reload} />;

  const greeting = user?.is_guest ? "Welcome to the CareerzAI demo" : "Welcome back";
  if (!profile.data) {
    return (
      <>
        <PageHeader title={greeting} description="Start by creating a profile: every match and career recommendation is computed from it." />
        <NoProfile what="Job matches and career recommendations" />
      </>
    );
  }
  const p = profile.data;
  const pct = completeness(p);
  const missing = profileChecklist(p).filter((i) => !i.done);

  return (
    <>
      <PageHeader
        title={greeting}
        description={`${CAREER_STAGES[p.career_stage]}${p.target_roles.length ? ` · aiming for ${p.target_roles.join(", ")}` : ""}`}
        actions={recs.data && <SemanticBadge semantic={recs.data.semantic} />}
      />

      {converted && (
        <Alert tone="green" className="mb-5" title="Your account is ready">
          Everything from your guest session was kept, and it no longer expires.
        </Alert>
      )}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat icon={<GitMergeIcon />} label="Matching listings" value={recs.data ? String(recs.data.total) : "–"} hint={recs.data ? `of ${recs.data.evaluated} evaluated` : "loading"} />
        <Stat icon={<RouteIcon />} label="Top career fit" value={careers.data?.items[0] && careers.data.items[0].fit_level !== "unrated" ? `${wholeScore(careers.data.items[0].fit_score)}` : "–"} hint={careers.data?.items[0]?.role.name ?? "add skills to see"} />
        <Stat icon={<UserIcon />} label="Skills in profile" value={String(p.skills.length)} hint={p.education_level ? EDUCATION[p.education_level] : "education not set"} />
        <Stat icon={<BookmarkIcon />} label="Saved jobs" value={saved.data ? String(saved.data.total) : "–"} hint="bookmarked listings" />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-6">
          <Section title="Top job matches" to="/app/recommendations" linkLabel="All matches">
            {recs.loading && !recs.data ? <Loading label="Scoring listings…" /> : recs.error ? <ErrorState error={recs.error} onRetry={recs.reload} /> : recs.data && recs.data.items.length ? (
              <ul className="divide-y divide-white/[0.05]">
                {recs.data.items.map((r) => (
                  <li key={r.job.id}>
                    <Link to={`/app/recommendations/${r.job.id}`} className="-mx-2 flex items-center gap-4 rounded-lg px-2 py-3 transition hover:bg-white/[0.03]">
                      <ScoreRing score={r.compatibility_score} size={44} />
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-white">{r.job.title}</p>
                        <p className="truncate text-xs text-zinc-500">{r.job.company_name} · {r.job.is_sample ? "sample listing" : "external listing"}</p>
                      </div>
                      <EligibilityBadge status={r.eligibility.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-zinc-400">No eligible matches yet. Add skills or include stretch roles on the matches page.</p>
            )}
          </Section>

          <Section title="Career paths for you" to="/app/careers" linkLabel="All careers">
            {careers.loading && !careers.data ? <Loading /> : careers.error ? <ErrorState error={careers.error} onRetry={careers.reload} /> : (
              <div className="grid gap-3 md:grid-cols-3">
                {careers.data?.items.map((c) => (
                  <Link key={c.role.slug} to={`/app/careers/${c.role.slug}`} className="rounded-xl border border-white/[0.07] p-4 transition hover:border-ink-500">
                    <div className="flex items-center justify-between">
                      <ScoreRing score={c.fit_level === "unrated" ? null : c.fit_score} size={44} />
                      <span className="text-xs text-zinc-500">{c.fit_level === "unrated" ? "" : READINESS[c.readiness].label}</span>
                    </div>
                    <p className="mt-3 text-sm font-medium text-white">{c.role.name}</p>
                    <p className="text-xs text-zinc-500">{FIT_LEVELS[c.fit_level]} · {c.core_skills_met}/{c.core_skills_total} core skills</p>
                  </Link>
                ))}
              </div>
            )}
          </Section>
        </div>

        <aside className="space-y-4">
          <Card>
            <div className="flex items-baseline justify-between">
              <h2 className="font-semibold text-white">Profile strength</h2>
              <span className="text-sm font-semibold text-zinc-100">{pct}%</span>
            </div>
            <ProgressBar value={pct} className="mt-3" />
            {missing.length > 0 ? (
              <>
                <p className="mt-4 text-xs text-zinc-500">Add for sharper results:</p>
                <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-zinc-300">{missing.map((m) => <li key={m.label}>{m.label}</li>)}</ul>
              </>
            ) : (
              <p className="mt-3 text-sm text-zinc-400">Your profile is complete.</p>
            )}
            <LinkButton to="/app/profile" variant="secondary" size="sm" className="mt-4 w-full">Edit profile</LinkButton>
          </Card>
          <Card>
            <h2 className="font-semibold text-white">Your skills</h2>
            {p.skills.length ? (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {[...p.skills].sort((a, b) => b.proficiency - a.proficiency).slice(0, 12).map((s) => (
                  <span key={s.id} className="rounded-md bg-white/[0.05] px-2 py-0.5 text-xs text-zinc-300">{s.skill.name} · {s.proficiency}</span>
                ))}
              </div>
            ) : (
              <p className="mt-2 text-sm text-zinc-400">No skills yet.</p>
            )}
          </Card>
          <Card>
            <h2 className="font-semibold text-white">Quick actions</h2>
            <div className="mt-3 grid gap-2">
              <LinkButton to="/app/resume" variant="secondary" size="sm"><FileIcon className="h-4 w-4" /> Upload a resume</LinkButton>
              <LinkButton to="/app/jobs" variant="secondary" size="sm">Browse all listings</LinkButton>
            </div>
          </Card>
        </aside>
      </div>
    </>
  );
}

function Stat({ icon, label, value, hint }: { icon: ReactNode; label: string; value: string; hint: string }) {
  return (
    <Card className="p-4 sm:p-5">
      <div className="flex items-center gap-2 text-xs text-zinc-400">
        <span className="text-zinc-100">{icon}</span>
        {label}
      </div>
      <p className="mt-2 text-3xl font-semibold text-white">{value}</p>
      <p className="mt-0.5 truncate text-xs text-zinc-500">{hint}</p>
    </Card>
  );
}
