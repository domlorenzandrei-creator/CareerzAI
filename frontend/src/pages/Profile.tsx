import { useState } from "react";
import type { FormEvent } from "react";
import { ApiError, errorMessage } from "../api/client";
import { profileApi } from "../api/endpoints";
import type {
  CareerStage,
  EducationLevel,
  Profile,
  ProfileSkill,
  ProfileWrite,
  Skill,
  WorkMode,
} from "../api/types";
import { CheckIcon, FileIcon, TrashIcon, UserIcon } from "../components/icons";
import { SkillPicker, TagInput } from "../components/SkillPicker";
import {
  Alert,
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LinkButton,
  Loading,
  PageHeader,
  ProgressBar,
} from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import {
  CAREER_STAGES,
  completeness,
  EDUCATION,
  PROFICIENCY,
  profileChecklist,
  WORK_MODES,
} from "../lib/format";

export function ProfilePage() {
  const state = useAsync<Profile | null>(
    () =>
      profileApi.get().catch((err) => {
        if (err instanceof ApiError && err.code === "profile_not_found") return null;
        throw err;
      }),
    [],
  );

  if (state.loading && state.data === undefined) return <Loading />;
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.data) return <CreateProfile onCreated={(p) => state.setData(p)} />;
  return <EditProfile profile={state.data} onChange={(p) => state.setData(p)} />;
}

// --- create ----------------------------------------------------------------------------------

interface Example {
  label: string;
  description: string;
  profile: ProfileWrite & { career_stage: CareerStage };
  skills: [string, number][];
}

// Starting points for the demo. They are saved to YOUR profile through the normal API and can be
// edited or deleted like anything you type yourself.
const EXAMPLES: Example[] = [
  {
    label: "Fresh graduate → backend",
    description: "CS graduate with Python and SQL projects",
    profile: {
      career_stage: "fresh_graduate",
      headline: "Computer Science graduate building Python APIs",
      target_roles: ["Backend Developer", "Python Developer"],
      education_level: "bachelor",
      field_of_study: "Computer Science",
      location: "Manila, Philippines",
      preferred_work_mode: "hybrid",
      summary: "Built a REST API with FastAPI and PostgreSQL as a capstone project; comfortable with Git and Linux.",
    },
    skills: [["python", 3], ["sql", 3], ["postgresql", 2], ["git", 3], ["rest-api", 2], ["fastapi", 2], ["linux", 2]],
  },
  {
    label: "Career shifter → IT support",
    description: "Customer service rep moving into IT",
    profile: {
      career_stage: "career_shifter",
      current_title: "Customer Service Representative",
      years_experience: 4,
      target_roles: ["IT Support Specialist"],
      education_level: "bachelor",
      field_of_study: "Tourism Management",
      location: "Cebu, Philippines",
      preferred_work_mode: "onsite",
      summary: "Four years resolving customer issues by phone and chat; studying networking basics.",
    },
    skills: [["customer-service", 4], ["communication", 4], ["problem-solving", 3], ["excel", 3], ["networking", 1]],
  },
  {
    label: "Student → data",
    description: "Statistics student who likes spreadsheets",
    profile: {
      career_stage: "student",
      target_roles: ["Data Analyst"],
      education_level: "bachelor",
      field_of_study: "Statistics",
      location: "Quezon City, Philippines",
      preferred_work_mode: "remote",
    },
    skills: [["excel", 3], ["statistics", 3], ["sql", 2], ["python", 1], ["data-visualization", 2]],
  },
];

function CreateProfile({ onCreated }: { onCreated: (p: Profile) => void }) {
  const [stage, setStage] = useState<CareerStage>("fresh_graduate");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function create(example?: Example) {
    setBusy(example?.label ?? "blank");
    setError(null);
    try {
      let profile = await profileApi.create(example ? example.profile : { career_stage: stage });
      for (const [skill, proficiency] of example?.skills ?? []) {
        await profileApi.addSkill({ skill, proficiency });
      }
      if (example) profile = await profileApi.get();
      onCreated(profile);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Create your profile" description="Your profile is what every match and career recommendation is computed from." />
      {error && <Alert tone="red" className="mb-4">{error}</Alert>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="flex items-center gap-2 text-electric-300">
            <UserIcon className="h-5 w-5" />
            <h2 className="font-semibold text-white">Start from scratch</h2>
          </div>
          <p className="mt-2 text-sm text-slate-400">
            Pick your career stage. It changes how matches are weighted (for example, students aren't expected to
            have work experience).
          </p>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {(Object.keys(CAREER_STAGES) as CareerStage[]).map((s) => (
              <label
                key={s}
                className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2.5 text-sm transition ${
                  stage === s ? "border-electric-500/60 bg-electric-500/10 text-white" : "border-white/10 text-slate-300 hover:border-white/20"
                }`}
              >
                <input type="radio" name="stage" className="accent-electric-500" checked={stage === s} onChange={() => setStage(s)} />
                {CAREER_STAGES[s]}
              </label>
            ))}
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Button onClick={() => create()} loading={busy === "blank"} disabled={!!busy}>
              Create profile
            </Button>
            <LinkButton to="/app/resume" variant="secondary">
              <FileIcon className="h-4 w-4" /> Start from my resume
            </LinkButton>
          </div>
        </Card>
        <Card>
          <h2 className="font-semibold text-white">Or start from an example</h2>
          <p className="mt-2 text-sm text-slate-400">
            Handy for exploring the demo. The example is saved to your own profile, and you can edit or remove
            anything afterwards.
          </p>
          <div className="mt-4 space-y-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                disabled={!!busy}
                onClick={() => create(ex)}
                className="flex w-full items-center justify-between rounded-lg border border-white/10 px-4 py-3 text-left transition hover:border-violet-400/40 hover:bg-violet-500/5 disabled:opacity-50"
              >
                <span>
                  <span className="block text-sm font-medium text-white">{ex.label}</span>
                  <span className="block text-xs text-slate-400">{ex.description}</span>
                </span>
                {busy === ex.label ? <span className="text-xs text-slate-400">Creating…</span> : <Badge tone="violet">Use</Badge>}
              </button>
            ))}
          </div>
        </Card>
      </div>
    </>
  );
}

// --- edit ------------------------------------------------------------------------------------

interface FormState {
  career_stage: CareerStage;
  headline: string;
  current_title: string;
  target_roles: string[];
  years_experience: string;
  education_level: EducationLevel | "";
  field_of_study: string;
  location: string;
  preferred_work_mode: WorkMode | "";
  desired_salary_min: string;
  salary_currency: string;
  summary: string;
}

function toForm(p: Profile): FormState {
  return {
    career_stage: p.career_stage,
    headline: p.headline ?? "",
    current_title: p.current_title ?? "",
    target_roles: p.target_roles,
    years_experience: String(p.years_experience),
    education_level: p.education_level ?? "",
    field_of_study: p.field_of_study ?? "",
    location: p.location ?? "",
    preferred_work_mode: p.preferred_work_mode ?? "",
    desired_salary_min: p.desired_salary_min === null ? "" : String(p.desired_salary_min),
    salary_currency: p.salary_currency ?? "",
    summary: p.summary ?? "",
  };
}

function validate(f: FormState): Partial<Record<keyof FormState, string>> {
  const errors: Partial<Record<keyof FormState, string>> = {};
  const years = Number(f.years_experience);
  if (f.years_experience.trim() === "" || Number.isNaN(years) || years < 0 || years > 60) {
    errors.years_experience = "Enter a number between 0 and 60.";
  }
  const hasSalary = f.desired_salary_min.trim() !== "";
  const hasCurrency = f.salary_currency.trim() !== "";
  if (hasSalary && (!/^\d+$/.test(f.desired_salary_min.trim()) || Number(f.desired_salary_min) <= 0)) {
    errors.desired_salary_min = "Enter a whole monthly amount.";
  }
  if (hasSalary !== hasCurrency) errors.salary_currency = "Set the amount and currency together.";
  if (hasCurrency && !/^[A-Za-z]{3}$/.test(f.salary_currency.trim())) errors.salary_currency = "Use a 3-letter code, e.g. PHP or USD.";
  return errors;
}

function toPayload(f: FormState): ProfileWrite {
  const text = (v: string) => v.trim() || null;
  return {
    career_stage: f.career_stage,
    headline: text(f.headline),
    current_title: text(f.current_title),
    target_roles: f.target_roles,
    years_experience: Number(f.years_experience),
    education_level: f.education_level || null,
    field_of_study: text(f.field_of_study),
    location: text(f.location),
    preferred_work_mode: f.preferred_work_mode || null,
    desired_salary_min: f.desired_salary_min.trim() ? Number(f.desired_salary_min) : null,
    salary_currency: f.salary_currency.trim() ? f.salary_currency.trim().toUpperCase() : null,
    summary: text(f.summary),
  };
}

function EditProfile({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const [form, setForm] = useState<FormState>(() => toForm(profile));
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ tone: "green" | "red"; text: string } | null>(null);
  const [touched, setTouched] = useState(false);
  const errors = validate(form);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  async function save(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (Object.keys(errors).length) return;
    setSaving(true);
    setMessage(null);
    try {
      const updated = await profileApi.update(toPayload(form));
      onChange(updated);
      setForm(toForm(updated));
      setMessage({ tone: "green", text: "Profile saved. Your matches now use the new details." });
    } catch (err) {
      setMessage({ tone: "red", text: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  const checklist = profileChecklist(profile);
  const pct = completeness(profile);

  return (
    <>
      <PageHeader
        title="Your profile"
        description="Everything here feeds your job matches and career recommendations. Missing details count as unknown, never as zero."
      />
      <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
        <div className="space-y-6">
          <form onSubmit={save} noValidate>
            <Card>
              <h2 className="font-semibold text-white">About you</h2>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <Field label="Career stage">
                  {(id) => (
                    <select id={id} className="input" value={form.career_stage} onChange={(e) => set("career_stage", e.target.value as CareerStage)}>
                      {Object.entries(CAREER_STAGES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  )}
                </Field>
                <Field label="Years of experience" error={touched ? errors.years_experience : undefined}>
                  {(id) => (
                    <input id={id} type="number" min={0} max={60} step={0.5} className="input" value={form.years_experience} onChange={(e) => set("years_experience", e.target.value)} />
                  )}
                </Field>
                <Field label="Headline">
                  {(id) => <input id={id} maxLength={200} className="input" placeholder="e.g. Aspiring backend developer" value={form.headline} onChange={(e) => set("headline", e.target.value)} />}
                </Field>
                <Field label="Current title" hint="Career shifters: your previous job title.">
                  {(id) => <input id={id} maxLength={200} className="input" value={form.current_title} onChange={(e) => set("current_title", e.target.value)} />}
                </Field>
                <div className="sm:col-span-2">
                  <Field label="Target roles" hint="Press Enter after each role (up to 10). Used for role relevance and career fit.">
                    {(id) => <TagInput id={id} value={form.target_roles} onChange={(v) => set("target_roles", v)} placeholder="e.g. Backend Developer" />}
                  </Field>
                </div>
              </div>

              <h2 className="mt-8 font-semibold text-white">Education</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <Field label="Highest education">
                  {(id) => (
                    <select id={id} className="input" value={form.education_level} onChange={(e) => set("education_level", e.target.value as EducationLevel | "")}>
                      <option value="">Not specified</option>
                      {Object.entries(EDUCATION).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  )}
                </Field>
                <Field label="Field of study">
                  {(id) => <input id={id} maxLength={200} className="input" placeholder="e.g. Computer Science, BSIT" value={form.field_of_study} onChange={(e) => set("field_of_study", e.target.value)} />}
                </Field>
              </div>

              <h2 className="mt-8 font-semibold text-white">Preferences</h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <Field label="Location">
                  {(id) => <input id={id} maxLength={200} className="input" placeholder="e.g. Manila, Philippines" value={form.location} onChange={(e) => set("location", e.target.value)} />}
                </Field>
                <Field label="Preferred work mode">
                  {(id) => (
                    <select id={id} className="input" value={form.preferred_work_mode} onChange={(e) => set("preferred_work_mode", e.target.value as WorkMode | "")}>
                      <option value="">No preference</option>
                      {Object.entries(WORK_MODES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                    </select>
                  )}
                </Field>
                <Field label="Desired monthly salary (minimum)" error={touched ? errors.desired_salary_min : undefined}>
                  {(id) => <input id={id} inputMode="numeric" className="input" placeholder="e.g. 40000" value={form.desired_salary_min} onChange={(e) => set("desired_salary_min", e.target.value)} />}
                </Field>
                <Field label="Currency" error={touched ? errors.salary_currency : undefined}>
                  {(id) => <input id={id} maxLength={3} className="input uppercase" placeholder="PHP" value={form.salary_currency} onChange={(e) => set("salary_currency", e.target.value)} />}
                </Field>
                <div className="sm:col-span-2">
                  <Field label="Summary">
                    {(id) => <textarea id={id} rows={4} maxLength={5000} className="input" value={form.summary} onChange={(e) => set("summary", e.target.value)} />}
                  </Field>
                </div>
              </div>

              {message && <Alert tone={message.tone} className="mt-5">{message.text}</Alert>}
              <div className="mt-5 flex justify-end">
                <Button type="submit" loading={saving}>Save profile</Button>
              </div>
            </Card>
          </form>

          <SkillsEditor profile={profile} onChange={onChange} />
        </div>

        <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
          <Card>
            <div className="flex items-baseline justify-between">
              <h2 className="font-semibold text-white">Profile completeness</h2>
              <span className="text-sm font-semibold text-electric-300">{pct}%</span>
            </div>
            <ProgressBar value={pct} className="mt-3" />
            <ul className="mt-4 space-y-2 text-sm">
              {checklist.map((item) => (
                <li key={item.label} className={`flex items-center gap-2 ${item.done ? "text-slate-300" : "text-slate-500"}`}>
                  <span className={`flex h-4 w-4 items-center justify-center rounded-full ${item.done ? "bg-emerald-500/20 text-emerald-300" : "border border-white/15"}`}>
                    {item.done && <CheckIcon className="h-3 w-3" />}
                  </span>
                  {item.label}
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <h2 className="text-sm font-semibold text-white">Have a resume?</h2>
            <p className="mt-1 text-xs text-slate-400">Extract skills and details, then choose what to apply.</p>
            <LinkButton to="/app/resume" variant="secondary" size="sm" className="mt-3">
              <FileIcon className="h-4 w-4" /> Upload resume
            </LinkButton>
          </Card>
        </aside>
      </div>
    </>
  );
}

function SkillsEditor({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const [level, setLevel] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const replaceSkills = (skills: ProfileSkill[]) => onChange({ ...profile, skills });
  const sorted = [...profile.skills].sort((a, b) => a.skill.name.localeCompare(b.skill.name));

  async function add(skill: Skill) {
    setError(null);
    setBusyId("new");
    try {
      const created = await profileApi.addSkill({ skill: skill.slug, proficiency: level });
      replaceSkills([...profile.skills, created]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  async function changeLevel(entry: ProfileSkill, proficiency: number) {
    setError(null);
    setBusyId(entry.id);
    try {
      const updated = await profileApi.updateSkill(entry.id, { proficiency });
      replaceSkills(profile.skills.map((s) => (s.id === entry.id ? updated : s)));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  async function remove(entry: ProfileSkill) {
    setError(null);
    setBusyId(entry.id);
    try {
      await profileApi.removeSkill(entry.id);
      replaceSkills(profile.skills.filter((s) => s.id !== entry.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Card>
      <div className="flex items-baseline justify-between">
        <h2 className="font-semibold text-white">Skills</h2>
        <span className="text-xs text-slate-500">{profile.skills.length} / 100</span>
      </div>
      <p className="mt-1 text-sm text-slate-400">
        Levels: 1 beginner · 2 elementary · 3 intermediate · 4 advanced · 5 expert. Matching compares them with
        what each job or career expects.
      </p>
      <div className="mt-4 flex flex-col gap-2 sm:flex-row">
        <div className="flex-1">
          <SkillPicker onPick={add} exclude={profile.skills.map((s) => s.skill.slug)} />
        </div>
        <select className="input sm:w-44" value={level} onChange={(e) => setLevel(Number(e.target.value))} aria-label="Level for new skill">
          {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} · {PROFICIENCY[n]}</option>)}
        </select>
      </div>
      {error && <Alert tone="red" className="mt-3">{error}</Alert>}
      {sorted.length === 0 ? (
        <p className="mt-6 rounded-lg border border-dashed border-white/10 p-6 text-center text-sm text-slate-500">
          No skills yet. Search above to add your first one.
        </p>
      ) : (
        <ul className="mt-4 divide-y divide-white/[0.05]">
          {sorted.map((entry) => (
            <li key={entry.id} className="flex items-center gap-3 py-2.5">
              <span className="flex-1 text-sm text-slate-200">{entry.skill.name}</span>
              <select
                className="input w-40 py-1.5"
                value={entry.proficiency}
                disabled={busyId === entry.id}
                onChange={(e) => changeLevel(entry, Number(e.target.value))}
                aria-label={`${entry.skill.name} level`}
              >
                {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} · {PROFICIENCY[n]}</option>)}
              </select>
              <button
                type="button"
                onClick={() => remove(entry)}
                disabled={busyId === entry.id}
                className="rounded-md p-2 text-slate-500 transition hover:bg-rose-500/10 hover:text-rose-300"
                aria-label={`Remove ${entry.skill.name}`}
              >
                <TrashIcon className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
