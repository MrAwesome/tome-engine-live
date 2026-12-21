import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi, staticEngine } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

const vault = readFixture<Record<string, unknown>>("vault-example.json");
const snapshot = readFixture<Record<string, unknown>>("snapshot-late.json");

// A valid 1x1 PNG. Zero-byte image responses make the avatar render no layers.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

interface ApiCall {
  method: string;
  path: string;
  url: string;
}

function trackApiCalls(page: Page): ApiCall[] {
  const calls: ApiCall[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.origin === "http://localhost:4173") {
      calls.push({ method: request.method(), path: url.pathname, url: url.href });
    }
  });
  return calls;
}

function count(calls: ApiCall[], method: string, pathPrefix: string): number {
  return calls.filter(
    (call) => call.method === method && call.path.startsWith(pathPrefix),
  ).length;
}

function expectRequest(
  calls: ApiCall[],
  method: string,
  pathPrefix: string,
): Promise<void> {
  return expect
    .poll(() => count(calls, method, pathPrefix), { timeout: 10_000 })
    .toBeGreaterThan(0);
}

function expectNoRequests(calls: ApiCall[], pathPrefix: string): void {
  expect(count(calls, "GET", pathPrefix)).toBe(0);
  expect(count(calls, "POST", pathPrefix)).toBe(0);
}

async function mockHealthDown(page: Page): Promise<void> {
  await page.route("**/health", (route) => {
    return route.fulfill({
      status: 503,
      json: { error: "engine unavailable", code: "worker_unavailable" },
    });
  });
}

async function mockHealth(
  page: Page,
  engine: Record<string, unknown> = staticEngine,
): Promise<void> {
  await page.route("**/health", (route) => {
    return route.fulfill({ json: { status: "ok", engine } });
  });
}

async function choose(page: Page, value: string): Promise<void> {
  const select = page
    .locator("select")
    .filter({ has: page.locator(`option[value="${value}"]`) })
    .first();
  await select.selectOption(value);
}

async function chooseLate(page: Page): Promise<void> {
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Late Game", exact: true }).click();
  const browse = page.getByRole("region", { name: "Category browser" });
  await expect(browse).toHaveAttribute("data-preset", "late");
}

/**
 * The Browse list is virtualised. In dev, StrictMode remounts the scroller
 * after the deep-link scroll effect runs, so the target row can be outside the
 * mounted window. Walk the scroller until the row mounts, then align it.
 */
async function revealBrowseCategory(page: Page, categoryId: string): Promise<void> {
  const row = page.locator(`[data-category-id="${categoryId}"]`);
  if ((await row.count()) > 0) return;

  // Keyboard paging keeps the virtualised scroller focused and avoids the
  // dev-only StrictMode remount that resets a programmatic scrollTop.
  await page.locator(".browse__scroller").focus();
  for (let index = 0; index < 80 && (await row.count()) === 0; index += 1) {
    await page.keyboard.press("PageDown");
    await page.waitForTimeout(25);
  }
  await expect(row).toHaveCount(1);
}

async function openFireCategory(page: Page): Promise<void> {
  await page.evaluate(() => {
    window.location.hash = "#/search/category/spell%2Ffire";
  });
  await revealBrowseCategory(page, "spell/fire");
  const toggle = page.getByRole("button", { name: /^fire, 4 talents/ });
  if ((await toggle.getAttribute("aria-expanded")) !== "true") {
    await toggle.click();
  }
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("button", { name: "Open Fireflash" })).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
});

test("Late and Late-Adept search boots, browses, filters, and resolves results from static data", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockHealth(page);

  await page.goto("/#/search");
  await expect(page.getByRole("searchbox")).toBeVisible();

  // The manifest is the single static entry point; both Late indexes boot.
  await expectRequest(calls, "GET", "/builder-data/manifest.json");
  await expectRequest(calls, "GET", "/builder-data/catalog.json");
  await expectRequest(calls, "GET", "/builder-data/presets/late/index.json");
  await expectRequest(calls, "GET", "/builder-data/presets/late-adept/index.json");

  await chooseLate(page);
  await openFireCategory(page);
  await expectRequest(
    calls,
    "GET",
    "/builder-data/presets/late/category/spell-fire.json",
  );

  // Preset filters are visible but character-only scopes are disabled.
  await expect(page.locator('.search-filters input[value="all"]')).toBeChecked();
  await expect(page.locator('.search-filters input[value="available"]')).toBeDisabled();

  await page.locator(".search-adept input").check();
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toHaveAttribute("data-adept", "true");
  await expectRequest(
    calls,
    "GET",
    "/builder-data/presets/late-adept/index.json",
  );

  await page.getByLabel("Find a talent or category").fill("fireflash");
  await expect(
    page.getByRole("button", { name: /Fireflash/ }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: /Fireflash/ }).first().click();
  await expect(page.getByRole("heading", { name: "Fireflash" })).toBeVisible();
  await expect(page.getByLabel("Fireflash description")).not.toBeEmpty();

  // No catalog or preset request may leave the static-data tree.
  expectNoRequests(calls, "/builder/catalog");
  expect(count(calls, "GET", "/builder/presets/late")).toBe(0);
  expect(count(calls, "GET", "/builder/presets/late-adept")).toBe(0);
});

test("Browse renders one row per talent when bundles carry mastery variants", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockHealth(page);

  await page.goto("/#/search");
  await chooseLate(page);
  await openFireCategory(page);
  await expectRequest(
    calls,
    "GET",
    "/builder-data/presets/late/category/spell-fire.json",
  );

  // spell/fire has four talents; each carries two mastery variants. Browse must
  // still render one row per talent ID.
  const rows = page.locator(
    '[data-testid="browse-body-spell/fire"] .browse-talent',
  );
  await expect(rows).toHaveCount(4);
  const ids = await rows.evaluateAll((elements) =>
    elements.map((element) => element.getAttribute("data-testid")),
  );
  expect(new Set(ids).size).toBe(4);
  expect(ids).toContain("browse-talent-T_FIREFLASH");
  await expect(
    page.locator('[data-testid="browse-body-spell/fire"] .browse-talent__mastery'),
  ).toHaveCount(4);
});

test("Early and Mid use backend presets while healthy; down shows switch-to-Late and fetches nothing", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockBuilderApi(page);

  await page.goto("/#/search");
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Early Game", exact: true }).click();
  await expectRequest(calls, "GET", "/builder/presets/early/index.json");

  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Mid Game", exact: true }).click();
  await expectRequest(calls, "GET", "/builder/presets/mid/index.json");
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Late Game", exact: true }).click();
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toHaveAttribute("data-preset", "late");
  expectNoRequests(calls, "/builder-data/presets/early");
  expectNoRequests(calls, "/builder-data/presets/mid");
});

test("a down backend offers switch-to-Late for Early and fetches no backend preset", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockHealthDown(page);

  await page.goto("/#/search");
  await page.locator(".character-chip__trigger").click();
  await page.getByRole("button", { name: "Early Game", exact: true }).click();
  await expect(page.getByTestId("preset-unavailable")).toBeVisible();
  await expect(
    page.getByText(
      "Early Game and Mid Game presets need the backend. Switch to Late Game.",
    ),
  ).toBeVisible();
  expectNoRequests(calls, "/builder/presets");

  await page.getByRole("button", { name: "Switch to Late Game" }).click();
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toHaveAttribute("data-preset", "late");
  await expectRequest(calls, "GET", "/builder-data/presets/late/index.json");
  expectNoRequests(calls, "/builder/presets");
});

test("a down backend keeps guarded screens mounted and shows one outage banner without backend requests", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockHealthDown(page);

  const guardedRoutes: Array<[string, string]> = [
    ["#/character", "Character"],
    ["#/sheet", "Sheet"],
    ["#/talents", "Talents"],
    ["#/prodigies", "Prodigies"],
  ];
  for (const [hash] of guardedRoutes) {
    await page.goto(`/${hash}`);
    await expect(page.locator(".screen")).toBeVisible();
    await expect(page.locator(".shell__banner")).toHaveCount(1);
    await expect(page.locator(".shell__banner")).toContainText(
      "Backend offline — some descriptions and snapshots may be out of date.",
    );
  }

  // Routes stay mounted: Character still renders its sections and Import tab.
  await page.goto("/#/character");
  await expect(
    page.getByRole("tablist", { name: "Character sections" }),
  ).toBeVisible();
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByText("Character tools are unavailable while the backend is offline."),
  ).toHaveCount(0);

  await page.goto("/#/talent/T_FIREFLASH");
  await expect(
    page.getByText("Descriptions unavailable while the backend is offline."),
  ).toBeVisible();

  expectNoRequests(calls, "/vault");
  expectNoRequests(calls, "/players");
  expectNoRequests(calls, "/builder/snapshot");
  expectNoRequests(calls, "/talents");
});

test("a down backend keeps talent icons on the frontend origin and never requests dolls", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  await mockHealthDown(page);

  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("fireflash");
  await expect(page.getByRole("button", { name: /Fireflash/ }).first()).toBeVisible();

  // The result list renders talent icons from the static catalog; they must
  // come from the frontend origin even though talent detail is disabled.
  const icon = page.locator('img[src="/images/talents/fireflash.png"]').first();
  await expect(icon).toBeVisible();
  await expectRequest(calls, "GET", "/images/talents/fireflash.png");
  expect(count(calls, "GET", "/images/gfx-")).toBe(0);
  expectNoRequests(calls, "/talents");
});

test("with the backend up, doll images stay same-origin and talent icons use BASE_URL", async ({
  page,
}) => {
  await mockBuilderApi(page);
  const calls = trackApiCalls(page);
  await page.route(/\/vault(\?|$)/, (route) => route.fulfill({ json: vault }));
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshot }),
  );
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );

  await page.goto("/#/character");
  await page.getByRole("tab", { name: "Import" }).click();
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill("https://te4.org/characters/12345/debuffy");
  await page.getByRole("button", { name: "Import" }).click();
  await expect(
    page.getByRole("button", { name: /Character: Debuffy · level 13/ }),
  ).toBeVisible();

  const layers = page.locator(".character-screen__current .character-avatar__layer");
  await expect(layers).toHaveCount(
    (vault.icon_layers as string[]).length,
  );
  const sources = await layers.evaluateAll((images) =>
    images.map((image) => ({
      attribute: image.getAttribute("src"),
      origin: (image as HTMLImageElement).src,
    })),
  );
  for (const source of sources) {
    expect(source.attribute).toMatch(/^\/images\/gfx-/);
    expect(new URL(source.origin).origin).toBe("http://localhost:4173");
  }

  await page.goto("/#/talent/T_FIREFLASH");
  const talentIcon = page.locator('img[src="/images/talents/fireflash.png"]').first();
  await expect(talentIcon).toBeVisible();
  await expectRequest(calls, "GET", "/images/talents/fireflash.png");
});

test("with the backend up, class icons resolve through BASE_URL", async ({ page }) => {
  await mockBuilderApi(page);
  const exotic = JSON.parse(JSON.stringify(vault)) as {
    character: Record<string, unknown>;
    player: { descriptor: Record<string, unknown> };
  };
  exotic.character.race = "Martian";
  exotic.character.subrace = "Martian";
  exotic.character.class = "Berserker";
  exotic.player.descriptor.subrace = "Martian";
  exotic.player.descriptor.subclass = "Berserker";
  exotic.player.descriptor.class = "Berserker";
  delete (exotic as { icon_layers?: string[] }).icon_layers;

  await page.route(/\/vault(\?|$)/, (route) =>
    route.fulfill({ json: exotic }),
  );
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshot }),
  );
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );

  await page.goto("/#/character");
  await page.getByRole("tab", { name: "Import" }).click();
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill("https://te4.org/characters/12345/debuffy");
  await page.getByRole("button", { name: "Import" }).click();

  const fallback = page.locator(
    ".character-screen__current .character-avatar__fallback",
  );
  await expect(fallback).toHaveAttribute(
    "src",
    "/images/class-icons/berserker_128_bg.png",
  );
});

test("an engine mismatch keeps search usable and disables character screens", async ({
  page,
}) => {
  await mockBuilderApi(page);
  // Last-registered route wins: override the healthy engine with a stale one.
  await mockHealth(page, {
    version: "1.7.5",
    dlcs: [],
    dlcHash: "different",
  });
  const calls = trackApiCalls(page);

  await page.goto("/#/search");
  await expect(
    page.getByText("This character tool needs a matching game version.").first(),
  ).toBeVisible();
  await chooseLate(page);
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toHaveAttribute("data-preset", "late");

  await page.goto("/#/character");
  await expect(
    page.getByText("This character tool needs a matching game version.").first(),
  ).toBeVisible();
  await expect(
    page.getByRole("tablist", { name: "Character sections" }),
  ).toHaveCount(0);
  expectNoRequests(calls, "/builder/snapshot");
});

test("a successful /health probe re-enables guarded features without a reload", async ({
  page,
}) => {
  const calls = trackApiCalls(page);
  let healthy = false;
  await page.route("**/health", (route) =>
    healthy
      ? route.fulfill({ json: { status: "ok", engine: staticEngine } })
      : route.fulfill({
          status: 503,
          json: { error: "engine unavailable", code: "worker_unavailable" },
        }),
  );
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshot }),
  );

  await page.goto("/#/character");
  await expect(page.locator(".shell__banner")).toHaveCount(1);
  await expect(page.locator(".shell__banner")).toContainText(
    "Backend offline — some descriptions and snapshots may be out of date.",
  );
  await expect(
    page.getByRole("tablist", { name: "Character sections" }),
  ).toBeVisible();
  expectNoRequests(calls, "/builder/snapshot");

  healthy = true;
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.locator(".shell__banner")).toHaveCount(0);
  await expect(
    page.getByRole("tablist", { name: "Character sections" }),
  ).toBeVisible();
  await expect(page.getByRole("tab", { name: "Create" })).toBeVisible();
  expectNoRequests(calls, "/vault");
});
