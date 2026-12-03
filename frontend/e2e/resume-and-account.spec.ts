import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import {
  EXTERNAL_TARGET,
  FIXTURES,
  PASSWORD,
  login,
  navLink,
  register,
  sessionToken,
  storedResumeFiles,
  uniqueEmail,
} from "./helpers";

const fixture = (name: string) => path.join(FIXTURES, name);

test("resume upload, review and selective apply", async ({ page }) => {
  await register(page, uniqueEmail("resume"));
  await page.getByRole("button", { name: "Create profile" }).click();
  await navLink(page, "Resume").click();

  // Unsupported and scanned files are handled gracefully.
  await page.getByLabel("Resume file").setInputFiles(fixture("notes.txt"));
  await expect(page.getByText("Only PDF and DOCX files are supported.")).toBeVisible();
  await page.getByLabel("Resume file").setInputFiles(fixture("scanned-resume.pdf"));
  await expect(page.getByText("No text found")).toBeVisible();

  // Replace with a text-based resume and review the suggestions.
  await page.getByLabel("Replacement resume file").setInputFiles(fixture("sample-resume.pdf"));
  await expect(page.getByText("Review before applying")).toBeVisible();
  await expect(page.getByText("alex.sample@example.com")).toBeVisible();
  await expect(page.getByText("Shown for your review only. These are never added to your profile.")).toBeVisible();

  await page.getByRole("checkbox", { name: "Education" }).uncheck();
  await page.getByLabel("Docker level").selectOption("2");
  await page.getByRole("button", { name: "Apply selected" }).click();
  await expect(page.getByText("Applied to your profile")).toBeVisible();

  await navLink(page, "Profile").click();
  await expect(page.getByLabel("Current title")).toHaveValue("Backend Developer Intern");
  await expect(page.getByLabel("Docker level")).toHaveValue("2");
  await expect(page.getByLabel("Highest education")).toHaveValue(""); // unticked → unchanged
  await expect(page.getByText("alex.sample@example.com")).toHaveCount(0);

  // Download and delete.
  await navLink(page, "Resume").click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download" }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe("resume.pdf");
  expect(fs.readFileSync(await file.path()).subarray(0, 5).toString()).toBe("%PDF-");

  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("button", { name: "Delete resume" }).click();
  await expect(page.getByRole("button", { name: "Choose a file" })).toBeVisible();
});

test("deleting the account removes the data and the stored resume file", async ({ page }) => {
  const email = uniqueEmail("delete");
  await register(page, email);
  await page.getByRole("button", { name: "Create profile" }).click();
  await navLink(page, "Resume").click();
  const before = storedResumeFiles().length;
  await page.getByLabel("Resume file").setInputFiles(fixture("sample-resume.pdf"));
  await expect(page.getByText("Review before applying")).toBeVisible();
  if (!EXTERNAL_TARGET) expect(storedResumeFiles().length).toBe(before + 1);

  await navLink(page, "Browse jobs").click();
  await page.locator("article").first().getByRole("button", { name: "Save this job" }).click();
  await expect(page.locator("article").first().getByRole("button", { name: "Remove from saved jobs" })).toBeVisible();
  const token = await sessionToken(page);

  await navLink(page, "Account").click();
  await page.getByRole("button", { name: "Delete everything" }).click();
  await page.getByRole("button", { name: "Yes, delete everything" }).click();
  await expect(page.getByText("Your account and all its data were deleted.")).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);

  const api = await page.request.get("/api/v1/me/saved-jobs", { headers: { Authorization: `Bearer ${token}` } });
  expect(api.status()).toBe(401);
  if (!EXTERNAL_TARGET) expect(storedResumeFiles().length).toBe(before); // file removed
  await login(page, email, PASSWORD);
  await expect(page.getByText("That email and password don't match an account.")).toBeVisible();
});
