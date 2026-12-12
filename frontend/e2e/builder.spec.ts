import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

async function choosePreset(page: Page, label: string): Promise<void> {
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: label, exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await mockBuilderApi(page);
});

test("preset browsing works without a character and Adept swaps the bundle", async ({
  page,
}) => {
  await page.goto("/#/search");
  await choosePreset(page, "Early Game");

  await expect(page.getByRole("searchbox")).toBeVisible();
  const browse = page.getByRole("region", { name: "Category browser" });
  await expect(browse).toBeVisible();
  await expect(browse).toHaveAttribute("data-preset", "early");

  await page.locator(".character-chip__trigger").click();
  await expect(page.getByRole("group", { name: "Presets" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Imported" })).toBeVisible();
  await expect(page.getByRole("group", { name: "Created" })).toBeVisible();

  const adeptIndex = page.waitForRequest(
    /\/builder\/presets\/early-adept\/index\.json/,
  );
  await page
    .locator(".character-chip__menu")
    .getByRole("checkbox", { name: "Adept" })
    .check();
  await adeptIndex;
  await expect(browse).toHaveAttribute("data-preset", "early");
  await expect(browse).toHaveAttribute("data-adept", "true");

  // Both static Late indexes are preloaded on boot.
  await page.getByRole("button", { name: "Late Game", exact: true }).click();
  await expect(browse).toHaveAttribute("data-preset", "late");
  await expect(browse).toHaveAttribute("data-adept", "true");
});

test("the Search Adept toggle swaps the preset bundle", async ({ page }) => {
  await page.goto("/#/search");
  await choosePreset(page, "Early Game");

  const browse = page.getByRole("region", { name: "Category browser" });
  await expect(browse).toHaveAttribute("data-preset", "early");

  const adeptToggle = page
    .locator(".search-adept")
    .getByRole("checkbox", { name: "Adept" });
  const adeptIndex = page.waitForRequest(
    /\/builder\/presets\/early-adept\/index\.json/,
  );
  await adeptToggle.check();
  await adeptIndex;

  await expect(browse).toHaveAttribute("data-preset", "early");
  await expect(browse).toHaveAttribute("data-adept", "true");
  await expect(adeptToggle).toBeChecked();

  await page.locator(".character-chip__trigger").click();
  await expect(
    page
      .locator(".character-chip__menu")
      .getByRole("checkbox", { name: "Adept" }),
  ).toBeChecked();
});

test("clicking a search result renders the preset talent description", async ({
  page,
}) => {
  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("T_FIREFLASH");

  await page.getByRole("button", { name: /T_FIREFLASH/ }).first().click();

  await expect(page.getByRole("heading", { name: "Fireflash" })).toBeVisible();
  await expect(
    page.getByLabel("Fireflash description").getByText(/Conjures up a bolt of fire/),
  ).toBeVisible();
});

test("clicking another talent in the same category keeps the category detail", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/#/search");
  const search = page.getByLabel("Find a talent or category");
  await search.fill("fire");

  await page.getByRole("button", { name: /T_FLAME/ }).first().click();
  await expect(page.getByLabel("Flame description")).toBeVisible();

  await page.getByRole("button", { name: /T_FIREFLASH/ }).first().click();
  await expect(page.getByLabel("Fireflash description")).toBeVisible();
  await expect(page.getByText("Loading description…")).toHaveCount(0);
});

test("switching preset refreshes the open talent description", async ({ page }) => {
  await page.goto("/#/search");
  await choosePreset(page, "Early Game");
  await page.getByLabel("Find a talent or category").fill("T_FIREFLASH");
  await page.getByRole("button", { name: /T_FIREFLASH/ }).first().click();
  await expect(page.getByLabel("Fireflash description")).toContainText("140.45");
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Late Game", exact: true }).click();
  await expect(page.getByLabel("Fireflash description")).toContainText("292.56");
});

test("cached preset categories survive a backend outage", async ({ page }) => {
  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("T_FIREFLASH");
  await page.getByRole("button", { name: /T_FIREFLASH/ }).first().click();
  await expect(page.getByRole("heading", { name: "Fireflash" })).toBeVisible();

  await page.route("**/builder/presets/*/category/*.json*", (route) =>
    route.abort("failed"),
  );
  await page.getByLabel("Find a talent or category").fill("T_FLAME");
  await page.getByRole("button", { name: /T_FLAME/ }).first().click();

  await expect(
    page.getByRole("heading", { name: "Flame", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByLabel("Flame description").getByText(/Conjures up a bolt of fire/),
  ).toBeVisible();
});

test("options reset gives visible feedback", async ({ page }) => {
  await page.goto("/#/search");
  await page.getByRole("button", { name: "Options" }).click();
  await page.getByRole("button", { name: "Reset settings to defaults" }).click();

  const toast = page.locator(".toast").filter({ hasText: "Settings reset to defaults." });
  await expect(toast).toBeVisible();
  await page.getByRole("button", { name: "Close options" }).click();
  await expect(page.getByRole("dialog", { name: "Options" })).toBeHidden();
});

test("mobile layout keeps navigation reachable without horizontal overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto("/#/search");

  await expect(page.getByRole("navigation", { name: "Sections" })).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
  await page.getByRole("link", { name: "Character" }).click();
  await expect(
    page.getByRole("tablist", { name: "Character sections" }),
  ).toBeVisible();
});
