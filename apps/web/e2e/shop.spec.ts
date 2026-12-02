import { expect, test } from "@playwright/test";

test("a person can buy from a shop", async ({ page }) => {
  await page.goto("/s/meera-prints");
  await page.getByText("Buy for $9.00").click();
  const form = page.locator("details[open]");
  await form.getByLabel("Email for the file").fill("reader@example.com");
  await form.getByRole("button", { name: "Pay $9.00" }).click();
  await page.getByRole("link", { name: "Open the email link" }).click();
  await page.getByRole("button", { name: "Confirm without a passkey" }).click();
  await expect(page.getByText(/Confirmed by email link/)).toBeVisible();
});

test("a declined card is explained and nothing is sold", async ({ page }) => {
  await page.goto("/s/meera-prints");
  await page.getByText("Buy for $9.00").click();
  const form = page.locator("details[open]");
  await form.getByLabel("Email for the file").fill("reader@example.com");
  await form.getByLabel("Stripe test card").selectOption("pm_card_visa_chargeDeclined");
  await form.getByRole("button", { name: "Pay $9.00" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "declined" })).toBeVisible();
});

test("a whole ledger verifies in the browser", async ({ page }) => {
  await page.goto("/trust");
  await page.getByRole("button", { name: "Check this ledger" }).first().click();
  await expect(page.getByText(/All \d+ entries hold/)).toBeVisible();
});

test("a wrong address gets a useful page", async ({ page }) => {
  await page.goto("/s/nobody");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await page.goto("/nowhere");
  await expect(page.getByRole("heading", { name: "No such page" })).toBeVisible();
});
