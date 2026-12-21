import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

function fixtureBytes(name: string): number {
  return readFileSync(path.join(fixtureDir, name)).byteLength;
}

const vault = readFixture<Record<string, unknown>>("vault-example.json");
const snapshot = readFixture<Record<string, unknown>>("snapshot-late.json");
const randomCharacter = readFixture<Record<string, unknown>>("random-character.json");

// A valid 1x1 PNG. Zero-byte image responses make the avatar render no layers.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

interface ApiCall {
  method: string;
  path: string;
}

async function mockWave4Api(page: Page): Promise<void> {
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

async function chooseEarlyPreset(page: Page): Promise<void> {
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Early Game", exact: true }).click();
  await expect(page.locator(".character-chip__trigger")).toHaveAttribute(
    "aria-label",
    "Preset: Early Game",
  );
}

async function openCharacter(page: Page): Promise<void> {
  // Wave 10: selecting a preset on Character jumps to Search.
  await page.locator('a[href="#/character"]:visible').first().click();
  await expect(page.getByRole("tab", { name: "Create" })).toBeVisible();
}

async function createDeterministicCharacter(page: Page): Promise<void> {
  await page.getByRole("tab", { name: "Create" }).click();
  // The combined pickers group subraces/subclasses: the option values are the
  // subrace/subclass names, not the "Human"/"Warrior" group labels.
  await choose(page, "Cornac");
  await choose(page, "Arcane Blade");
  await choose(page, "Female");
  await page.getByRole("button", { name: "Create character" }).click();
  await expect(page.getByRole("button", { name: /Character: .* · level 1/ })).toBeVisible();
}

const createdLayers = [
  "/images/gfx-tome/shockbolt/player/human_female/base_shadow_01.png",
  "/images/gfx-tome/shockbolt/player/human_female/base_01.png",
  "/images/gfx-tome/shockbolt/player/human_female/lower_body_03.png",
  "/images/gfx-tome/shockbolt/player/human_female/upper_body_29.png",
  "/images/gfx-tome/shockbolt/player/human_female/right_2hsword_01.png",
];

const vaultLayers = [
  "/images/gfx-tome/shockbolt/player/elf_female/base_shadow_01.png",
  "/images/gfx-tome/shockbolt/player/elf_female/cloak_behind_07.png",
  "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
  "/images/gfx-tome/shockbolt/player/elf_female/feet_06.png",
  "/images/gfx-tome/shockbolt/player/elf_female/lower_body_16.png",
  "/images/gfx-tome/shockbolt/player/elf_female/upper_body_25.png",
  "/images/gfx-tome/shockbolt/player/elf_female/cloak_shoulder_07.png",
  "/images/gfx-tome/shockbolt/player/elf_female/hair_shalore_03.png",
  "/images/gfx-tome/shockbolt/player/elf_female/head_03.png",
  "/images/gfx-ashes/shockbolt/player/elf_female/horns_01.png",
  "/images/gfx-tome/shockbolt/player/elf_female/hands_02.png",
  "/images/gfx-tome/shockbolt/player/elf_female/shotbag_02.png",
  "/images/gfx-tome/shockbolt/player/elf_female/right_hand_02_02.png",
  "/images/gfx-tome/shockbolt/player/elf_female/left_hand_10_01.png",
];

test.beforeEach(async ({ page }) => {
  await mockWave4Api(page);
});

test("deep-linked talent opens the split view and requests its icon once", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/talent/T_FIREFLASH");
  await chooseEarlyPreset(page);

  await expect(page.getByRole("heading", { name: "Fireflash" })).toBeVisible();
  await expect(page.getByLabel("Fireflash description")).toContainText("140.45");
  await expect(page.locator(".search-screen__results")).toBeVisible();
  await expect(page.locator(".search-screen__detail")).toBeVisible();

  await expectPresetBoot(calls);
  expect(
    count(calls, "GET", "/builder/presets/early/category/spell-fire.json"),
  ).toBe(1);
  expect(count(calls, "GET", "/images/talents/fireflash.png")).toBe(1);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
});

test("category deep link expands the category and loads its bundle once", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/search/category/spell%2Ffire");
  await chooseEarlyPreset(page);

  // The category list virtualises off-screen groups; scroll to the deep-linked
  // category and confirm the route already marked it expanded.
  const fireCategory = page.getByRole("button", { name: /^fire, 4 talents/ });
  await page.locator(".browse__scroller").focus();
  for (let index = 0; index < 40 && (await fireCategory.count()) === 0; index += 1) {
    await page.keyboard.press("PageDown");
    await page.waitForTimeout(50);
  }
  await expect(fireCategory).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("button", { name: "Open Fireflash" })).toBeVisible();

  await expectPresetBoot(calls);
  expect(
    count(calls, "GET", "/builder/presets/early/category/spell-fire.json"),
  ).toBe(1);
  // Wave 11: category previews and expanded talent rows load talent icons.
  // The bundle/description budget still forbids doll and identity fetches.
  expect(count(calls, "GET", "/images/talents/")).toBeGreaterThan(0);
  expect(count(calls, "GET", "/images/gfx-")).toBe(0);
  expect(count(calls, "GET", "/images/class-icons/")).toBe(0);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
});

test("desktop split view shows results and detail side by side", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/#/talent/T_FIREFLASH");

  const results = page.locator(".search-screen__results");
  const detail = page.locator(".search-screen__detail");
  await expect(results).toBeVisible();
  await expect(detail).toBeVisible();

  const resultsBox = await results.boundingBox();
  const detailBox = await detail.boundingBox();
  expect(resultsBox).not.toBeNull();
  expect(detailBox).not.toBeNull();
  expect(resultsBox!.width).toBeGreaterThan(0);
  expect(detailBox!.x).toBeGreaterThanOrEqual(resultsBox!.x + resultsBox!.width - 1);

  // Browse and the shared category pane are equal-height, independently
  // scrolling panes.
  const browse = page.locator(".browse__scroller");
  const browseBox = await browse.boundingBox();
  expect(browseBox).not.toBeNull();
  expect(Math.abs(browseBox!.height - detailBox!.height)).toBeLessThan(2);
  await expect(browse).toHaveCSS("overflow-y", "auto");
  await expect(detail).toHaveCSS("overflow-y", "auto");
});

test("mobile viewport shows one pane with a back-to-results action", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 640 });
  const calls = trackApiCalls(page);

  await page.goto("/#/talent/T_FIREFLASH");
  await chooseEarlyPreset(page);

  await expect(page.locator(".search-screen__results")).toBeHidden();
  await expect(page.locator(".search-screen__detail")).toBeVisible();
  await page.getByRole("button", { name: "Back to results" }).click();
  await expect(page.locator(".search-screen__results")).toBeVisible();

  await expectPresetBoot(calls);
  expect(
    count(calls, "GET", "/builder/presets/early/category/spell-fire.json"),
  ).toBe(1);
  expect(count(calls, "GET", "/images/talents/fireflash.png")).toBe(1);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
});

test("internal talent families stay out of default search results", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);
  await page.goto("/#/search");
  await chooseEarlyPreset(page);

  const query = page.getByLabel("Find a talent or category");
  const results = page.locator(".search-screen__results");

  await query.fill("T_ACTIVATE_OBJECT_1");
  await expect(results).toContainText("0 results");

  await query.fill("implants");
  await expect(results).toContainText("0 results");

  await query.fill("infusions");
  await expect(results).not.toContainText("T_INFUSION:");
  await expect(results).not.toContainText("Infusion: Healing");

  await expectPresetBoot(calls);
  expect(
    count(calls, "GET", "/builder/presets/early/category/spell-fire.json"),
  ).toBe(0);
  expect(count(calls, "POST", "/builder/snapshot")).toBe(0);
  expect(count(calls, "GET", "/vault")).toBe(0);
  expect(count(calls, "GET", "/images/gfx-")).toBe(0);

  // No exposed toggle reveals these families: Options' "Show hidden and debug
  // talents" only surfaces catalog-flagged hidden talents, not internal families.
});

test("renaming a saved character updates the saved row and the chip", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await chooseEarlyPreset(page);
  await openCharacter(page);
  await createDeterministicCharacter(page);
  await page.getByRole("button", { name: "Save character" }).click();
  // Create is still the active subtab after creating; Saved lives behind it.
  await page.getByRole("tab", { name: "Saved" }).click();
  await expect(page.locator(".saved-characters__entry .character-identity__name")).toBeVisible();

  await page.getByRole("button", { name: /^Rename / }).click();
  await page.locator(".saved-characters__rename input").fill("Renamed Hero");
  await page.getByRole("button", { name: /^Save name for / }).click();
  await expect(page.locator(".saved-characters__entry .character-identity__name")).toHaveText("Renamed Hero");

  // Wave 10: the row action is "Use"; the identity also opens the row.
  await page.getByRole("button", { name: "Use Renamed Hero" }).click();
  await expect(
    page.getByRole("button", { name: /Character: Renamed Hero · level 1/ }),
  ).toBeVisible();

  await expectPresetBoot(calls);
  expect(
    count(calls, "GET", "/builder/presets/early/category/spell-fire.json"),
  ).toBe(0);
  await expectRequests(calls, "POST", "/builder/snapshot", 2);
  expect(count(calls, "GET", "/vault")).toBe(0);
  await expectRequests(calls, "GET", "/images/gfx-", 5);
});

test("vault URL import renders the stored doll layers in order", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await chooseEarlyPreset(page);
  await openCharacter(page);
  // One-step import: the Import subtab takes the URL straight to a character.
  await page.getByRole("tab", { name: "Import" }).click();
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill("https://te4.org/characters/12345/debuffy");
  await page.getByRole("button", { name: "Import" }).click();

  await expect(
    page.getByRole("button", { name: /Character: Debuffy · level 13/ }),
  ).toBeVisible();
  const layers = page.locator(".character-screen__current .character-avatar__layer");
  await expect(layers).toHaveCount(vaultLayers.length);
  expect(
    await layers.evaluateAll((images) =>
      images.map((image) => image.getAttribute("src")),
    ),
  ).toEqual(vaultLayers);

  await expectPresetBoot(calls);
  expect(count(calls, "GET", "/vault")).toBe(1);
  await expectRequests(calls, "POST", "/builder/snapshot", 1);
  await expectRequests(calls, "GET", "/images/gfx-", vaultLayers.length);
});

test("created character avatar uses the deterministic five birth-doll layers", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  const calls = trackApiCalls(page);

  await page.goto("/#/character");
  await chooseEarlyPreset(page);
  await openCharacter(page);
  await createDeterministicCharacter(page);

  const layers = page.locator(".character-screen__current .character-avatar__layer");
  await expect(layers).toHaveCount(5);
  expect(
    await layers.evaluateAll((images) =>
      images.map((image) => image.getAttribute("src")),
    ),
  ).toEqual(createdLayers);

  await expectPresetBoot(calls);
  await expectRequests(calls, "POST", "/builder/snapshot", 1);
  await expectRequests(calls, "GET", "/images/gfx-", 5);
});

test("mock fixtures stay within the documented request body budgets", () => {
  expect(fixtureBytes("catalog.json")).toBeLessThanOrEqual(852_000);
  expect(fixtureBytes("preset-late.json")).toBeLessThanOrEqual(78_478);
  const categoryBytes = fixtureBytes("preset-late-category-spell-fire.json");
  expect(categoryBytes).toBeGreaterThanOrEqual(2 * 1024);
  expect(categoryBytes).toBeLessThanOrEqual(4 * 1024);
  expect(fixtureBytes("snapshot-late.json")).toBeLessThanOrEqual(7 * 1024);
});
