import { useRef, useState } from "react";
import type { DragEvent, ReactNode } from "react";
import { Link } from "react-router";
import { ApiError, errorMessage } from "../api/client";
import { profileApi, resumeApi } from "../api/endpoints";
import type {
  CareerStage,
  Confidence,
  EducationLevel,
  ExtractionReview,
  Profile,
  ProfileWrite,
  Resume,
  ResumeApplyResult,
} from "../api/types";
import { CheckIcon, DownloadIcon, FileIcon, TrashIcon, UploadIcon } from "../components/icons";
import { Alert, Badge, Button, Card, ConfirmDialog, ErrorState, Loading, PageHeader, ProgressBar } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { CAREER_STAGES, EDUCATION, fileSize, PROFICIENCY, shortDate } from "../lib/format";

const MAX_BYTES = 5 * 1024 * 1024;
const ACCEPT = {
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};

const notFound = (err: unknown) => err instanceof ApiError && err.status === 404;

interface Loaded {
  resume: Resume | null;
  review: ExtractionReview | null;
  profile: Profile | null;
}

async function loadAll(): Promise<Loaded> {
  const [resume, profile] = await Promise.all([
    resumeApi.get().catch((e) => (notFound(e) ? null : Promise.reject(e))),
    profileApi.get().catch((e) => (notFound(e) ? null : Promise.reject(e))),
  ]);
  const review = resume ? await resumeApi.extraction() : null;
  return { resume, review, profile };
}

/** Client-side checks give instant feedback; the server re-validates everything. */
export function checkFile(file: File): string | null {
  const ext = file.name.toLowerCase().split(".").pop();
  if (ext !== "pdf" && ext !== "docx") {
    return ext === "doc"
      ? "Legacy .doc files aren't supported. Save it as .docx or PDF."
      : "Only PDF and DOCX files are supported.";
  }
  if (file.size === 0) return "That file is empty.";
  if (file.size > MAX_BYTES) return `That file is ${fileSize(file.size)}. The limit is 5 MB.`;
  return null;
}

export function ResumePage() {
  const state = useAsync(loadAll, []);
  const [progress, setProgress] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [applied, setApplied] = useState<ResumeApplyResult | null>(null);

  async function upload(file: File) {
    const problem = checkFile(file);
    setUploadError(problem);
    setApplied(null);
    if (problem) return;
    setProgress(0);
    try {
      const result = await resumeApi.upload(file, (f) => setProgress(f));
      state.setData((current) => ({
        profile: current?.profile ?? null,
        resume: result.resume,
        review: result.review,
      }));
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setProgress(null);
    }
  }

  async function remove() {
    setDeleting(true);
    try {
      await resumeApi.remove();
      state.setData((c) => ({ profile: c?.profile ?? null, resume: null, review: null }));
      setApplied(null);
      setConfirmDelete(false);
    } catch (err) {
      setUploadError(errorMessage(err));
    } finally {
      setDeleting(false);
    }
  }

  if (state.loading && !state.data) return <Loading />;
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  const { resume, review, profile } = state.data!;

  return (
    <>
      <PageHeader
        title="Resume"
        description="Upload a PDF or DOCX. Text is extracted locally, no external services, and you decide what goes into your profile."
      />
      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <div className="space-y-4">
          {resume ? (
            <ResumeCard
              resume={resume}
              onReplace={upload}
              onDelete={() => setConfirmDelete(true)}
              onError={setUploadError}
              busy={progress !== null}
            />
          ) : (
            <Dropzone onFile={upload} disabled={progress !== null} />
          )}
          {progress !== null && (
            <Card>
              <p className="text-sm text-slate-300">{progress < 1 ? "Uploading…" : "Extracting text and looking for skills…"}</p>
              <ProgressBar value={progress * 100} className="mt-2" />
            </Card>
          )}
          {uploadError && <Alert tone="red" title="Upload problem">{uploadError}</Alert>}
          <Card>
            <h2 className="text-sm font-semibold text-white">What happens to your file</h2>
            <ul className="mt-2 space-y-1.5 text-xs text-slate-400">
              <li>• Stored privately under a random name; only you can download it.</li>
              <li>• Raw text isn't stored, only the suggestions below.</li>
              <li>• No OCR: scanned or image-only PDFs give no suggestions.</li>
              <li>• Deleting the resume or your account removes the file.</li>
            </ul>
          </Card>
        </div>

        <div>
          {applied && <ApplyResult result={applied} />}
          {!resume ? (
            <Card className="flex h-full min-h-60 flex-col items-center justify-center text-center">
              <FileIcon className="h-8 w-8 text-slate-600" />
              <p className="mt-3 text-sm text-slate-400">Upload a resume to see extracted suggestions here.</p>
            </Card>
          ) : review && review.status !== "succeeded" ? (
            <Alert tone="amber" title={review.status === "no_text" ? "No text found" : "Text couldn't be extracted"}>
              {resume.extraction.message}
            </Alert>
          ) : review?.suggestions ? (
            <ReviewForm
              key={resume.uploaded_at}
              review={review}
              profile={profile}
              onApplied={(result) => {
                setApplied(result);
                state.setData((c) => ({ ...c!, profile: result.profile, resume: { ...c!.resume!, applied_at: new Date().toISOString() } }));
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            />
          ) : null}
        </div>
      </div>
      <ConfirmDialog
        open={confirmDelete}
        title="Delete your resume?"
        confirmLabel="Delete resume"
        danger
        busy={deleting}
        onConfirm={remove}
        onCancel={() => setConfirmDelete(false)}
      >
        The file and its extracted suggestions are deleted. Anything you already applied to your profile stays.
      </ConfirmDialog>
    </>
  );
}

function Dropzone({ onFile, disabled }: { onFile: (f: File) => void; disabled?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    const file = e.dataTransfer.files[0];
    if (file && !disabled) onFile(file);
  }
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={`card flex flex-col items-center gap-3 border-2 border-dashed p-8 text-center transition ${over ? "border-electric-400/70 bg-electric-500/5" : "border-white/10"}`}
    >
      <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-electric-500/20 to-violet-500/20 text-electric-300">
        <UploadIcon className="h-6 w-6" />
      </div>
      <p className="text-sm text-slate-300">Drag a file here, or</p>
      <Button onClick={() => input.current?.click()} disabled={disabled}>Choose a file</Button>
      <p className="text-xs text-slate-500">PDF or DOCX · up to 5 MB · 30 pages</p>
      <input
        ref={input}
        type="file"
        accept={`.pdf,.docx,${ACCEPT.pdf},${ACCEPT.docx}`}
        className="sr-only"
        aria-label="Resume file"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) onFile(file);
        }}
      />
    </div>
  );
}

function ResumeCard({
  resume,
  onReplace,
  onDelete,
  onError,
  busy,
}: {
  resume: Resume;
  onReplace: (f: File) => void;
  onDelete: () => void;
  onError: (msg: string) => void;
  busy: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [downloading, setDownloading] = useState(false);
  const statusTone = { succeeded: "green", no_text: "amber", failed: "red" } as const;
  return (
    <Card>
      <div className="flex items-start gap-3">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-electric-500/15 text-electric-300">
          <FileIcon className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-white" title={resume.filename}>{resume.filename}</p>
          <p className="text-xs text-slate-500">
            {resume.format.toUpperCase()} · {fileSize(resume.size_bytes)}
            {resume.page_count ? ` · ${resume.page_count} page${resume.page_count === 1 ? "" : "s"}` : ""} · {shortDate(resume.uploaded_at)}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Badge tone={statusTone[resume.extraction.status]}>
              {resume.extraction.status === "succeeded" ? "Text extracted" : resume.extraction.status === "no_text" ? "No text (scanned?)" : "Extraction failed"}
            </Badge>
            {resume.applied_at && <Badge tone="violet">Applied {shortDate(resume.applied_at)}</Badge>}
          </div>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="secondary"
          loading={downloading}
          onClick={async () => {
            setDownloading(true);
            try {
              await resumeApi.download(resume.format);
            } catch (err) {
              onError(errorMessage(err));
            } finally {
              setDownloading(false);
            }
          }}
        >
          <DownloadIcon className="h-4 w-4" /> Download
        </Button>
        <Button size="sm" variant="secondary" disabled={busy} onClick={() => input.current?.click()}>
          <UploadIcon className="h-4 w-4" /> Replace
        </Button>
        <Button size="sm" variant="danger" onClick={onDelete}>
          <TrashIcon className="h-4 w-4" /> Delete
        </Button>
        <input
          ref={input}
          type="file"
          accept={`.pdf,.docx,${ACCEPT.pdf},${ACCEPT.docx}`}
          className="sr-only"
          aria-label="Replacement resume file"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) onReplace(file);
          }}
        />
      </div>
    </Card>
  );
}

function ConfidenceBadge({ level }: { level: Confidence }) {
  const tone = level === "high" ? "green" : level === "medium" ? "blue" : "amber";
  return <Badge tone={tone}>{level} confidence</Badge>;
}

interface FieldChoice<T> {
  apply: boolean;
  value: T;
}

function Row({
  label,
  current,
  checked,
  onToggle,
  children,
  confidence,
  unchanged = false,
}: {
  label: string;
  current: string | null;
  /** The suggested value equals what the profile already has. */
  unchanged?: boolean;
  checked: boolean;
  onToggle: (v: boolean) => void;
  children: ReactNode;
  confidence?: Confidence;
}) {
  return (
    <div className={`rounded-xl border p-4 transition ${checked ? "border-electric-500/40 bg-electric-500/[0.04]" : "border-white/[0.07]"}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="inline-flex items-center gap-2 text-sm font-medium text-white">
          <input type="checkbox" className="h-4 w-4 accent-electric-500" checked={checked} onChange={(e) => onToggle(e.target.checked)} />
          {label}
        </label>
        {confidence && <ConfidenceBadge level={confidence} />}
      </div>
      <div className="mt-3">{children}</div>
      <p className="mt-2 text-xs text-slate-500">
        Currently in your profile: <span className="text-slate-400">{current || "not set"}</span>
        {checked &&
          (unchanged ? (
            <span className="text-slate-400"> · same as now, nothing changes</span>
          ) : (
            <span className="text-electric-300"> · will be replaced</span>
          ))}
      </p>
    </div>
  );
}

function ReviewForm({
  review,
  profile,
  onApplied,
}: {
  review: ExtractionReview;
  profile: Profile | null;
  onApplied: (r: ResumeApplyResult) => void;
}) {
  const s = review.suggestions!;
  const draft = s.draft_apply_payload.profile;
  const draftSkills = new Set(s.draft_apply_payload.skills.map((x) => x.skill));
  const owned = new Set(profile?.skills.map((ps) => ps.skill.slug) ?? []);

  const [stage, setStage] = useState<CareerStage>("fresh_graduate");
  const [title, setTitle] = useState<FieldChoice<string>>({ apply: "current_title" in draft, value: s.job_titles[0] ?? "" });
  const [education, setEducation] = useState<FieldChoice<{ level: EducationLevel; field: string }>>({
    apply: "education_level" in draft,
    value: { level: s.education?.level ?? "bachelor", field: s.education?.field_of_study ?? "" },
  });
  const [years, setYears] = useState<FieldChoice<string>>({ apply: "years_experience" in draft, value: String(s.years_experience?.value ?? "") });
  const [summary, setSummary] = useState<FieldChoice<string>>({ apply: "summary" in draft, value: s.summary?.value ?? "" });
  const [skills, setSkills] = useState(() =>
    Object.fromEntries(s.skills.map((sk) => [sk.skill, { apply: draftSkills.has(sk.skill) && !owned.has(sk.skill), level: 3 }])),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const yearsInvalid = years.apply && (years.value.trim() === "" || Number.isNaN(Number(years.value)) || Number(years.value) < 0 || Number(years.value) > 60);
  const selectedSkills = Object.entries(skills).filter(([slug, v]) => v.apply && !owned.has(slug));
  // Values identical to the profile are neither sent nor counted as changes.
  const same = {
    title: !!profile && profile.current_title === title.value.trim(),
    education:
      !!profile &&
      profile.education_level === education.value.level &&
      (profile.field_of_study ?? "") === education.value.field.trim(),
    years: !!profile && profile.years_experience === Number(years.value),
    summary: !!profile && profile.summary === summary.value.trim(),
  };
  const update: ProfileWrite = {};
  if (title.apply && title.value.trim() && !same.title) update.current_title = title.value.trim();
  if (education.apply && !same.education) {
    update.education_level = education.value.level;
    if (education.value.field.trim()) update.field_of_study = education.value.field.trim();
  }
  if (years.apply && !yearsInvalid && !same.years) update.years_experience = Number(years.value);
  if (summary.apply && summary.value.trim() && !same.summary) update.summary = summary.value.trim();
  const changeCount = Object.keys(update).length + selectedSkills.length;

  async function apply() {
    setBusy(true);
    setError(null);
    try {
      const result = await resumeApi.apply({
        ...(profile ? {} : { career_stage: stage }),
        ...(Object.keys(update).length ? { profile: update } : {}),
        skills: selectedSkills.map(([skill, v]) => ({ skill, proficiency: v.level })),
      });
      onApplied(result);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Alert tone="blue" title="Review before applying">{review.notice}</Alert>
      {s.warnings.length > 0 && (
        <Alert tone="amber">
          <ul className="space-y-0.5">{s.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </Alert>
      )}

      {(s.name || s.contact.emails.length > 0 || s.contact.phones.length > 0 || s.contact.links.length > 0) && (
        <Card>
          <h2 className="text-sm font-semibold text-white">Personal details found</h2>
          <p className="mt-1 text-xs text-slate-500">Shown for your review only. These are never added to your profile.</p>
          <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
            {s.name && <div><dt className="text-xs text-slate-500">Name</dt><dd className="text-slate-300">{s.name.value}</dd></div>}
            {s.contact.emails.length > 0 && <div><dt className="text-xs text-slate-500">Email</dt><dd className="break-all text-slate-300">{s.contact.emails.join(", ")}</dd></div>}
            {s.contact.phones.length > 0 && <div><dt className="text-xs text-slate-500">Phone</dt><dd className="text-slate-300">{s.contact.phones.join(", ")}</dd></div>}
            {s.contact.links.length > 0 && <div><dt className="text-xs text-slate-500">Links</dt><dd className="break-all text-slate-300">{s.contact.links.join(", ")}</dd></div>}
          </dl>
        </Card>
      )}

      <Card>
        <h2 className="font-semibold text-white">Profile details</h2>
        <p className="mt-1 text-sm text-slate-400">Tick what you want to apply. You can edit each value first.</p>
        <div className="mt-4 space-y-3">
          {!profile && (
            <div className="rounded-xl border border-violet-400/30 bg-violet-500/[0.05] p-4">
              <label className="label" htmlFor="stage">Career stage (needed to create your profile)</label>
              <select id="stage" className="input" value={stage} onChange={(e) => setStage(e.target.value as CareerStage)}>
                {Object.entries(CAREER_STAGES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
          )}
          {s.job_titles.length > 0 && (
            <Row label="Current title" current={profile?.current_title ?? null} unchanged={same.title} checked={title.apply} onToggle={(apply) => setTitle({ ...title, apply })}>
              <select className="input" value={title.value} onChange={(e) => setTitle({ ...title, value: e.target.value })} aria-label="Job title">
                {s.job_titles.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </Row>
          )}
          {s.education && (
            <Row
              label="Education"
              unchanged={same.education}
              confidence={s.education.confidence}
              current={profile?.education_level ? `${EDUCATION[profile.education_level]}${profile.field_of_study ? `, ${profile.field_of_study}` : ""}` : null}
              checked={education.apply}
              onToggle={(apply) => setEducation({ ...education, apply })}
            >
              <div className="grid gap-2 sm:grid-cols-2">
                <select className="input" value={education.value.level} aria-label="Education level" onChange={(e) => setEducation({ ...education, value: { ...education.value, level: e.target.value as EducationLevel } })}>
                  {Object.entries(EDUCATION).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
                <input className="input" placeholder="Field of study" aria-label="Field of study" value={education.value.field} onChange={(e) => setEducation({ ...education, value: { ...education.value, field: e.target.value } })} />
              </div>
              <p className="mt-2 text-xs text-slate-500">Found: “{s.education.evidence}”{s.education.in_progress && " (looks in progress)"}</p>
            </Row>
          )}
          {s.years_experience && (
            <Row
              label="Years of experience"
              unchanged={same.years}
              confidence={s.years_experience.confidence}
              current={profile ? String(profile.years_experience) : null}
              checked={years.apply}
              onToggle={(apply) => setYears({ ...years, apply })}
            >
              <input className="input sm:w-40" type="number" min={0} max={60} step={0.5} aria-label="Years of experience" value={years.value} onChange={(e) => setYears({ ...years, value: e.target.value })} />
              <p className="mt-2 text-xs text-slate-500">
                {s.years_experience.method === "stated" ? "Stated in your resume." : "Estimated from date ranges: check it, it may include unrelated roles."}
              </p>
              {yearsInvalid && <p className="mt-1 text-xs text-rose-300">Enter a number between 0 and 60.</p>}
            </Row>
          )}
          {s.summary && (
            <Row label="Summary" unchanged={same.summary} confidence={s.summary.confidence} current={profile?.summary ? `${profile.summary.slice(0, 80)}${profile.summary.length > 80 ? "…" : ""}` : null} checked={summary.apply} onToggle={(apply) => setSummary({ ...summary, apply })}>
              <textarea className="input" rows={4} maxLength={5000} aria-label="Summary" value={summary.value} onChange={(e) => setSummary({ ...summary, value: e.target.value })} />
            </Row>
          )}
          {!s.job_titles.length && !s.education && !s.years_experience && !s.summary && (
            <p className="text-sm text-slate-500">No profile details were recognised.</p>
          )}
        </div>
      </Card>

      <Card>
        <h2 className="font-semibold text-white">Skills found ({s.skills.length})</h2>
        <p className="mt-1 text-sm text-slate-400">
          Choose a level for each skill you add: it's never guessed. Skills already in your profile are left unchanged.
        </p>
        {s.skills.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">No known skills were recognised. Add them on your profile page.</p>
        ) : (
          <ul className="mt-4 divide-y divide-white/[0.05]">
            {s.skills.map((sk) => {
              const have = owned.has(sk.skill);
              const choice = skills[sk.skill]!;
              return (
                <li key={sk.skill} className="flex flex-wrap items-center gap-3 py-2.5">
                  <label className={`inline-flex flex-1 items-center gap-2 text-sm ${have ? "text-slate-500" : "text-slate-200"}`}>
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-electric-500"
                      disabled={have}
                      checked={choice.apply && !have}
                      onChange={(e) => setSkills({ ...skills, [sk.skill]: { ...choice, apply: e.target.checked } })}
                    />
                    {sk.name}
                    {sk.matched.toLowerCase() !== sk.name.toLowerCase() && <span className="text-xs text-slate-500">(“{sk.matched}”)</span>}
                  </label>
                  {have ? (
                    <Badge><CheckIcon className="h-3 w-3" /> already in profile</Badge>
                  ) : (
                    <>
                      {sk.confidence !== "high" && <ConfidenceBadge level={sk.confidence} />}
                      <select
                        className="input w-40 py-1.5"
                        aria-label={`${sk.name} level`}
                        value={choice.level}
                        disabled={!choice.apply}
                        onChange={(e) => setSkills({ ...skills, [sk.skill]: { ...choice, level: Number(e.target.value) } })}
                      >
                        {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} · {PROFICIENCY[n]}</option>)}
                      </select>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      <div className="card sticky bottom-4 flex flex-wrap items-center justify-between gap-3 p-4">
        <p className="text-sm text-slate-300">
          {changeCount === 0 ? "Nothing selected." : `${changeCount} change${changeCount === 1 ? "" : "s"} will be applied to your profile.`}
          {!profile && changeCount > 0 && " A profile will be created."}
        </p>
        {error && <Alert tone="red" className="w-full">{error}</Alert>}
        <Button onClick={apply} loading={busy} disabled={changeCount === 0 || yearsInvalid}>
          Apply selected
        </Button>
      </div>
    </div>
  );
}

function ApplyResult({ result }: { result: ResumeApplyResult }) {
  return (
    <Alert tone="green" title="Applied to your profile" className="mb-4">
      {result.profile_created && "Profile created. "}
      {result.applied_fields.length > 0 && `Updated: ${result.applied_fields.join(", ").replace(/_/g, " ")}. `}
      {result.skills_added.length > 0 && `Added ${result.skills_added.length} skill${result.skills_added.length === 1 ? "" : "s"}. `}
      {result.skills_already_present.length > 0 && `${result.skills_already_present.length} already present (unchanged). `}
      <Link to="/app/recommendations" className="underline underline-offset-2">See your updated matches</Link>
    </Alert>
  );
}
