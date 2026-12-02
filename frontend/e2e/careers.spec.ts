import { expect, test } from "@playwright/test";
import { createExampleProfile, navLink, register, startGuest, uniqueEmail } from "./helpers";

test("career paths are ranked and explained for the profile", async ({ page }) => {
  await startGuest(page);
  await createExampleProfile(page);
  await navLink(page, "Career paths").click();
  await expect(page.locator("article h3").first()).toHaveText("Backend Developer");
  await expect(page.getByText(/not a prediction or probability of being hired/)).toBeVisible();

  await page.getByRole("link", { name: "Machine Learning Engineer" }).first().click();
  await expect(page.getByRole("heading", { name: "Your learning plan" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "How your fit was calculated" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Next steps" })).toBeVisible();
  await expect(page.getByText(/usually reached after experience in a related role/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Related careers" })).toBeVisible();
});

test("any mainstream backend language counts for Backend Developer", async ({ page }) => {
  await register(page, uniqueEmail("java"));
  await page.getByRole("button", { name: "Create profile" }).click();
  for (const [query, option] of [
    ["java", /^Java/],
    ["sql", /^SQL/],
    ["rest", /REST APIs/],
    ["git", /^Git/],
    ["mysql", /MySQL/],
  ] as const) {
    await page.getByLabel("Search skills").fill(query);
    await page.getByRole("option", { name: option }).first().click();
  }
  await page.goto("/app/careers/backend-developer");
  await expect(page.getByText("You meet most core skills at the typical entry level.")).toBeVisible();
  await expect(page.getByText(/or Java, C#, Go/).first()).toBeVisible();
});

test("without a profile, the public career catalogue is shown", async ({ page }) => {
  await startGuest(page);
  await navLink(page, "Career paths").click();
  await expect(page.getByText("Personal career fit needs a profile")).toBeVisible();
  await page.getByRole("link", { name: /Cybersecurity Analyst/ }).click();
  await expect(page.getByRole("heading", { name: "Cybersecurity Analyst" })).toBeVisible();
  await expect(page.getByText("CompTIA Security+")).toBeVisible();
});
