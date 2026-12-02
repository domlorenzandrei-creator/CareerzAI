// One function per backend operation. Paths and shapes mirror the FastAPI routes.

import { download, request, upload } from "./client";
import type {
  CareerRecommendationDetail,
  CareerRecommendationPage,
  CareerRole,
  CareerRoleSummary,
  ExtractionReview,
  Feedback,
  FeedbackReason,
  FeedbackVerdict,
  GuestSessionResponse,
  JobCategory,
  JobDetail,
  JobFilters,
  JobSummary,
  Page,
  Profile,
  ProfileSkill,
  ProfileSkillCreate,
  ProfileWrite,
  RecommendationDetail,
  RecommendationFilters,
  RecommendationPage,
  Resume,
  ResumeApplyRequest,
  ResumeApplyResult,
  ResumeUploadResponse,
  SavedJob,
  Skill,
  TokenResponse,
  User,
} from "./types";

export const authApi = {
  register: (email: string, password: string) =>
    request<User>("POST", "/auth/register", { body: { email, password }, auth: false }),
  login: (email: string, password: string) =>
    request<TokenResponse>("POST", "/auth/login", { body: { email, password }, auth: false }),
  guest: () => request<GuestSessionResponse>("POST", "/auth/guest", { auth: false }),
  convertGuest: (email: string, password: string) =>
    request<GuestSessionResponse>("POST", "/auth/guest/convert", { body: { email, password } }),
  me: () => request<User>("GET", "/me"),
  deleteAccount: () => request<void>("DELETE", "/me"),
};

export const profileApi = {
  get: () => request<Profile>("GET", "/me/profile"),
  create: (data: ProfileWrite) => request<Profile>("POST", "/me/profile", { body: data }),
  update: (data: ProfileWrite) => request<Profile>("PATCH", "/me/profile", { body: data }),
  addSkill: (data: ProfileSkillCreate) =>
    request<ProfileSkill>("POST", "/me/profile/skills", { body: data }),
  updateSkill: (id: string, data: { proficiency?: number; years_used?: number | null }) =>
    request<ProfileSkill>("PATCH", `/me/profile/skills/${id}`, { body: data }),
  removeSkill: (id: string) => request<void>("DELETE", `/me/profile/skills/${id}`),
};

export const skillsApi = {
  search: (q: string, limit = 8) =>
    request<Skill[]>("GET", "/skills", { query: { q, limit }, auth: false }),
};

export const jobsApi = {
  list: (filters: JobFilters) =>
    request<Page<JobSummary>>("GET", "/jobs", { query: { ...filters }, auth: false }),
  get: (id: string) => request<JobDetail>("GET", `/jobs/${id}`, { auth: false }),
};

export const recommendationsApi = {
  list: (filters: RecommendationFilters) =>
    request<RecommendationPage>("GET", "/me/recommendations", { query: { ...filters } }),
  get: (jobId: string) => request<RecommendationDetail>("GET", `/me/recommendations/${jobId}`),
  setFeedback: (jobId: string, verdict: FeedbackVerdict, reason?: FeedbackReason | null) =>
    request<Feedback>("PUT", `/me/recommendations/${jobId}/feedback`, {
      body: reason ? { verdict, reason } : { verdict },
    }),
  clearFeedback: (jobId: string) =>
    request<void>("DELETE", `/me/recommendations/${jobId}/feedback`),
};

export const savedJobsApi = {
  list: (limit = 50, offset = 0) =>
    request<Page<SavedJob>>("GET", "/me/saved-jobs", { query: { limit, offset } }),
  save: (jobId: string) => request<SavedJob>("PUT", `/me/saved-jobs/${jobId}`),
  remove: (jobId: string) => request<void>("DELETE", `/me/saved-jobs/${jobId}`),
};

export const careersApi = {
  roles: (params: { q?: string; category?: JobCategory[]; limit?: number } = {}) =>
    request<Page<CareerRoleSummary>>("GET", "/career-roles", {
      query: { limit: 100, ...params },
      auth: false,
    }),
  role: (slug: string) => request<CareerRole>("GET", `/career-roles/${slug}`, { auth: false }),
  recommendations: (params: { limit?: number; offset?: number; category?: JobCategory[] } = {}) =>
    request<CareerRecommendationPage>("GET", "/me/career-recommendations", { query: params }),
  recommendation: (slug: string) =>
    request<CareerRecommendationDetail>("GET", `/me/career-recommendations/${slug}`),
};

export const resumeApi = {
  get: () => request<Resume>("GET", "/me/resume"),
  extraction: () => request<ExtractionReview>("GET", "/me/resume/extraction"),
  upload: (file: File, onProgress?: (fraction: number) => void) => {
    const form = new FormData();
    form.append("file", file);
    return upload<ResumeUploadResponse>("PUT", "/me/resume", form, onProgress);
  },
  apply: (data: ResumeApplyRequest) =>
    request<ResumeApplyResult>("POST", "/me/resume/apply", { body: data }),
  remove: () => request<void>("DELETE", "/me/resume"),
  download: (format: "pdf" | "docx") => download("/me/resume/file", `resume.${format}`),
};
