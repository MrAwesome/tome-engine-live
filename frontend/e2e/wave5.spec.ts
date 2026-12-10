import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

const vault = readFixture<Record<string, unknown>>("vault-example.json");
const snapshot = readFixture<Record<string, unknown>>("snapshot-late.json");
const randomCharacter = readFixture<Record<string, unknown>>("random-character.json");

// A valid 1x1 PNG. Zero-byte image responses make the avatar render no layers.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

const IMPORT_URL = "https://te4.org/characters/12345/debuffy";
const IMPORT_PLACEHOLDER = "https://te4.org/characters/… or username";

interface ApiCall {
  method: string;
  path: string;
}

async function mockWave5Api(page: Page): Promise<void> {
  await mockBuilderApi(page);
  await page.route("**/builder/random-character*", (route) =>
    route.fulfill({ json: randomCharacter }),
  );
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshot }),
  );
  // Must not be `**/vault*`: that also intercepts src/features/character/import/vault.ts.
  await page.route(/\/vault(\?|$)/, (route) => route.fulfill({ json: vault }));
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );
}

function trackApiCalls(page: Page): ApiCall[] {
  const calls: ApiCall[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    const isApi =
      url.pathname === "/vault" ||
      url.pathname.startsWith("/builder/") ||
      url.pathname.startsWith("/images/");
    if (url.origin === "http://localhost:4173" && isApi) {
      calls.push({ method: request.method(), path: url.pathname });
    }
  });
  return calls;
}

function count(calls: ApiCall[], method: string, pathPrefix: string): number {
  return calls.filter(
    (call) => call.method === method && call.path.startsWith(pathPrefix),
  ).length;
}

async function expectPresetBoot(calls: ApiCall[]): Promise<void> {
  // Wave 6A boots the catalog from static data; only Early/Mid hit the backend.
  expect(count(calls, "GET", "/builder/catalog")).toBe(0);
  await expectRequests(calls, "GET", "/builder/presets/early/index.json", 1);
}

async function expectRequests(
  calls: ApiCall[],
  method: string,
  pathPrefix: string,
  expected: number,
): Promise<void> {
  await expect
    .poll(() => count(calls, method, pathPrefix), { timeout: 5_000 })
    .toBe(expected);
}

async function choose(page: Page, value: string): Promise<void> {
  const select = page
    .locator("select")
    .filter({ has: page.locator(`option[value="${value}"]`) })
    .first();
  await select.selectOption(value);
}

async function createDeterministicCharacter(page: Page): Promise<void> {
  await page.getByRole("tab", { name: "Create" }).click();
  await page.waitForTimeout(500);
  await choose(page, "Cornac");
  await choose(page, "Arcane Blade");
  await choose(page, "Female");
  await page.getByRole("button", { name: "Create character" }).click();
  await expect(
    page.getByRole("button", { name: /Character: .* · level 1/ }),
  ).toBeVisible();
}

async function openImportTab(page: Page): Promise<void> {
  await page.getByRole("tab", { name: "Import" }).click();
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
}

async function submitImport(page: Page, url: string): Promise<void> {
  await page.getByPlaceholder(IMPORT_PLACEHOLDER).fill(url);
  await page.getByRole("button", { name: "Import" }).click();
}

async function choosePreset(page: Page, label: string): Promise<void> {
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: label, exact: true }).click();
}

async function openCharacter(page: Page): Promise<void> {
  // Wave 10: selecting a preset on Character jumps to Search.
  await page.locator('a[href="#/character"]:visible').first().click();
  await expect(page.getByRole("tab", { name: "Create" })).toBeVisible();
}

const chip = (page: Page) => page.locator(".character-chip__trigger");

test.beforeEach(async ({ page }) => {
  await mockWave5Api(page);
});

test("combined race and class pickers group subraces and subclasses", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);
  await page.goto("/#/character");
  await choosePreset(page, "Early Game");
  await openCharacter(page);
  await page.getByRole("tab", { name: "Create" }).click();

  const race = page.getByLabel("Race");
  const klass = page.getByLabel("Class");

  await expect(race.locator('optgroup[label="Human"] option')).toHaveText([
    "Cornac",
    "Higher",
  ]);
  await expect(klass.locator('optgroup[label="Adventurer"] option')).toHaveText([
    "Adventurer",
    "Wanderer",
  ]);
  await expect(klass.locator('optgroup[label="Warrior"] option').first()).toHaveText(
    "Arcane Blade",
  );

  await expect(page.locator('option[value="Tutorial Adventurer"]')).toHaveCount(0);
  await expect(
    page.locator("option").filter({ hasText: "Tutorial Adventurer" }),
  ).toHaveCount(0);

  // Picking options issues no request of its own. Wave 11 Search previews may
  // already have loaded talent icons, but the pickers add no image fetch and
  // no doll/identity layer.
  await expectPresetBoot(calls);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
  expect(count(calls, "GET", "/images/gfx-")).toBe(0);
  expect(count(calls, "GET", "/images/class-icons/")).toBe(0);
});

test("header character menu lists the three preset game tiers", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);
  await page.goto("/#/search");
  await expect(chip(page)).toHaveAttribute("aria-label", "Preset: Late Game");

  await chip(page).click();

  const presets = page.getByRole("group", { name: "Presets" });
  await expect(presets.getByText("Presets", { exact: true })).toBeVisible();
  // The row label is preceded by an aria-hidden marker ("⚡"), so match the tail.
  await expect(
    presets.getByRole("button", { name: /^(Early|Mid|Late) Game$/ }),
  ).toHaveText([/Early Game$/, /Mid Game$/, /Late Game$/]);
  await expect(
    presets.getByRole("button", { name: "Late Game", exact: true }),
  ).toHaveAttribute("aria-pressed", "true");

  // Opening the menu is a pure client action: no extra preset, snapshot, or
  // doll fetch. Wave 11 Search previews may already have loaded talent icons.
  expect(count(calls, "GET", "/builder/catalog")).toBe(0);
  await expectRequests(calls, "POST", "/builder/snapshot", 0);
  expect(count(calls, "GET", "/images/gfx-")).toBe(0);
  expect(count(calls, "GET", "/images/class-icons/")).toBe(0);
});

test("search Adept toggle swaps the preset bundle to early-adept", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/search");
  await choosePreset(page, "Early Game");
  await expectPresetBoot(calls);

  const toggle = page.locator(".search-adept input");
  await expect(toggle).not.toBeChecked();
  await expect(toggle).toHaveAccessibleName("Adept");

  await toggle.check();

  await expect(toggle).toBeChecked();
  await expectRequests(calls, "GET", "/builder/presets/early-adept/index.json", 1);
  expect(count(calls, "GET", "/builder/presets/early/index.json")).toBe(1);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
});

test("Character reopens on Import after a reload", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);
  await page.goto("/#/character");

  await page.getByRole("tab", { name: "Saved" }).click();
  await expect(page.getByRole("tab", { name: "Saved" })).toHaveAttribute(
    "aria-selected",
    "true",
  );

  await page.reload();

  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("tabpanel", { name: "Import" })).toBeVisible();
  await expect(page.getByRole("tabpanel", { name: "Saved" })).toBeHidden();

  // The reload boots the shell again: static catalog and the static Late index.
  expect(count(calls, "GET", "/builder/catalog")).toBe(0);
  await expectRequests(calls, "GET", "/builder/presets/early/index.json", 0);
  await expectRequests(calls, "POST", "/builder/snapshot", 0);
  expect(count(calls, "GET", "/images/")).toBe(0);
});

test("vault URL import lands on Import in one step with one vault request", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await openImportTab(page);
  await submitImport(page, IMPORT_URL);

  await expect(chip(page)).toHaveAttribute(
    "aria-label",
    "Character: Debuffy · level 13",
  );
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(page.getByRole("tabpanel", { name: "Import" })).toBeVisible();
  await expect(
    page.getByPlaceholder(IMPORT_PLACEHOLDER),
  ).toBeVisible();

  expect(count(calls, "GET", "/builder/catalog")).toBe(0);
  await expectRequests(calls, "GET", "/vault", 1);
  await expectRequests(calls, "POST", "/builder/snapshot", 1);
  await expectRequests(calls, "GET", "/images/gfx-", 14);
  // The one-step import never issues a listing request.
  expect(calls.filter((call) => call.path.startsWith("/players/"))).toEqual([]);
});

test("a bad vault URL keeps the typed text and shows the inline error", async ({
  page,
}) => {
  // Overriding the shared `/vault` mock: Playwright resolves the last route first.
  await page.route(/\/vault(\?|$)/, (route) =>
    route.fulfill({ status: 404, json: { error: "Vault character not found" } }),
  );
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await openImportTab(page);

  const badUrl = "https://te4.org/characters/99999/missing";
  await submitImport(page, badUrl);

  const error = page.locator(".character-import__error");
  await expect(error).toBeVisible();
  await expect(error).toHaveAttribute("role", "alert");
  await expect(error).toContainText("Vault character not found");
  await expect(page.getByPlaceholder(IMPORT_PLACEHOLDER)).toHaveValue(badUrl);
  await expect(chip(page)).toHaveAttribute("aria-label", "Preset: Late Game");

  await expectRequests(calls, "GET", "/vault", 1);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
  expect(count(calls, "GET", "/images/")).toBe(0);
});

test("replacing an unsaved character prompts, and Cancel keeps it", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await createDeterministicCharacter(page);
  const createdLabel = await chip(page).getAttribute("aria-label");
  expect(createdLabel).toMatch(/^Character: .* · level 1$/);

  await openImportTab(page);
  await submitImport(page, IMPORT_URL);

  const dialog = page.getByRole("dialog", { name: "Replace current character?" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Save and continue" })).toBeVisible();
  await expect(
    dialog.getByRole("button", { name: "Replace without saving" }),
  ).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Cancel" })).toBeVisible();

  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
  await expect(chip(page)).toHaveAttribute("aria-label", createdLabel!);

  // A second import confirms Replace without saving swaps the active character.
  await submitImport(page, IMPORT_URL);
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Replace without saving" }).click();
  await expect(dialog).toBeHidden();

  await expect(chip(page)).toHaveAttribute(
    "aria-label",
    "Character: Debuffy · level 13",
  );
  await expect(page.getByRole("heading", { name: "Debuffy", level: 2 })).toBeVisible();

  expect(count(calls, "GET", "/builder/catalog")).toBe(0);
  await expectRequests(calls, "GET", "/vault", 2);
  await expectRequests(calls, "POST", "/builder/snapshot", 2);
  await expectRequests(calls, "GET", "/images/gfx-", 19);
});
