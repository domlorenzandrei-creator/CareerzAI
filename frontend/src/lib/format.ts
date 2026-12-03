import type {
  CareerStage,
  EducationLevel,
  EmploymentType,
  FeedbackReason,
  FitLevel,
  JobCategory,
  Profile,
  Readiness,
  Seniority,
  WorkMode,
} from "../api/types";

export const CAREER_STAGES: Record<CareerStage, string> = {
  student: "Student",
  fresh_graduate: "Fresh graduate",
  career_shifter: "Career shifter",
  experienced: "Experienced professional",
};

export const CATEGORIES: Record<JobCategory, string> = {
  backend: "Backend",
  frontend: "Frontend",
  fullstack: "Full-stack",
  data: "Data",
  ai_ml: "AI / ML",
  cybersecurity: "Cybersecurity",
  cloud_devops: "Cloud / DevOps",
  it_support: "IT support",
  other: "Other",
};

export const WORK_MODES: Record<WorkMode, string> = {
  onsite: "On-site",
  hybrid: "Hybrid",
  remote: "Remote",
};

export const EMPLOYMENT_TYPES: Record<EmploymentType, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  internship: "Internship",
};

export const SENIORITY: Record<Seniority, string> = {
  intern: "Intern",
  entry: "Entry level",
  mid: "Mid level",
  senior: "Senior",
  lead: "Lead",
};

export const EDUCATION: Record<EducationLevel, string> = {
  high_school: "High school",
  vocational: "Vocational",
  associate: "Associate degree",
  bachelor: "Bachelor's degree",
  master: "Master's degree",
  doctorate: "Doctorate",
};

export const PROFICIENCY = ["", "Beginner", "Elementary", "Intermediate", "Advanced", "Expert"];

export const FIT_LEVELS: Record<FitLevel, string> = {
  strong: "Strong fit",
  good: "Good fit",
  moderate: "Moderate fit",
  low: "Low fit",
  unrated: "Not enough data",
};

export const READINESS: Record<Readiness, { label: string; hint: string }> = {
  ready_now: { label: "Ready now", hint: "You meet most core skills at entry level" },
  building: { label: "Building", hint: "Some core skills still to develop" },
  early: { label: "Early stage", hint: "Start with the foundation skills" },
};

export const FEEDBACK_REASONS: Record<FeedbackReason, string> = {
  wrong_field: "Wrong field for me",
  too_senior: "Too senior",
  too_junior: "Too junior",
  location: "Location doesn't work",
  salary: "Salary doesn't fit",
  skills_mismatch: "Skills don't match",
  other: "Other reason",
};

export function salary(min: number | null, max: number | null, currency: string | null): string {
  if (!currency || (min === null && max === null)) return "Salary not listed";
  const fmt = (n: number) => new Intl.NumberFormat("en", { maximumFractionDigits: 0 }).format(n);
  if (min !== null && max !== null) return `${currency} ${fmt(min)}–${fmt(max)} / month`;
  return `${currency} ${fmt((min ?? max) as number)}${min !== null ? "+" : ""} / month`;
}

export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function fileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/**
 * A 0-100 score as a whole number, halves up (46.5 → 47). Use it wherever a score is shown without
 * decimals. Backend summaries follow the same rule (backend/app/shared/scores.py).
 */
export function wholeScore(score: number): number {
  return Math.round(score);
}

export interface CompletenessItem {
  label: string;
  done: boolean;
}

/** What's filled in, for the profile checklist. Mirrors the inputs the engines use. */
export function profileChecklist(profile: Profile): CompletenessItem[] {
  return [
    { label: "Career stage", done: true },
    { label: "At least 3 skills", done: profile.skills.length >= 3 },
    { label: "Target roles", done: profile.target_roles.length > 0 },
    { label: "Education and field of study", done: !!profile.education_level && !!profile.field_of_study },
    { label: "Current title or headline", done: !!profile.current_title || !!profile.headline },
    { label: "Location and work mode", done: !!profile.location && !!profile.preferred_work_mode },
    { label: "Summary", done: !!profile.summary },
  ];
}

export function completeness(profile: Profile): number {
  const items = profileChecklist(profile);
  return Math.round((items.filter((i) => i.done).length / items.length) * 100);
}
