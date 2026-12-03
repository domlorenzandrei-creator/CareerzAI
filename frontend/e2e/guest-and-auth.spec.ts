import { expect, test } from "@playwright/test";
import { createExampleProfile, login, navLink, PASSWORD, register, signOut, startGuest, uniqueEmail } from "./helpers";

test("landing page explains the product honestly and starts a guest demo", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /actually explain/ })).toBeVisible();
  await expect(page.getByText(/never a\s+prediction or probability of being hired/)).toBeVisible();
  await expect(page.getByText(/synthetic listings from fictional companies/)).toBeVisible();

  await page.getByRole("button", { name: /Try the demo/ }).click();
  await expect(page.getByText(/You're exploring as a guest/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Create your profile first" })).toBeVisible();

  await createExampleProfile(page);
  await navLink(page, "Dashboard").click();
  await expect(page.getByRole("heading", { name: "Top job matches" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Career paths for you" })).toBeVisible();
});

test("a guest can create an account and keep everything", async ({ page }) => {
  await startGuest(page);
  await createExampleProfile(page);
  const email = uniqueEmail("convert");

  await page.getByRole("link", { name: "Create an account" }).click();
  await expect(page.getByRole("heading", { name: "Keep your guest data" })).toBeVisible();
  await register(page, email);
  await expect(page.getByText("Your account is ready")).toBeVisible();
  await expect(page.getByText(/You're exploring as a guest/)).toHaveCount(0);

  await signOut(page);
  await page.goto("/app/profile");
  await expect(page).toHaveURL(/\/login$/);
  await login(page, email);
  await expect(page).toHaveURL(/\/app\/profile$/);
  await expect(page.getByRole("button", { name: "Remove Python", exact: true })).toBeVisible();
});

test("registration, validation, sign-out and sign-in", async ({ page }) => {
  const email = uniqueEmail("auth");
  await page.goto("/register");
  await page.getByLabel("Email").fill("not-an-email");
  await page.getByLabel("Password", { exact: true }).fill("short");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await expect(page.getByText("Use 8–128 characters.")).toBeVisible();

  await register(page, email);
  await expect(page.getByRole("heading", { name: "Create your profile" })).toBeVisible();

  // The session survives a reload.
  await page.reload();
  await expect(page.getByRole("heading", { name: "Create your profile" })).toBeVisible();

  await signOut(page);
  await page.goto("/app/careers");
  await expect(page).toHaveURL(/\/login$/);
  await login(page, email, "wrong-password-1");
  await expect(page.getByText("That email and password don't match an account.")).toBeVisible();
  await login(page, email, PASSWORD);
  await expect(page).toHaveURL(/\/app\/careers$/); // back to where you were going
});

test("registering an email twice explains the problem", async ({ page }) => {
  const email = uniqueEmail("dupe");
  await register(page, email);
  await expect(page.getByRole("heading", { name: "Create your profile" })).toBeVisible();
  await signOut(page);
  await register(page, email);
  await expect(page.getByText(/An account with this email already exists/)).toBeVisible();
});
