import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");
const screenshotDir = "/tmp/opencode";
const snapshot = JSON.parse(
  readFileSync(path.join(fixtureDir, "snapshot-late.json"), "utf8"),
) as unknown;

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

async function mockWave10(page: Page): Promise<void> {
  await mockBuilderApi(page);
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshot }),
  );
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );
}

async function openCharacter(page: Page): Promise<void> {
  await page.locator('a[href="#/character"]:visible').first().click();
  await expect(page.getByRole("tab", { name: "Create" })).toBeVisible();
}

async function choose(page: Page, value: string): Promise<void> {
  const select = page
    .locator("select")
    .filter({ has: page.locator(`option[value="${value}"]`) })
    .first();
  await select.selectOption(value);
}

async function createCharacter(page: Page): Promise<void> {
  await openCharacter(page);
  await page.getByRole("tab", { name: "Create" }).click();
  await choose(page, "Cornac");
  await choose(page, "Arcane Blade");
  await choose(page, "Female");
  await page.getByRole("button", { name: "Create character" }).click();
  await expect(
    page.getByRole("button", { name: /Character: .* · level 1/ }),
  ).toBeVisible();
}

test("Wave 10 desktop save, saved-row, sheet, and elixir states", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop screenshots");
  await page.setViewportSize({ width: 1280, height: 720 });
  await mockWave10(page);
  await page.goto("/#/character");
  await createCharacter(page);

  await expect(page.getByRole("button", { name: "Save character" })).toHaveAttribute(
    "data-save-state",
    "unsaved",
  );
  mkdirSync(screenshotDir, { recursive: true });
  await page.screenshot({
    path: path.join(screenshotDir, "w10-character-save-states.png"),
  });

  await page.getByRole("button", { name: "Save character" }).click();
  await expect(page.getByRole("button", { name: "Saved" })).toBeVisible();

  await page.getByRole("tab", { name: "Saved" }).click();
  await expect(page.getByRole("button", { name: /^Use/ }).first()).toBeVisible();
  await page.screenshot({
    path: path.join(screenshotDir, "w10-saved-use.png"),
  });

  await page.goto("/#/sheet");
  await expect(
    page.getByRole("heading", { name: "Character sheet" }),
  ).toBeVisible();
  await page.getByRole("tab", { name: "Talents" }).click();
  await expect(
    page.getByRole("heading", { name: "Known talents" }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(screenshotDir, "w10-sheet-links.png"),
  });

  await page.goto("/#/character");
  await page.getByRole("button", { name: "Permanent actions" }).click();
  await expect(
    page.getByRole("dialog", { name: /Permanent actions/ }),
  ).toBeVisible();
  await page.screenshot({
    path: path.join(screenshotDir, "w10-elixirs.png"),
  });
});

test("Wave 10 mobile chip keeps the character name", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "mobile screenshot");
  await page.setViewportSize({ width: 360, height: 640 });
  await mockWave10(page);
  await page.goto("/#/character");
  await createCharacter(page);

  const chip = page.locator(".character-chip__trigger");
  await expect(chip).toContainText(/Character:/);
  await expect(chip).not.toContainText("Preset:");
  mkdirSync(screenshotDir, { recursive: true });
  await page.screenshot({
    path: path.join(screenshotDir, "w10-chip-mobile.png"),
  });
});
