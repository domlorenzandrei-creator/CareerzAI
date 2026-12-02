import { savedJobsApi } from "../api/endpoints";
import { BookmarkIcon, SparkIcon } from "../components/icons";
import { JobCard, SampleNotice, SaveButton } from "../components/jobs";
import { Badge, EmptyState, ErrorState, LinkButton, Loading, PageHeader } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { shortDate } from "../lib/format";

export function SavedJobsPage() {
  const state = useAsync(() => savedJobsApi.list(100), []);

  if (state.loading && !state.data) return <Loading />;
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  const page = state.data!;

  return (
    <>
      <PageHeader title="Saved jobs" description="Listings you bookmarked, newest first." />
      {page.items.length === 0 ? (
        <EmptyState
          icon={<BookmarkIcon />}
          title="No saved jobs yet"
          action={
            <div className="flex gap-2">
              <LinkButton to="/app/recommendations"><SparkIcon className="h-4 w-4" /> See my matches</LinkButton>
              <LinkButton to="/app/jobs" variant="secondary">Browse jobs</LinkButton>
            </div>
          }
        >
          Use the bookmark button on any listing or match to keep it here.
        </EmptyState>
      ) : (
        <div className="space-y-3">
          {page.notice && <SampleNotice text={page.notice} />}
          <p className="text-xs text-slate-500">{page.total} saved</p>
          {page.items.map(({ job, saved_at, available }) => (
            <JobCard
              key={job.id}
              job={job}
              to={available ? `/app/recommendations/${job.id}` : `/app/saved`}
              aside={
                <SaveButton
                  jobId={job.id}
                  saved
                  onChange={() =>
                    state.setData((p) => ({ ...p!, items: p!.items.filter((i) => i.job.id !== job.id), total: p!.total - 1 }))
                  }
                />
              }
              footer={
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                  <span>Saved {shortDate(saved_at)}</span>
                  {available ? (
                    <LinkButton to={`/app/recommendations/${job.id}`} size="sm" variant="secondary">See my match</LinkButton>
                  ) : (
                    <Badge tone="red">No longer listed</Badge>
                  )}
                </div>
              }
            />
          ))}
        </div>
      )}
    </>
  );
}
