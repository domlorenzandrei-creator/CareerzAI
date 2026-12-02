import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "correct-horse-battery";
export const FIXTURES = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");
/** Where the e2e API stores resume files (see backend/app/scripts/e2e_server.py). */
export const RESUME_DIR = path.resolve(FIXTURES, "../../../var/e2e-resumes");

let counter = 0;
export function uniqueEmail(tag: string): string {
  counter += 1;
  return `e2e-${tag}-${Date.now()}-${counter}@example.com`;
}

/** True when testing a deployment whose files we can't see (E2E_BASE_URL). */
export const EXTERNAL_TARGET = !!process.env.E2E_BASE_URL;

export function storedResumeFiles(): string[] {
  return fs.existsSync(RESUME_DIR) ? fs.readdirSync(RESUME_DIR).filter((f) => !f.startsWith(".")) : [];
}

export async function startGuest(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: /Try the demo/ }).click();
  await expect(page.getByRole("heading", { name: "Welcome to the CareerMatch demo" })).toBeVisible();
}

export async function register(page: Page, email: string, password = PASSWORD) {
  await page.goto("/register");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: /^Create account/ }).click();
}

export async function login(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function signOut(page: Page) {
  await page.getByRole("complementary").getByRole("button", { name: "Sign out" }).click();
}

/** Uses the "Fresh graduate → backend" example: a real profile saved through the API. */
export async function createExampleProfile(page: Page, example = /Fresh graduate → backend/) {
  await page.goto("/app/profile");
  await page.getByRole("button", { name: example }).click();
  await expect(page.getByRole("heading", { name: "Your profile" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Remove / }).first()).toBeVisible();
}

/** A link in the main navigation (sidebar). */
export function navLink(page: Page, name: string) {
  return page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true });
}

export async function sessionToken(page: Page): Promise<string> {
  const token = await page.evaluate(() => {
    const raw = localStorage.getItem("careermatch.session");
    return raw ? (JSON.parse(raw) as { token: string }).token : null;
  });
  expect(token).toBeTruthy();
  return token!;
}
