import { AxeBuilder } from "@axe-core/playwright";
import { expect, test, type APIRequestContext } from "@playwright/test";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const WIDTHS = [360, 768, 1440];

/** Every page, including the ones that need a sale to exist. */
async function paths(request: APIRequestContext): Promise<string[]> {
  const data = (await (await request.get(`${API}/v1/console`)).json()) as {
    orders: { id: string }[];
    disputes: { id: string }[];
  };
  const order = data.orders[0]?.id;
  const dispute = data.disputes[0]?.id;
  return [
    "/",
    "/demo",
    "/console",
    "/trust",
    "/connect",
    "/confirm",
    "/s/meera-prints",
    ...(order ? [`/r/${order}`, `/console/orders/${order}`] : []),
    ...(dispute ? [`/console/disputes/${dispute}`] : []),
  ];
}

const name = (path: string) => path.replace(/_[0-9a-f]{20,}/, "").replaceAll("/", "-") || "-home";

for (const scheme of ["light", "dark"] as const) {
  test(`pages pass accessibility checks in ${scheme}`, async ({ page, request }) => {
    test.slow();
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
    for (const path of await paths(request)) {
      await page.goto(path);
      await expect(page.getByText(/^Loading /)).toHaveCount(0);
      const { violations } = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      expect(
        violations.map(({ id, nodes }) => `${path} ${id}: ${nodes.map((node) => node.target)}`),
      ).toEqual([]);
    }
  });
}

test("pages fit every width without sideways scrolling", async ({ page, request }) => {
  test.slow();
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const path of await paths(request)) {
    for (const width of WIDTHS) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(path);
      await expect(page.getByText(/^Loading /)).toHaveCount(0);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow, `${path} at ${width}`).toBe(0);
      const folder = process.env.E2E_SHOTS;
      if (folder) {
        await page.waitForTimeout(700);
        await page.screenshot({ path: `${folder}/${width}${name(path)}.png`, fullPage: true });
      }
    }
  }
});
