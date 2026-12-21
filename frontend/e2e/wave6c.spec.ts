import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi, staticEngine } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

const vault = readFixture<Record<string, unknown>>("vault-example.json");
const baseSnapshot = readFixture<Record<string, unknown>>("snapshot-late.json");
const spellFire = readFixture<Record<string, unknown>>(
  "preset-late-category-spell-fire.json",
);

const VAULT_URL = vault.url as string;
const PLAYER_VAULT_URL = "https://te4.org/characters/12345/tome/debuffy";

const PLAYER = {
  character_name: "Debuffy the level 13 Doomelf Wyrmic",
  name: "Debuffy",
  game: "tome",
  last_updated: "1 hour ago",
  character_vault_link: PLAYER_VAULT_URL,
  is_dead: false,
  is_winner: false,
  level: 13,
  race: "Doomelf",
  class: "Wyrmic",
};

// A valid 1x1 PNG so mocked doll and talent images always decode.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

const BANNER = "Backend offline — some descriptions and snapshots may be out of date.";

async function mockImages(page: Page): Promise<void> {
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );
}

async function mockVault(page: Page): Promise<void> {
  // Must be the API path; `**/vault*` would also intercept the client module.
  await page.route(/\/vault(\?|$)/, (route) => route.fulfill({ json: vault }));
}

async function mockPlayerListing(page: Page): Promise<void> {
  await page.route("**/players/*/characters*", (route) =>
    route.fulfill({
      json: {
        username: "gleesus",
        user_id: "1",
        count: 1,
        characters: [PLAYER],
      },
    }),
  );
}

async function mockSnapshot(page: Page): Promise<void> {
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: baseSnapshot }),
  );
}

const chip = (page: Page) => page.locator(".character-chip__trigger");

async function openCharacterImport(page: Page): Promise<void> {
  await page.goto("/#/character");
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByRole("region", { name: "Import a character", exact: true }),
  ).toBeVisible();
}

async function importVault(page: Page): Promise<void> {
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill(VAULT_URL);
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(chip(page)).toHaveAttribute(
    "aria-label",
    /Character: Debuffy · level 13/,
  );
}

async function goToHash(page: Page, hash: string): Promise<void> {
  await page.evaluate((next) => {
    window.location.hash = next;
  }, hash);
}

test("Search is the landing route and Import is a Character tab, not top-level nav", async ({
  page,
}) => {
  await mockBuilderApi(page);

  await page.goto("/");
  await expect(page.getByRole("searchbox")).toBeVisible();
  const nav = page.locator("nav.shell__nav");
  await expect(nav.locator('a[href="#/search"]')).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(
    nav.getByRole("link", { name: "Import", includeHidden: true }),
  ).toHaveCount(0);

  // Character opens on the Import tab, not a separate top-level destination.
  await page.goto("/#/character");
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByRole("region", { name: "Import a character", exact: true }),
  ).toBeVisible();

  // The legacy URL redirects onto Character and keeps the Import tab selected.
  await page.goto("/#/import");
  await expect(page).toHaveURL(/#\/character$/);
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
});

test("the empty header shows the active preset and imported characters expose vault links", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);

  await page.goto("/#/search");
  await expect(chip(page)).toHaveAttribute("aria-label", "Preset: Late Game");
  await expect(page.getByText("No character")).toHaveCount(0);

  await openCharacterImport(page);
  await importVault(page);

  await expect(page.getByText("No character")).toHaveCount(0);

  const current = page.locator(".character-screen__current");
  const currentVault = current.getByRole("link", {
    name: "Go to vault for Debuffy",
  });
  await expect(currentVault).toBeVisible();
  await expect(currentVault).toHaveAttribute("href", VAULT_URL);
  await expect(currentVault).toHaveAttribute("target", "_blank");
  await expect(currentVault).toHaveAttribute("rel", "noopener noreferrer");

  await chip(page).click();
  const importedGroup = page.getByRole("group", { name: "Imported" });
  await importedGroup
    .getByRole("button", { name: "Actions for Debuffy · level 13" })
    .click();

  const actions = page.getByRole("group", {
    name: "Actions for Debuffy · level 13",
  });
  const kebabVault = actions.getByRole("link", {
    name: "Go to vault for Debuffy · level 13",
  });
  await expect(kebabVault).toBeVisible();
  await expect(kebabVault).toHaveAttribute("href", VAULT_URL);
  await expect(kebabVault).toHaveAttribute("target", "_blank");
  await expect(kebabVault).toHaveAttribute("rel", "noopener noreferrer");
});

test("imported identity lines do not repeat adjacent words", async ({ page }) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);

  await openCharacterImport(page);
  await importVault(page);

  const current = page.locator(".character-screen__current");
  const identityLine = current.locator(".character-identity__line");
  await expect(identityLine).toHaveText("Level 13 · Doomelf Wyrmic");
  await expect(current).not.toContainText("Doomelf Doomelf");
  await expect(current).not.toContainText("Wyrmic Wyrmic");
});

test("Late Start from this preset creates level 50 with 100 in each core stat", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockImages(page);

  interface SnapshotBody {
    character: {
      level: number;
      base: { stats: Record<string, number> };
    };
  }
  const snapshotBodies: SnapshotBody[] = [];
  await page.route("**/builder/snapshot*", (route) => {
    const body = route.request().postDataJSON() as SnapshotBody;
    snapshotBodies.push(body);
    const snapshot = clone(baseSnapshot) as {
      context: { player: Record<string, unknown> };
    };
    snapshot.context.player = {
      ...snapshot.context.player,
      level: body.character.level,
      stats: { ...body.character.base.stats },
    };
    return route.fulfill({ json: snapshot });
  });

  await page.goto("/#/search");
  await chip(page).click();
  await page
    .getByRole("group", { name: "Presets" })
    .getByRole("button", { name: "Late Game", exact: true })
    .click();
  await expect(chip(page)).toHaveAttribute("aria-label", "Preset: Late Game");

  await goToHash(page, "#/character");
  await expect(page.getByRole("heading", { name: "Late preset", level: 2 })).toBeVisible();
  await page.getByRole("button", { name: "Start from this preset" }).click();

  await expect(chip(page)).toHaveAttribute(
    "aria-label",
    "Character: Custom Character · level 50",
  );
  await expect(
    page.locator(".character-screen__current .character-identity__line"),
  ).toHaveText("Level 50 · Cornac Adventurer");

  // Unsaved changes expose compact header actions immediately left of the chip.
  const quickActions = page.getByRole("group", { name: "Unsaved changes" });
  await expect(quickActions).toBeVisible();
  await expect(
    quickActions.getByRole("button", { name: "Save" }),
  ).toBeVisible();
  await expect(
    quickActions.getByRole("button", { name: "Revert" }),
  ).toBeVisible();
  await quickActions.getByRole("button", { name: "Save" }).click();
  await expect(quickActions).toHaveCount(0);

  await expect
    .poll(() => snapshotBodies.length, { timeout: 10_000 })
    .toBeGreaterThan(0);
  const latest = snapshotBodies[snapshotBodies.length - 1];
  expect(latest.character.level).toBe(50);
  for (const stat of ["str", "dex", "mag", "wil", "cun", "con"]) {
    expect(latest.character.base.stats[stat]).toBe(100);
  }

  await goToHash(page, "#/sheet");
  const labels = [
    "Strength",
    "Dexterity",
    "Magic",
    "Willpower",
    "Cunning",
    "Constitution",
  ];
  for (const label of labels) {
    await expect(page.getByRole("spinbutton", { name: label })).toHaveValue("100");
  }
  await expect(
    page.getByRole("spinbutton", { name: "Character level" }),
  ).toHaveValue("50");
});

test("toggling Adept from Search keeps the old description until the new one is ready", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockImages(page);

  let releaseAdept!: () => void;
  const adeptGate = new Promise<void>((resolve) => {
    releaseAdept = resolve;
  });
  let adeptRequestStarted = false;

  await page.route("**/presets/*/category/*.json*", async (route) => {
    const context =
      route.request().url().match(/presets\/([^/]+)\//)?.[1] ?? "late";
    if (context === "late-adept") {
      adeptRequestStarted = true;
      await adeptGate;
    }
    const document = clone(spellFire) as {
      talents: Array<{ id: string; description: string }>;
    };
    const talent = document.talents.find((entry) => entry.id === "T_FIREFLASH");
    if (talent) {
      talent.description =
        context === "late-adept"
          ? "<p>Updated description doing 222.22 fire damage.</p>"
          : "<p>Initial description doing 111.11 fire damage.</p>";
    }
    await route.fulfill({ json: document });
  });

  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("fireflash");
  await page.getByRole("button", { name: /Fireflash/ }).first().click();
  await expect(page.getByLabel("Fireflash description")).toContainText("111.11");

  const toggle = page.locator(".search-adept input");
  await toggle.check();
  await expect(toggle).toBeChecked();
  await expect.poll(() => adeptRequestStarted, { timeout: 5_000 }).toBe(true);

  // The new context is pending: keep showing the previous description until
  // the replacement is fully rendered.
  await expect(page.getByLabel("Fireflash description")).toContainText("111.11");
  await expect(page.getByText("Loading description…")).toHaveCount(0);

  releaseAdept();
  await expect(page.getByLabel("Fireflash description")).toContainText("222.22");
  await expect(page.getByLabel("Fireflash description")).not.toContainText("111.11");
});

test("backend down then up keeps the import field and listing with one banner", async ({
  page,
}) => {
  let healthy = true;
  await mockBuilderApi(page);
  await page.route("**/health", (route) =>
    healthy
      ? route.fulfill({ json: { status: "ok", engine: staticEngine } })
      : route.fulfill({
          status: 503,
          json: { error: "engine unavailable", code: "worker_unavailable" },
        }),
  );
  await mockPlayerListing(page);
  await mockImages(page);

  await openCharacterImport(page);
  const input = page.getByPlaceholder("https://te4.org/characters/… or username");
  await input.fill("gleesus");
  await page.getByRole("button", { name: "Import", exact: true }).click();

  const listing = page.getByRole("heading", { name: "Characters for gleesus" });
  const row = page
    .locator(".character-import__entry")
    .filter({ hasText: "Debuffy" })
    .first();
  await expect(listing).toBeVisible();
  await expect(row).toBeVisible();

  const banner = page.locator(".shell__banner");
  await expect(banner).toHaveCount(0);

  healthy = false;
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(banner).toHaveCount(1);
  await expect(banner).toContainText(BANNER);
  await expect(page.getByText(BANNER)).toHaveCount(1);
  await expect(input).toHaveValue("gleesus");
  await expect(listing).toBeVisible();
  await expect(row).toBeVisible();

  healthy = true;
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(banner).toHaveCount(0);
  await expect(input).toHaveValue("gleesus");
  await expect(listing).toBeVisible();
  await expect(row).toBeVisible();
});
