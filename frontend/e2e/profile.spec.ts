import { expect, test } from "@playwright/test";
import { register, uniqueEmail } from "./helpers";

test.beforeEach(async ({ page }) => {
  await register(page, uniqueEmail("profile"));
  await expect(page.getByRole("heading", { name: "Create your profile" })).toBeVisible();
});

test("create a profile and edit its details", async ({ page }) => {
  await page.getByLabel("Student").check();
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();

  await page.getByLabel("Headline").fill("Aspiring data analyst");
  await page.getByLabel("Target roles").fill("Data Analyst");
  await page.getByLabel("Target roles").press("Enter");
  await page.getByLabel("Highest education").selectOption("bachelor");
  await page.getByLabel("Field of study").fill("Statistics");
  await page.getByLabel("Location").fill("Quezon City, Philippines");
  await page.getByLabel("Preferred work mode").selectOption("remote");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText(/Profile saved/)).toBeVisible();

  await page.reload();
  await expect(page.getByLabel("Headline")).toHaveValue("Aspiring data analyst");
  await expect(page.getByRole("button", { name: "Remove Data Analyst" })).toBeVisible();
  await expect(page.getByLabel("Career stage")).toHaveValue("student");
});

test("form validation catches mistakes before saving", async ({ page }) => {
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  await page.getByLabel("Desired monthly salary (minimum)").fill("40000");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Set the amount and currency together.")).toBeVisible();
  await expect(page.getByText(/Profile saved/)).toHaveCount(0);

  await page.getByLabel("Currency").fill("PHP");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText(/Profile saved/)).toBeVisible();
});

test("manage skills and proficiency levels", async ({ page }) => {
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByText("No skills yet.")).toBeVisible();

  // Aliases work: "postgres" finds PostgreSQL.
  await page.getByLabel("Level for new skill").selectOption("4");
  await page.getByLabel("Search skills").fill("postgres");
  await page.getByRole("option", { name: /PostgreSQL/ }).click();
  await expect(page.getByLabel("PostgreSQL level")).toHaveValue("4");

  await page.getByLabel("Search skills").fill("pyth");
  await page.getByRole("option", { name: /Python/ }).click();
  await page.getByLabel("Python level").selectOption("2");
  await page.reload();
  await expect(page.getByLabel("Python level")).toHaveValue("2");

  // A skill already in the profile isn't offered again.
  await page.getByLabel("Search skills").fill("python");
  await expect(page.getByRole("option", { name: /^Python/ })).toHaveCount(0);

  await page.getByRole("button", { name: "Remove PostgreSQL" }).click();
  await expect(page.getByLabel("PostgreSQL level")).toHaveCount(0);
  await page.reload();
  await expect(page.getByLabel("PostgreSQL level")).toHaveCount(0);
});
