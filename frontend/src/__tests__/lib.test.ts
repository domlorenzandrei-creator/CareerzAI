import { describe, expect, it } from "vitest";
import type { Profile } from "../api/types";
import { loadSession, saveSession } from "../auth/storage";
import { completeness, profileChecklist, salary, wholeScore } from "../lib/format";
import { checkFile } from "../pages/Resume";

const file = (name: string, size: number) => new File([new Uint8Array(size)], name);

describe("whole-number scores", () => {
  // Published (one-decimal) score → number shown. The backend's summaries use the same table:
  // backend/tests/unit/test_scores.py. Change both together.
  it.each([
    [0, 0],
    [0.4, 0],
    [0.5, 1],
    [46.4, 46],
    [46.5, 47],
    [46.6, 47],
    [47.5, 48],
    [74.5, 75],
    [99.4, 99],
    [99.5, 100],
    [100, 100],
  ])("shows %s as %s", (score, shown) => {
    expect(wholeScore(score)).toBe(shown);
  });
});

describe("resume file checks", () => {
  it("accepts PDF and DOCX within the limit", () => {
    expect(checkFile(file("cv.pdf", 1000))).toBeNull();
    expect(checkFile(file("CV.DOCX", 1000))).toBeNull();
  });

  it("rejects other types, legacy .doc, empty and oversized files", () => {
    expect(checkFile(file("cv.png", 10))).toMatch(/Only PDF and DOCX/);
    expect(checkFile(file("cv.doc", 10))).toMatch(/Legacy \.doc/);
    expect(checkFile(file("cv.pdf", 0))).toMatch(/empty/);
    expect(checkFile(file("cv.pdf", 5 * 1024 * 1024 + 1))).toMatch(/limit is 5 MB/);
  });
});

describe("session storage", () => {
  it("drops expired or corrupt sessions", () => {
    saveSession({ token: "t", expiresAt: new Date(Date.now() - 1000).toISOString(), user: null });
    expect(loadSession()).toBeNull();
    localStorage.setItem("careermatch.session", "{not json");
    expect(loadSession()).toBeNull();
    saveSession({ token: "t", expiresAt: new Date(Date.now() + 60_000).toISOString(), user: null });
    expect(loadSession()?.token).toBe("t");
  });
});

describe("formatting", () => {
  it("formats monthly salary ranges and missing salaries", () => {
    expect(salary(35000, 50000, "PHP")).toBe("PHP 35,000–50,000 / month");
    expect(salary(null, null, null)).toBe("Salary not listed");
  });

  it("computes profile completeness from what is filled in", () => {
    const profile = {
      career_stage: "student",
      skills: [],
      target_roles: ["Data Analyst"],
      education_level: null,
      field_of_study: null,
      current_title: null,
      headline: null,
      location: null,
      preferred_work_mode: null,
      summary: null,
    } as unknown as Profile;
    const done = profileChecklist(profile).filter((i) => i.done).map((i) => i.label);
    expect(done).toEqual(["Career stage", "Target roles"]);
    expect(completeness(profile)).toBe(29);
  });
});
