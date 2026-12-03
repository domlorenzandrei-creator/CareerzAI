import { useNavigate, useParams } from "react-router";
import { ApiError } from "../api/client";
import { recommendationsApi } from "../api/endpoints";
import { ArrowLeftIcon } from "../components/icons";
import { JobBadges, JobMeta, SaveButton } from "../components/jobs";
import { isProfileMissing, NoProfile } from "../components/NoProfile";
import { EligibilityBadge, FeedbackControls, ScoreBreakdown, SemanticBadge } from "../components/scoring";
import { Alert, Button, Card, useDocumentTitle, EmptyState, ErrorState, LinkButton, Loading, ProgressBar, ScoreRing } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { JobDetailView } from "./JobDetail";

export function RecommendationDetailPage() {
  const { jobId = "" } = useParams();
  const navigate = useNavigate();
  const state = useAsync(() => recommendationsApi.get(jobId), [jobId]);
  useDocumentTitle(state.data ? `Match: ${state.data.job.title}` : "Match");

  if (state.loading && !state.data) return <Loading label="Computing your match…" />;
  if (state.error) {
    if (isProfileMissing(state.error)) return <NoProfile what="Match breakdowns" />;
    if (state.error instanceof ApiError && [404, 422].includes(state.error.status)) {
      return <EmptyState title="Listing not found" action={<LinkButton to="/app/recommendations" variant="secondary">Back to matches</LinkButton>}>It may have been unpublished.</EmptyState>;
    }
    return <ErrorState error={state.error} onRetry={state.reload} />;
  }
  const r = state.data!;
  const update = (patch: Partial<typeof r>) => state.setData({ ...r, ...patch });

  return (
    <>
      <Button variant="ghost" size="sm" className="mb-4 -ml-2" onClick={() => navigate(-1)}>
        <ArrowLeftIcon className="h-4 w-4" /> Back
      </Button>

      <Card>
        <div className="flex flex-col gap-6 md:flex-row md:items-start">
          <div className="flex gap-5">
            <div className="text-center">
              <ScoreRing score={r.compatibility_score} size={88} />
              <p className="mt-1 text-[11px] tracking-wide text-zinc-500 uppercase">Compatibility</p>
            </div>
            <div className="text-center">
              <ScoreRing score={r.potential_score} size={88} />
              <p className="mt-1 text-[11px] tracking-wide text-zinc-500 uppercase">Potential</p>
            </div>
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <EligibilityBadge status={r.eligibility.status} />
              <JobBadges job={r.job} />
              <SemanticBadge semantic={r.semantic} />
            </div>
            <h1 className="mt-2 text-2xl font-semibold text-white">{r.job.title}</h1>
            <div className="mt-1.5"><JobMeta job={r.job} /></div>
            <p className="mt-3 text-sm text-zinc-300">{r.summary}</p>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.05] pt-4">
          <FeedbackControls jobId={r.job.id} feedback={r.feedback} onChange={(feedback) => update({ feedback })} />
          <SaveButton jobId={r.job.id} saved={r.saved} onChange={(saved) => update({ saved })} />
        </div>
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Card>
            <h2 className="font-semibold text-white">Score breakdown</h2>
            <p className="mt-1 mb-4 text-xs text-zinc-500">Scoring version {r.scoring_version}. Weights depend on your career stage.</p>
            <ScoreBreakdown components={r.components} total={r.compatibility_score} />
          </Card>
          <Card>
            <h2 className="mb-4 font-semibold text-white">About this listing</h2>
            <JobDetailView job={r.job} />
          </Card>
        </div>

        <aside className="space-y-4">
          <Card>
            <h2 className="font-semibold text-white">Eligibility</h2>
            {r.eligibility.reasons.length === 0 ? (
              <p className="mt-2 text-sm text-zinc-400">You meet every hard requirement of this listing.</p>
            ) : (
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">
                {r.eligibility.reasons.map((reason) => <li key={reason.code + reason.message}>{reason.message}</li>)}
              </ul>
            )}
          </Card>
          {r.strengths.length > 0 && (
            <Card>
              <h2 className="font-semibold text-emerald-300">Strengths</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">{r.strengths.map((s) => <li key={s}>{s}</li>)}</ul>
            </Card>
          )}
          <Card>
            <h2 className="font-semibold text-amber-200">Skill gaps</h2>
            {r.skill_gaps.length === 0 ? (
              <p className="mt-2 text-sm text-zinc-400">No skill gaps for this listing.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-sm">
                {r.skill_gaps.map((g) => (
                  <li key={g.skill} className="flex items-center justify-between gap-2">
                    <span className="text-zinc-200">{g.name}</span>
                    <span className="text-xs text-zinc-500">
                      {g.required ? "required" : "nice to have"} · {g.kind === "missing" ? "missing" : `level ${g.your_level} of ${g.expected_level}`}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {r.suggestions.length > 0 && (
            <Card>
              <h2 className="font-semibold text-white">Suggestions</h2>
              <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-zinc-300">{r.suggestions.map((s) => <li key={s}>{s}</li>)}</ul>
            </Card>
          )}
          <Card>
            <div className="flex items-baseline justify-between text-sm">
              <h2 className="font-semibold text-white">Data completeness</h2>
              <span className="text-zinc-300">{Math.round(r.data_completeness * 100)}%</span>
            </div>
            <ProgressBar value={r.data_completeness * 100} className="mt-2" />
            <p className="mt-2 text-xs text-zinc-500">Share of the score backed by information in your profile.</p>
          </Card>
          <Alert tone="info">{r.disclaimer}</Alert>
        </aside>
      </div>
    </>
  );
}
