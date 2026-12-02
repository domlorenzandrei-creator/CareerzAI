import { expect, test } from "@playwright/test";
import { createExampleProfile, navLink, startGuest } from "./helpers";

test.beforeEach(async ({ page }) => {
  await startGuest(page);
  await createExampleProfile(page);
});

test("browse, search and filter the catalogue", async ({ page }) => {
  await navLink(page, "Browse jobs").click();
  await expect(page.getByText(/^62 listings$/)).toBeVisible();
  await expect(page.getByText(/synthetic demo data|not a real job opening/).first()).toBeVisible();

  await page.getByLabel("Search jobs").fill("python");
  await page.getByRole("button", { name: "Search" }).click();
  await page.getByRole("button", { name: "Backend", exact: true }).click();
  await page.getByRole("button", { name: "Entry level", exact: true }).click();
  await expect(page).toHaveURL(/q=python/);
  await expect(page).toHaveURL(/category=backend/);
  await expect(page).toHaveURL(/seniority=entry/);
  const titles = await page.locator("article h3").allInnerTexts();
  expect(titles.length).toBeGreaterThan(0);
  for (const badge of await page.locator("article").getByText("Entry level").all()) {
    await expect(badge).toBeVisible();
  }

  await page.locator("article h3 a").first().click();
  await expect(page.getByRole("link", { name: /My match/ })).toBeVisible();
  await expect(page.getByText(/not a real job opening/).first()).toBeVisible();

  // Back returns to the same filtered list (filters live in the URL).
  await page.getByRole("button", { name: "Back" }).click();
  await expect(page).toHaveURL(/category=backend/);
  await page.getByRole("button", { name: "Clear all filters" }).click();
  await expect(page.getByText(/^62 listings$/)).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("11–20 of 62")).toBeVisible();
});

test("save and unsave jobs", async ({ page }) => {
  await navLink(page, "Browse jobs").click();
  const first = page.locator("article").first();
  const title = await first.locator("h3").innerText();
  await first.getByRole("button", { name: "Save this job" }).click();
  await expect(first.getByRole("button", { name: "Remove from saved jobs" })).toBeVisible();

  await navLink(page, "Saved jobs").click();
  await expect(page.getByText("1 saved")).toBeVisible();
  await expect(page.locator("article h3")).toHaveText([title]);

  await page.getByRole("button", { name: "Remove from saved jobs" }).click();
  await expect(page.getByRole("heading", { name: "No saved jobs yet" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "No saved jobs yet" })).toBeVisible();
});

test("job recommendations explain every score", async ({ page }) => {
  await navLink(page, "Job matches").click();
  await expect(page.getByText(/not a prediction or probability of being hired/)).toBeVisible();
  const cards = page.locator("article");
  await expect(cards.first()).toBeVisible();
  await expect(cards.first().getByText(/Eligible|Stretch/).first()).toBeVisible();

  await cards.first().getByRole("link", { name: "Full breakdown" }).click();
  await expect(page.getByRole("heading", { name: "Score breakdown" })).toBeVisible();
  const total = await page.getByText(/^\d+\.\d \/ 100$/).innerText();
  const points = await page.locator("li span.font-mono.text-sm").allInnerTexts();
  const sum = points.reduce((acc, p) => acc + Number(p.replace("+", "")), 0);
  expect(Math.abs(sum - Number(total.split(" ")[0]))).toBeLessThan(0.3);
  await expect(page.getByRole("heading", { name: "Skill gaps" })).toBeVisible();
});

test("feedback hides a match and can be undone; saving works from a match", async ({ page }) => {
  await navLink(page, "Job matches").click();
  const cards = page.locator("article");
  await expect(cards.first()).toBeVisible();

  await cards.first().getByRole("button", { name: "Save this job" }).click();
  await expect(cards.first().getByRole("button", { name: "Remove from saved jobs" })).toBeVisible();

  const target = cards.nth(1);
  const title = await target.locator("h3").innerText();
  await target.getByRole("button", { name: /hide it from my matches/ }).click();
  await page.getByLabel("Reason (optional)").selectOption("location");
  await page.getByRole("button", { name: "Hide this match" }).click();
  await expect(page.getByText(/1 hidden by you/)).toBeVisible();
  await expect(page.locator("article h3", { hasText: title })).toHaveCount(0);

  // Filters update the URL in a React transition, so assert with retries rather than check().
  const showHidden = page.getByLabel("Show hidden matches");
  await showHidden.click();
  await expect(showHidden).toBeChecked();
  const hidden = page.locator("article", { has: page.locator("h3", { hasText: title }) });
  const undo = hidden.getByRole("button", { name: "Hidden: show this match again" });
  await expect(undo).toBeVisible();
  await undo.click();
  await showHidden.click();
  await expect(showHidden).not.toBeChecked();
  await expect(page.locator("article h3", { hasText: title })).toHaveCount(1);

  const relevant = cards.first().getByRole("button", { name: "Mark as relevant" });
  await relevant.click();
  await expect(relevant).toHaveAttribute("aria-pressed", "true");
});
