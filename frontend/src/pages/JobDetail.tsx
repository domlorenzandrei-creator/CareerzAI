import { useNavigate, useParams } from "react-router";
import { ApiError } from "../api/client";
import { jobsApi } from "../api/endpoints";
import type { JobDetail, JobSkill } from "../api/types";
import { ArrowLeftIcon, SparkIcon } from "../components/icons";
import { JobBadges, JobMeta, SampleNotice, SaveButton, useSavedIds } from "../components/jobs";
import { Button, Card, useDocumentTitle, EmptyState, ErrorState, LinkButton, Loading } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { EDUCATION, PROFICIENCY } from "../lib/format";

function SkillList({ title, skills }: { title: string; skills: JobSkill[] }) {
  if (!skills.length) return null;
  return (
    <div>
      <h3 className="label">{title}</h3>
      <ul className="flex flex-wrap gap-1.5">
        {skills.map(({ skill, min_proficiency }) => (
          <li key={skill.id} className="rounded-md bg-white/[0.05] px-2.5 py-1 text-xs text-slate-200">
            {skill.name}
            {min_proficiency && <span className="ml-1 text-slate-500">· {PROFICIENCY[min_proficiency]}+</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function JobDetailView({ job }: { job: JobDetail }) {
  return (
    <div className="space-y-5">
      <SampleNotice text={job.listing_notice} />
      <div className="grid gap-4 sm:grid-cols-2">
        <SkillList title="Required skills" skills={job.required_skills} />
        <SkillList title="Nice to have" skills={job.nice_to_have_skills} />
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-slate-400">
        <span>Experience: {job.min_years_experience ? `${job.min_years_experience}+ years` : "none required"}</span>
        <span>Education: {job.min_education_level ? EDUCATION[job.min_education_level] : "not specified"}</span>
      </div>
      <div className="text-sm leading-relaxed whitespace-pre-line text-slate-300">{job.description}</div>
      {job.external_url && (
        <a href={job.external_url} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-electric-300 hover:text-electric-400">
          View the original posting ↗
        </a>
      )}
    </div>
  );
}

export function JobDetailPage() {
  const { jobId = "" } = useParams();
  const navigate = useNavigate();
  const saved = useSavedIds();
  const state = useAsync(() => jobsApi.get(jobId), [jobId]);
  useDocumentTitle(state.data?.title ?? "Job");

  if (state.loading && !state.data) return <Loading />;
  if (state.error) {
    if (state.error instanceof ApiError && (state.error.status === 404 || state.error.status === 422)) {
      return (
        <EmptyState title="Listing not found" action={<LinkButton to="/app/jobs" variant="secondary">Back to jobs</LinkButton>}>
          It may have been unpublished.
        </EmptyState>
      );
    }
    return <ErrorState error={state.error} onRetry={state.reload} />;
  }
  const job = state.data!;
  return (
    <>
      <Button variant="ghost" size="sm" className="mb-4 -ml-2" onClick={() => navigate(-1)}>
        <ArrowLeftIcon className="h-4 w-4" /> Back
      </Button>
      <Card>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <JobBadges job={job} />
            <h1 className="mt-3 text-2xl font-semibold text-white">{job.title}</h1>
            <div className="mt-2">
              <JobMeta job={job} />
            </div>
          </div>
          <div className="flex shrink-0 gap-2">
            <SaveButton jobId={job.id} saved={saved.ids.has(job.id)} onChange={(s) => saved.set(job.id, s)} />
            <LinkButton to={`/app/recommendations/${job.id}`} size="sm">
              <SparkIcon className="h-4 w-4" /> My match
            </LinkButton>
          </div>
        </div>
        <div className="mt-6">
          <JobDetailView job={job} />
        </div>
      </Card>
    </>
  );
}
