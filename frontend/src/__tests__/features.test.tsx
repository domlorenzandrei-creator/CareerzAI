import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import type {
  CareerRecommendationSummary,
  ExtractionReview,
  Profile,
  RecommendationSummary,
  Resume,
  ScoreComponent,
} from "../api/types";
import { ScoreBreakdown } from "../components/scoring";
import { CareerRecommendationCard } from "../pages/Careers";
import { RecommendationCard, RecommendationsPage } from "../pages/Recommendations";
import { ResumePage } from "../pages/Resume";
import { mockApi, renderApp, signIn } from "../test/utils";

const JOB = {
  id: "22222222-2222-2222-2222-222222222222",
  title: "Junior Backend Engineer",
  company_name: "Bluepeak Logistics Tech",
  category: "backend" as const,
  location: "Taguig, Philippines",
  work_mode: "hybrid" as const,
  employment_type: "full_time" as const,
  seniority: "entry" as const,
  min_years_experience: 0,
  salary_min: 35000,
  salary_max: 50000,
  salary_currency: "PHP",
  source: "sample" as const,
  is_sample: true,
  listing_notice: "Sample listing: not a real job opening.",
  created_at: "2026-12-01T00:00:00Z",
  description_snippet: "Build APIs.",
  required_skills: ["Python", "PostgreSQL"],
  nice_to_have_skills: ["Docker"],
};

const REC: RecommendationSummary = {
  job: JOB,
  eligibility: { status: "stretch", reasons: [{ code: "missing_required_skills", message: "Missing 1 of 2 required skills: PostgreSQL." }] },
  compatibility_score: 71.4,
  potential_score: 88,
  match_level: "good",
  summary: "Good match: 71/100 compatibility with this listing.",
  strengths: ["You have Python at the expected level."],
  skill_gaps: [{ skill: "postgresql", name: "PostgreSQL", required: true, kind: "missing", your_level: null, expected_level: 2 }],
  saved: false,
  feedback: null,
};

function page(items: RecommendationSummary[]) {
  return {
    items,
    total: items.length,
    limit: 10,
    offset: 0,
    evaluated: 62,
    ineligible: 10,
    dismissed: 0,
    scoring_version: "hybrid-v2",
    semantic: { status: "warming_up", model: "m", detail: "Model is loading." },
    disclaimer: "Scores are not a prediction or probability of being hired.",
    notice: "Sample listings are not real openings.",
  };
}

describe("job recommendations", () => {
  it("shows the same whole number in the ring, its label and the summary", () => {
    const summary = "Partial match: 47/100 compatibility with this listing.";
    render(
      <MemoryRouter>
        <RecommendationCard item={{ ...REC, compatibility_score: 46.5, summary }} onChange={() => {}} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("img", { name: "Compatibility 47 out of 100" })).toHaveTextContent("47");
    expect(screen.getByText(summary)).toBeInTheDocument();
  });

  it("shows score, eligibility, gaps and the sample label on each match", () => {
    render(
      <MemoryRouter>
        <RecommendationCard item={REC} onChange={() => {}} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("img", { name: "Compatibility 71 out of 100" })).toBeInTheDocument();
    expect(screen.getByText("Stretch")).toBeInTheDocument();
    expect(screen.getByText("Sample listing")).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL")).toBeInTheDocument();
    expect(screen.getByText(/88\/100/)).toBeInTheDocument();
  });

  it("hides a match marked not relevant, sending the chosen reason to the API", async () => {
    signIn();
    const calls = mockApi([
      { path: "/me", body: {} },
      { path: "/me/recommendations", body: page([REC]) },
      {
        method: "PUT",
        path: `/me/recommendations/${JOB.id}/feedback`,
        body: { verdict: "not_relevant", reason: "too_junior", updated_at: "2026-12-02T00:00:00Z" },
      },
    ]);
    renderApp(<RecommendationsPage />, { path: "/app/recommendations", route: "/app/recommendations" });
    expect(await screen.findByText("Junior Backend Engineer")).toBeInTheDocument();
    expect(screen.getByText(/not a prediction or probability/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Not relevant: hide it from my matches" }));
    await userEvent.selectOptions(screen.getByLabelText("Reason (optional)"), "too_junior");
    await userEvent.click(screen.getByRole("button", { name: "Hide this match" }));

    expect(await screen.findByText("No matches with these filters")).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.body).toEqual({ verdict: "not_relevant", reason: "too_junior" });
  });

  it("saves a match through the saved-jobs API", async () => {
    signIn();
    const calls = mockApi([
      { path: "/me", body: {} },
      { path: "/me/recommendations", body: page([REC]) },
      { method: "PUT", path: `/me/saved-jobs/${JOB.id}`, status: 201, body: { job: JOB, saved_at: "", available: true } },
    ]);
    renderApp(<RecommendationsPage />, { path: "/app/recommendations", route: "/app/recommendations" });
    await userEvent.click(await screen.findByRole("button", { name: "Save this job" }));
    expect(await screen.findByRole("button", { name: "Remove from saved jobs" })).toHaveAttribute("aria-pressed", "true");
    expect(calls.some((c) => c.method === "PUT" && c.url.endsWith(`/me/saved-jobs/${JOB.id}`))).toBe(true);
  });

  it("asks for a profile when the API says there is none", async () => {
    signIn();
    mockApi([
      { path: "/me", body: {} },
      { path: "/me/recommendations", status: 404, body: { detail: "Profile not found", code: "profile_not_found" } },
    ]);
    renderApp(<RecommendationsPage />, { path: "/app/recommendations", route: "/app/recommendations" });
    expect(await screen.findByText("Create your profile first")).toBeInTheDocument();
  });
});

describe("score breakdown", () => {
  it("lists components by contribution and marks unknown ones", () => {
    const components: ScoreComponent[] = [
      { name: "salary", label: "Salary", status: "unknown", score: null, weight: 0.04, effective_weight: 0, contribution: 0, reasons: ["No salary expectation set."] },
      { name: "skills", label: "Skill coverage", status: "scored", score: 0.5, weight: 0.26, effective_weight: 0.3, contribution: 15, reasons: ["You have 1 of 2 required skills."] },
    ];
    render(<ScoreBreakdown components={components} total={15} />);
    const rows = screen.getAllByRole("listitem").filter((li) => li.querySelector(".font-mono"));
    expect(within(rows[0]!).getByText("Skill coverage")).toBeInTheDocument();
    expect(within(rows[1]!).getByText("unknown")).toBeInTheDocument();
    expect(screen.getByText("15.0 / 100")).toBeInTheDocument();
    expect(screen.getByText(/never count as zero/)).toBeInTheDocument();
  });
});

describe("career paths", () => {
  const CAREER: CareerRecommendationSummary = {
    role: { slug: "machine-learning-engineer", name: "Machine Learning Engineer", category: "ai_ml", summary: "", entry_friendly: false, core_skills: [] },
    fit_score: 41,
    potential_score: 80,
    fit_level: "moderate",
    readiness: "early",
    core_skills_met: 1,
    core_skills_total: 6,
    summary: "Moderate fit (41/100) for Machine Learning Engineer.",
    strengths: [],
    matched_skills: [{ slug: "python", name: "Python" }],
    skill_gaps: [{ skill: "machine-learning", name: "Machine Learning", core: true, entry: true, kind: "missing", your_level: null, expected_level: 3, alternatives: [] }],
    stepping_stone: { slug: "data-scientist", name: "Data Scientist", fit_score: 58 },
  };

  it("shows fit, readiness, gaps and a stepping stone link", () => {
    render(
      <MemoryRouter>
        <CareerRecommendationCard item={CAREER} />
      </MemoryRouter>,
    );
    expect(screen.getByText("Moderate fit")).toBeInTheDocument();
    expect(screen.getByText("Early stage")).toBeInTheDocument();
    expect(screen.getByText("1 / 6")).toBeInTheDocument();
    expect(screen.getByText(/To learn: Machine Learning/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Data Scientist" })).toHaveAttribute("href", "/app/careers/data-scientist");
  });

  it("shows 'not enough data' instead of a zero score for an empty profile", () => {
    render(
      <MemoryRouter>
        <CareerRecommendationCard item={{ ...CAREER, fit_level: "unrated", fit_score: 0, stepping_stone: null }} />
      </MemoryRouter>,
    );
    expect(screen.getByText("Not enough data")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Not enough data" })).toHaveTextContent("–");
  });
});

describe("resume review", () => {
  const RESUME: Resume = {
    id: "r1",
    filename: "cv.pdf",
    format: "pdf",
    content_type: "application/pdf",
    size_bytes: 20480,
    page_count: 1,
    uploaded_at: "2026-12-02T00:00:00Z",
    extraction: { status: "succeeded", error_code: null, message: "Text extracted.", text_characters: 900 },
    applied_at: null,
  };
  const REVIEW: ExtractionReview = {
    status: "succeeded",
    notice: "Extracted information is an automatic suggestion.",
    suggestions: {
      parser_version: "resume-rules-v1",
      name: { value: "Ada Reyes", confidence: "medium" },
      contact: { emails: ["ada@example.com"], phones: [], links: [] },
      job_titles: ["Backend Developer"],
      skills: [
        { skill: "python", name: "Python", matched: "Python", confidence: "high" },
        { skill: "sql", name: "SQL", matched: "SQL", confidence: "high" },
      ],
      education: { level: "bachelor", field_of_study: "Computer Science", evidence: "BS Computer Science", in_progress: false, confidence: "medium" },
      years_experience: { value: 2, method: "date_ranges", confidence: "low" },
      summary: null,
      warnings: [],
      draft_apply_payload: {
        profile: { current_title: "Backend Developer", education_level: "bachelor", field_of_study: "Computer Science" },
        skills: [{ skill: "python" }, { skill: "sql" }],
      },
    },
  };
  const PROFILE = {
    id: "p1",
    career_stage: "fresh_graduate",
    current_title: null,
    education_level: null,
    field_of_study: null,
    years_experience: 0,
    summary: null,
    skills: [{ id: "s1", skill: { id: "k", name: "Python", slug: "python", category: null }, proficiency: 3 }],
  } as unknown as Profile;

  it("applies only the approved values, never contact details or existing skills", async () => {
    signIn();
    const calls = mockApi([
      { path: "/me", body: {} },
      { path: "/me/resume", body: RESUME },
      { path: "/me/profile", body: PROFILE },
      { path: "/me/resume/extraction", body: REVIEW },
      {
        method: "POST",
        path: "/me/resume/apply",
        body: { profile_created: false, applied_fields: ["current_title"], skills_added: ["sql"], skills_already_present: [], profile: PROFILE },
      },
    ]);
    renderApp(<ResumePage />, { path: "/app/resume", route: "/app/resume" });

    expect(await screen.findByText("Shown for your review only. These are never added to your profile.")).toBeInTheDocument();
    expect(screen.getByText("already in profile")).toBeInTheDocument();
    // Low-confidence years are not pre-selected; untick education too.
    expect(screen.getByRole("checkbox", { name: "Years of experience" })).not.toBeChecked();
    await userEvent.click(screen.getByRole("checkbox", { name: "Education" }));
    await userEvent.selectOptions(screen.getByLabelText("SQL level"), "2");
    expect(screen.getByText("2 changes will be applied to your profile.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Apply selected" }));
    expect(await screen.findByText("Applied to your profile")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.body).toEqual({
      profile: { current_title: "Backend Developer" },
      skills: [{ skill: "sql", proficiency: 2 }],
    });
    expect(JSON.stringify(post.body)).not.toContain("ada@example.com");
  });

  it("doesn't count or send values the profile already has (regression)", async () => {
    signIn();
    const same = {
      ...PROFILE,
      current_title: "Backend Developer",
      education_level: "bachelor",
      field_of_study: "Computer Science",
    } as Profile;
    const calls = mockApi([
      { path: "/me", body: {} },
      { path: "/me/resume", body: RESUME },
      { path: "/me/profile", body: same },
      { path: "/me/resume/extraction", body: REVIEW },
      {
        method: "POST",
        path: "/me/resume/apply",
        body: { profile_created: false, applied_fields: [], skills_added: ["sql"], skills_already_present: [], profile: same },
      },
    ]);
    renderApp(<ResumePage />, { path: "/app/resume", route: "/app/resume" });
    expect(await screen.findAllByText(/same as now, nothing changes/)).toHaveLength(2);
    expect(screen.getByText("1 change will be applied to your profile.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Apply selected" }));
    await screen.findByText("Applied to your profile");
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ skills: [{ skill: "sql", proficiency: 3 }] });
  });

  it("explains scanned PDFs instead of showing suggestions", async () => {
    signIn();
    mockApi([
      { path: "/me", body: {} },
      { path: "/me/resume", body: { ...RESUME, extraction: { ...RESUME.extraction, status: "no_text", message: "No selectable text was found (scanned or image-only document)." } } },
      { path: "/me/profile", status: 404, body: { detail: "Profile not found", code: "profile_not_found" } },
      { path: "/me/resume/extraction", body: { status: "no_text", notice: "", suggestions: null } },
    ]);
    renderApp(<ResumePage />, { path: "/app/resume", route: "/app/resume" });
    expect(await screen.findByText("No text found")).toBeInTheDocument();
    expect(screen.getAllByText(/scanned or image-only/).length).toBeGreaterThan(0);
  });

  it("rejects unsupported files before uploading", async () => {
    signIn();
    const calls = mockApi([
      { path: "/me", body: {} },
      { path: "/me/resume", status: 404, body: { detail: "No resume", code: "resume_not_found" } },
      { path: "/me/profile", body: PROFILE },
    ]);
    renderApp(<ResumePage />, { path: "/app/resume", route: "/app/resume" });
    const input = await screen.findByLabelText("Resume file");
    await userEvent.upload(input, new File(["x"], "cv.doc"), { applyAccept: false });
    expect(await screen.findByText(/Legacy \.doc files aren't supported/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });
});
