// Types matching the backend's OpenAPI schema (/openapi.json). Keep in sync with
// backend/app/modules/*/schemas.py when the API changes.

export type CareerStage = "student" | "fresh_graduate" | "career_shifter" | "experienced";
export type WorkMode = "onsite" | "hybrid" | "remote";
export type EmploymentType = "full_time" | "part_time" | "contract" | "internship";
export type Seniority = "intern" | "entry" | "mid" | "senior" | "lead";
export type JobCategory =
  | "backend"
  | "frontend"
  | "fullstack"
  | "data"
  | "ai_ml"
  | "cybersecurity"
  | "cloud_devops"
  | "it_support"
  | "other";
export type EducationLevel =
  | "high_school"
  | "vocational"
  | "associate"
  | "bachelor"
  | "master"
  | "doctorate";

// --- auth / users ---------------------------------------------------------------------------

export interface User {
  id: string;
  email: string | null;
  is_guest: boolean;
  expires_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
}

export interface GuestSessionResponse extends TokenResponse {
  user: User;
}

// --- skills / profile -----------------------------------------------------------------------

export interface Skill {
  id: string;
  name: string;
  slug: string;
  category: string | null;
}

export interface ProfileSkill {
  id: string;
  skill: Skill;
  proficiency: number;
  proficiency_label: string;
  years_used: number | null;
  created_at: string;
  updated_at: string;
}

export interface Profile {
  id: string;
  career_stage: CareerStage;
  headline: string | null;
  summary: string | null;
  current_title: string | null;
  target_roles: string[];
  years_experience: number;
  education_level: EducationLevel | null;
  field_of_study: string | null;
  location: string | null;
  preferred_work_mode: WorkMode | null;
  desired_salary_min: number | null;
  salary_currency: string | null;
  skills: ProfileSkill[];
  created_at: string;
  updated_at: string;
}

export type ProfileWrite = Partial<Omit<Profile, "id" | "skills" | "created_at" | "updated_at">>;

export interface ProfileSkillCreate {
  skill: string;
  proficiency?: number;
  years_used?: number | null;
}

// --- jobs -----------------------------------------------------------------------------------

interface JobBase {
  id: string;
  title: string;
  company_name: string;
  category: JobCategory;
  location: string | null;
  work_mode: WorkMode;
  employment_type: EmploymentType;
  seniority: Seniority;
  min_years_experience: number;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string | null;
  source: "sample" | "external";
  is_sample: boolean;
  listing_notice: string;
  created_at: string;
}

export interface JobSummary extends JobBase {
  description_snippet: string;
  required_skills: string[];
  nice_to_have_skills: string[];
}

export interface JobSkill {
  skill: Skill;
  min_proficiency: number | null;
}

export interface JobDetail extends JobBase {
  description: string;
  min_education_level: EducationLevel | null;
  external_url: string | null;
  required_skills: JobSkill[];
  nice_to_have_skills: JobSkill[];
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  notice?: string | null;
}

export type JobSort = "relevance" | "newest" | "oldest" | "salary_high" | "salary_low" | "title";

export interface JobFilters {
  q?: string;
  category?: JobCategory[];
  work_mode?: WorkMode[];
  employment_type?: EmploymentType[];
  seniority?: Seniority[];
  skills?: string[];
  location?: string;
  max_years_experience?: number;
  sort?: JobSort;
  limit?: number;
  offset?: number;
}

// --- job recommendations --------------------------------------------------------------------

export type Eligibility = "eligible" | "stretch" | "ineligible";
export type MatchLevel = "strong" | "good" | "partial" | "low";
export type FeedbackVerdict = "relevant" | "not_relevant";
export type FeedbackReason =
  | "wrong_field"
  | "too_senior"
  | "too_junior"
  | "location"
  | "salary"
  | "skills_mismatch"
  | "other";

export interface Feedback {
  verdict: FeedbackVerdict;
  reason: FeedbackReason | null;
  updated_at: string;
}

export interface SkillGap {
  skill: string;
  name: string;
  required: boolean;
  kind: "missing" | "below_level";
  your_level: number | null;
  expected_level: number | null;
}

export interface SemanticStatus {
  status: "available" | "warming_up" | "unavailable" | "disabled" | "no_profile_text";
  model: string | null;
  detail: string;
}

interface EvaluationFields {
  eligibility: { status: Eligibility; reasons: { code: string; message: string }[] };
  compatibility_score: number;
  potential_score: number;
  match_level: MatchLevel;
  summary: string;
  strengths: string[];
  skill_gaps: SkillGap[];
  saved: boolean;
  feedback: Feedback | null;
}

export interface RecommendationSummary extends EvaluationFields {
  job: JobSummary;
}

export interface ScoreComponent {
  name: string;
  label: string;
  status: "scored" | "unknown";
  score: number | null;
  weight: number;
  effective_weight: number;
  contribution: number;
  reasons: string[];
}

export interface RecommendationDetail extends EvaluationFields {
  job: JobDetail;
  data_completeness: number;
  components: ScoreComponent[];
  suggestions: string[];
  scoring_version: string;
  semantic: SemanticStatus;
  disclaimer: string;
}

export interface RecommendationPage {
  items: RecommendationSummary[];
  total: number;
  limit: number;
  offset: number;
  evaluated: number;
  ineligible: number;
  dismissed: number;
  scoring_version: string;
  semantic: SemanticStatus;
  disclaimer: string;
  notice: string | null;
}

export interface RecommendationFilters {
  limit?: number;
  offset?: number;
  include_ineligible?: boolean;
  include_dismissed?: boolean;
  min_score?: number;
  category?: JobCategory[];
  work_mode?: WorkMode[];
}

// --- saved jobs -----------------------------------------------------------------------------

export interface SavedJob {
  job: JobSummary;
  saved_at: string;
  available: boolean;
}

// --- career paths ---------------------------------------------------------------------------

export interface SkillRef {
  slug: string;
  name: string;
}

export interface CareerRoleSummary {
  slug: string;
  name: string;
  category: JobCategory;
  summary: string;
  entry_friendly: boolean;
  core_skills: (SkillRef & { level: number; alternatives: SkillRef[] })[];
}

export interface CareerRole extends CareerRoleSummary {
  also_known_as: string[];
  responsibilities: string[];
  recommended_skills: SkillRef[];
  entry_skills: SkillRef[];
  transferable_skills: SkillRef[];
  related_roles: SkillRef[];
  stepping_stones: SkillRef[];
  entry_pathways: string[];
  learning_steps: { title: string; detail: string; skills: SkillRef[] }[];
  certifications: string[];
  learning_topics: string[];
}

export type FitLevel = "strong" | "good" | "moderate" | "low" | "unrated";
export type Readiness = "ready_now" | "building" | "early";

export interface CareerSkillGap {
  skill: string;
  name: string;
  core: boolean;
  entry: boolean;
  kind: "missing" | "below_level";
  your_level: number | null;
  expected_level: number | null;
  /** Learning any one of these closes the gap too. */
  alternatives: SkillRef[];
}

interface CareerFitFields {
  fit_score: number;
  potential_score: number;
  fit_level: FitLevel;
  readiness: Readiness;
  core_skills_met: number;
  core_skills_total: number;
  summary: string;
  strengths: string[];
  matched_skills: SkillRef[];
  skill_gaps: CareerSkillGap[];
  stepping_stone: { slug: string; name: string; fit_score: number } | null;
}

export interface CareerRecommendationSummary extends CareerFitFields {
  role: CareerRoleSummary;
}

export interface CareerRecommendationDetail extends CareerFitFields {
  role: CareerRole;
  data_completeness: number;
  components: ScoreComponent[];
  learning_plan: {
    title: string;
    detail: string;
    skills: SkillRef[];
    have: string[];
    completed: boolean;
  }[];
  next_steps: string[];
  semantic: SemanticStatus;
  scoring_version: string;
  disclaimer: string;
}

export interface CareerRecommendationPage {
  items: CareerRecommendationSummary[];
  total: number;
  limit: number;
  offset: number;
  evaluated: number;
  data_completeness: number;
  semantic: SemanticStatus;
  scoring_version: string;
  disclaimer: string;
}

// --- resume ---------------------------------------------------------------------------------

export type ExtractionStatus = "succeeded" | "no_text" | "failed";
export type Confidence = "high" | "medium" | "low";

export interface Resume {
  id: string;
  filename: string;
  format: "pdf" | "docx";
  content_type: string;
  size_bytes: number;
  page_count: number | null;
  uploaded_at: string;
  extraction: {
    status: ExtractionStatus;
    error_code: string | null;
    message: string;
    text_characters: number;
  };
  applied_at: string | null;
}

export interface ResumeSuggestions {
  parser_version: string;
  name: { value: string; confidence: Confidence } | null;
  contact: { emails: string[]; phones: string[]; links: string[] };
  job_titles: string[];
  skills: { skill: string; name: string; matched: string; confidence: Confidence }[];
  education: {
    level: EducationLevel;
    field_of_study: string | null;
    evidence: string;
    in_progress: boolean;
    confidence: Confidence;
  } | null;
  years_experience: {
    value: number;
    method: "stated" | "date_ranges";
    confidence: Confidence;
  } | null;
  summary: { value: string; confidence: Confidence } | null;
  warnings: string[];
  draft_apply_payload: {
    profile: ProfileWrite;
    skills: { skill: string }[];
  };
}

export interface ExtractionReview {
  status: ExtractionStatus;
  notice: string;
  suggestions: ResumeSuggestions | null;
}

export interface ResumeUploadResponse {
  replaced: boolean;
  resume: Resume;
  review: ExtractionReview;
}

export interface ResumeApplyRequest {
  career_stage?: CareerStage;
  profile?: ProfileWrite;
  skills?: ProfileSkillCreate[];
}

export interface ResumeApplyResult {
  profile_created: boolean;
  applied_fields: string[];
  skills_added: string[];
  skills_already_present: string[];
  profile: Profile;
}
