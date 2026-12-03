import { useState } from "react";
import { errorMessage } from "../api/client";
import { savedJobsApi } from "../api/endpoints";
import { BookmarkIcon, GitMergeIcon } from "../components/icons";
import { JobCard, SampleNotice, SaveButton } from "../components/jobs";
import { Alert, Badge, Button, EmptyState, ErrorState, LinkButton, Loading, PageHeader } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { shortDate } from "../lib/format";

const PAGE_SIZE = 50;

export function SavedJobsPage() {
  const state = useAsync(() => savedJobsApi.list(PAGE_SIZE), []);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState<string | null>(null);

  async function loadMore() {
    const current = state.data!;
    setLoadingMore(true);
    setMoreError(null);
    try {
      const next = await savedJobsApi.list(PAGE_SIZE, current.items.length);
      state.setData((p) => ({ ...p!, items: [...p!.items, ...next.items], total: next.total }));
    } catch (err) {
      setMoreError(errorMessage(err));
    } finally {
      setLoadingMore(false);
    }
  }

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
              <LinkButton to="/app/recommendations"><GitMergeIcon className="h-4 w-4" /> See my matches</LinkButton>
              <LinkButton to="/app/jobs" variant="secondary">Browse jobs</LinkButton>
            </div>
          }
        >
          Use the bookmark button on any listing or match to keep it here.
        </EmptyState>
      ) : (
        <div className="space-y-3">
          {page.notice && <SampleNotice text={page.notice} />}
          <p className="text-xs text-zinc-500">{page.total} saved{page.items.length < page.total && ` · showing ${page.items.length}`}</p>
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
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-500">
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
          {moreError && <Alert tone="red">{moreError}</Alert>}
          {page.items.length < page.total && (
            <div className="flex justify-center pt-2">
              <Button variant="secondary" onClick={loadMore} loading={loadingMore}>
                Show more ({page.total - page.items.length} left)
              </Button>
            </div>
          )}
        </div>
      )}
    </>
  );
}
