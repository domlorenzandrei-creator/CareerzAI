import { Link, useNavigate, useParams } from "react-router";
import { ApiError } from "../api/client";
import { careersApi } from "../api/endpoints";
import type { CareerRecommendationDetail, CareerRole } from "../api/types";
import { ArrowLeftIcon, BriefcaseIcon, CheckIcon } from "../components/icons";
import { isProfileMissing } from "../components/NoProfile";
import { ScoreBreakdown } from "../components/scoring";
import { Alert, Badge, Button, Card, useDocumentTitle, EmptyState, ErrorState, LinkButton, Loading, ProgressBar, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CATEGORIES, FIT_LEVELS, PROFICIENCY, READINESS, wholeScore } from "../lib/format";

type Loaded = { kind: "personal"; data: CareerRecommendationDetail } | { kind: "public"; data: CareerRole };

async function load(slug: string): Promise<Loaded> {
  try {
    return { kind: "personal", data: await careersApi.recommendation(slug) };
  } catch (err) {
    if (isProfileMissing(err)) return { kind: "public", data: await careersApi.role(slug) };
    throw err;
  }
}

function RoleInfo({ role }: { role: CareerRole }) {
  return (
    <div className="space-y-6">
      <Card>
        <h2 className="font-semibold text-white">What the work involves</h2>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">{role.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
        {role.also_known_as.length > 0 && (
          <p className="mt-4 text-xs text-zinc-500">Also known as: {role.also_known_as.join(", ")}</p>
        )}
      </Card>
      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <h2 className="font-semibold text-white">Core skills (typical entry level)</h2>
          <ul className="mt-3 space-y-1.5 text-sm">
            {role.core_skills.map((s) => (
              <li key={s.slug} className="flex justify-between gap-3 text-zinc-300">
                <span>
                  {s.name}
                  {s.alternatives.length > 0 && (
                    <span className="text-xs text-zinc-500"> or {s.alternatives.map((a) => a.name).join(", ")}</span>
                  )}
                </span>
                <span className="text-xs text-zinc-500">{PROFICIENCY[s.level]}</span>
              </li>
            ))}
          </ul>
          <h3 className="label mt-5">Supporting skills</h3>
          <p className="text-sm text-zinc-400">{role.recommended_skills.map((s) => s.name).join(", ")}</p>
          {role.transferable_skills.length > 0 && (
            <>
              <h3 className="label mt-4">Transferable from other fields</h3>
              <p className="text-sm text-zinc-400">{role.transferable_skills.map((s) => s.name).join(", ")}</p>
            </>
          )}
        </Card>
        <Card>
          <h2 className="font-semibold text-white">Ways in</h2>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">{role.entry_pathways.map((p) => <li key={p}>{p}</li>)}</ul>
          {!role.entry_friendly && (
            <p className="mt-3 text-xs text-amber-200/90">Usually reached after experience in a related role.</p>
          )}
          {role.certifications.length > 0 && (
            <>
              <h3 className="label mt-5">Certifications to consider</h3>
              <ul className="space-y-1 text-sm text-zinc-400">{role.certifications.map((c) => <li key={c}>{c}</li>)}</ul>
            </>
          )}
          {role.learning_topics.length > 0 && (
            <>
              <h3 className="label mt-4">Topics to study</h3>
              <div className="flex flex-wrap gap-1">{role.learning_topics.map((t) => <Badge key={t}>{t}</Badge>)}</div>
            </>
          )}
        </Card>
      </div>
      <Card>
        <h2 className="font-semibold text-white">Related careers</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {role.related_roles.map((r) => (
            <Link key={r.slug} to={`/app/careers/${r.slug}`} className="rounded-lg border border-white/10 px-3 py-1.5 text-sm text-zinc-300 transition hover:border-ink-500 hover:text-white">
              {r.name}
            </Link>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function CareerDetailPage() {
  const { slug = "" } = useParams();
  const navigate = useNavigate();
  const state = useAsync(() => load(slug), [slug]);
  useDocumentTitle(state.data?.kind === "personal" ? state.data.data.role.name : state.data?.data.name ?? "Career");

  if (state.loading && !state.data) return <Loading />;
  if (state.error) {
    if (state.error instanceof ApiError && [404, 422].includes(state.error.status)) {
      return <EmptyState title="Career not found" action={<LinkButton to="/app/careers" variant="secondary">All career paths</LinkButton>} />;
    }
    return <ErrorState error={state.error} onRetry={state.reload} />;
  }
  const loaded = state.data!;
  const role = loaded.kind === "personal" ? loaded.data.role : loaded.data;
  const rec = loaded.kind === "personal" ? loaded.data : null;

  return (
    <>
      <Button variant="ghost" size="sm" className="mb-4 -ml-2" onClick={() => navigate(-1)}>
        <ArrowLeftIcon className="h-4 w-4" /> Back
      </Button>
      <Card>
        <div className="flex flex-col gap-6 md:flex-row md:items-center">
          {rec && (
            <div className="flex gap-5">
              <div className="text-center">
                <ScoreRing score={rec.fit_level === "unrated" ? null : rec.fit_score} size={88} />
                <p className="mt-1 text-[11px] tracking-wide text-zinc-500 uppercase">Career fit</p>
              </div>
              <div className="text-center">
                <ScoreRing score={rec.potential_score} size={88} />
                <p className="mt-1 text-[11px] tracking-wide text-zinc-500 uppercase">Potential</p>
              </div>
            </div>
          )}
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap gap-1.5">
              <Badge tone="neutral">{CATEGORIES[role.category]}</Badge>
              {rec && <Badge tone="strong">{FIT_LEVELS[rec.fit_level]}</Badge>}
              {rec && rec.fit_level !== "unrated" && <Badge title={READINESS[rec.readiness].hint}>{READINESS[rec.readiness].label}</Badge>}
            </div>
            <h1 className="mt-2 text-2xl font-semibold text-white">{role.name}</h1>
            <p className="mt-2 text-sm text-zinc-300">{rec ? rec.summary : role.summary}</p>
            {rec && <p className="mt-1 text-sm text-zinc-500">{role.summary}</p>}
          </div>
          <LinkButton to={`/app/jobs?category=${role.category}`} variant="secondary" size="sm" className="shrink-0">
            <BriefcaseIcon className="h-4 w-4" /> Related listings
          </LinkButton>
        </div>
      </Card>

      {!rec && (
        <Alert tone="info" className="mt-4">
          <Link to="/app/profile" className="underline underline-offset-2">Create your profile</Link> to see your fit,
          skill gaps and a personal learning plan for this career.
        </Alert>
      )}

      {rec && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_22rem]">
          <div className="space-y-6">
            <Card>
              <h2 className="font-semibold text-white">Your learning plan</h2>
              <ol className="mt-4 space-y-3">
                {rec.learning_plan.map((step, i) => (
                  <li key={step.title} className={`flex gap-3 rounded-xl border p-3.5 ${step.completed ? "border-emerald-400/20 bg-emerald-500/[0.04]" : "border-white/[0.07]"}`}>
                    <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${step.completed ? "bg-emerald-500/20 text-emerald-300" : "bg-white/[0.06] text-zinc-300"}`}>
                      {step.completed ? <CheckIcon className="h-4 w-4" /> : i + 1}
                    </span>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-white">{step.title}</p>
                      <p className="mt-0.5 text-xs text-zinc-400">{step.detail}</p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {step.skills.map((s) => (
                          <span key={s.slug} className={`rounded-md px-2 py-0.5 text-xs ${step.have.includes(s.slug) ? "bg-emerald-500/10 text-emerald-200" : "bg-white/[0.05] text-zinc-300"}`}>
                            {step.have.includes(s.slug) && <><CheckIcon className="mr-1 inline h-3 w-3" aria-hidden="true" /><span className="sr-only">Held: </span></>}{s.name}
                          </span>
                        ))}
                      </div>
                      <p className="mt-1.5 text-[11px] text-zinc-500">
                        {step.have.length} of {step.skills.length} skills held
                        {step.completed && " · done: you hold the core skills for this step"}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            </Card>
            <Card>
              <h2 className="font-semibold text-white">How your fit was calculated</h2>
              <p className="mt-1 mb-4 text-xs text-zinc-500">Rule-based scoring ({rec.scoring_version}); weights depend on your career stage.</p>
              <ScoreBreakdown components={rec.components} total={rec.fit_score} />
            </Card>
          </div>
          <aside className="space-y-4">
            {rec.stepping_stone && (
              <Alert tone="info" title="A realistic first step">
                <Link to={`/app/careers/${rec.stepping_stone.slug}`} className="underline underline-offset-2">{rec.stepping_stone.name}</Link>{" "}
                fits you better right now ({wholeScore(rec.stepping_stone.fit_score)}/100) and is a common way into {role.name}.
              </Alert>
            )}
            <Card>
              <h2 className="font-semibold text-white">Next steps</h2>
              <ul className="mt-2 list-disc space-y-2 pl-5 text-sm text-zinc-300">{rec.next_steps.map((s) => <li key={s}>{s}</li>)}</ul>
            </Card>
            {rec.strengths.length > 0 && (
              <Card>
                <h2 className="font-semibold text-emerald-300">Strengths</h2>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">{rec.strengths.map((s) => <li key={s}>{s}</li>)}</ul>
              </Card>
            )}
            <Card>
              <h2 className="font-semibold text-amber-200">Skill gaps</h2>
              {rec.skill_gaps.length === 0 ? (
                <p className="mt-2 text-sm text-zinc-400">You have every core and supporting skill listed.</p>
              ) : (
                <ul className="mt-3 space-y-2 text-sm">
                  {rec.skill_gaps.map((g) => (
                    <li key={g.skill} className="flex items-center justify-between gap-2">
                      <span className="text-zinc-200">
                        {g.name}
                        {g.alternatives.length > 0 && <span className="text-xs text-zinc-500"> or {g.alternatives.map((a) => a.name).join(", ")}</span>}
                        {g.entry && <span className="ml-1.5 text-[10px] text-zinc-300 uppercase">start here</span>}
                      </span>
                      <span className="text-xs text-zinc-500">
                        {g.core ? "core" : "supporting"}{g.kind === "below_level" && ` · ${g.your_level}→${g.expected_level}`}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card>
              <div className="flex items-baseline justify-between text-sm">
                <h2 className="font-semibold text-white">Data completeness</h2>
                <span className="text-zinc-300">{Math.round(rec.data_completeness * 100)}%</span>
              </div>
              <ProgressBar value={rec.data_completeness * 100} className="mt-2" />
            </Card>
            <p className="text-xs text-zinc-500">{rec.disclaimer}</p>
          </aside>
        </div>
      )}

      <div className="mt-6">
        <RoleInfo role={role} />
      </div>
    </>
  );
}
