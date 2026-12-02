import { expect, test, type Page } from "@playwright/test";

/** A passkey that says yes, so the real WebAuthn code runs without a person. */
async function addPasskey(page: Page): Promise<void> {
  const client = await page.context().newCDPSession(page);
  await client.send("WebAuthn.enable");
  await client.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
}

test("an agent buys, the buyer signs, and the receipt verifies", async ({ page, context }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Ask the agent" }).click();
  await expect(page.getByText("Paid 19.00 USD in Stripe test mode")).toBeVisible();
  const side = page.getByRole("complementary", { name: "Live order" });
  await expect(side.getByText("Pays after 7 days", { exact: true })).toBeVisible();

  const opening = context.waitForEvent("page");
  await page.getByRole("link", { name: "Open the email link" }).click();
  const inbox = await opening;
  await addPasskey(inbox);
  await inbox.getByRole("button", { name: "Sign with a passkey" }).click();
  await expect(inbox.getByRole("heading", { name: "You signed this order" })).toBeVisible();

  const download = inbox.waitForEvent("download");
  await inbox.getByRole("button", { name: "Download" }).click();
  expect((await download).suggestedFilename()).toBe("exam-season-planner.pdf");

  await expect(side.getByText("Buyer consent recorded by passkey")).toBeVisible();
  await expect(side.getByText(/Pays after (24 hours|3 days)/).first()).toBeVisible();

  await page.getByRole("link", { name: "Verify the receipt" }).click();
  await page.getByRole("button", { name: "Verify", exact: true }).click();
  await expect(page.getByTestId("result")).toHaveText(/All \d+ checks passed/);
  await expect(page.getByText("A passkey signed this exact cart")).toBeVisible();

  await page.getByRole("button", { name: "Raise the price by $1 and verify" }).click();
  await expect(page.getByTestId("result")).toHaveText(/checks failed/);
});

test("a disputed charge is answered with evidence", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Buy again and dispute it" }).click();
  const answer = page.getByRole("region", { name: "3. Watch the reply assemble" });
  await expect(answer.locator("li.done")).toHaveCount(8);
  await expect(answer.getByText("Stripe test-mode simulated outcome")).toBeVisible();

  const packet = page.getByRole("link", { name: "Read the evidence PDF" });
  const reply = await page.request.get((await packet.getAttribute("href"))!);
  expect((await reply.body()).subarray(0, 5).toString()).toBe("%PDF-");

  await page.getByRole("link", { name: "See every sentence and source" }).click();
  await expect(page.getByText("Submitted (8 of 8)")).toBeVisible();
});

test("text from an agent cannot move money", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("button", { name: "Ask the agent" }).click();
  await page.getByRole("button", { name: "Send to the shop" }).click();
  await expect(page.getByText(/\$0\.00 moved/)).toBeVisible();
});
