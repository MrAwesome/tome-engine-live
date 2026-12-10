import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

const vault = readFixture<Record<string, unknown>>("vault-example.json");
const baseSnapshot = readFixture<Record<string, unknown>>("snapshot-late.json");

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

interface SnapshotBody {
  character: {
    ops: Array<{ op: string; id?: string }>;
  };
}

function snapshotWithoutAdept(): Record<string, unknown> {
  const snapshot = clone(baseSnapshot) as {
    known: { talents: Record<string, number> };
    effectiveLevels: Record<string, number>;
    prodigies: {
      known: string[];
      ringGranted: string | null;
      points: number;
      slots: Record<string, boolean>;
    };
  };
  snapshot.known.talents = { T_WING_BUFFET: 5 };
  snapshot.effectiveLevels = { T_WING_BUFFET: 8.45 };
  snapshot.prodigies = {
    known: [],
    ringGranted: null,
    points: 1,
    slots: {
      christmas: false,
      level25: true,
      level42: false,
      ring: false,
    },
  };
  return snapshot as Record<string, unknown>;
}

function snapshotWithAdept(): Record<string, unknown> {
  const snapshot = snapshotWithoutAdept() as {
    known: { talents: Record<string, number> };
    effectiveLevels: Record<string, number>;
    prodigies: { known: string[]; points: number };
  };
  snapshot.known.talents = { T_ADEPT: 1, T_WING_BUFFET: 5 };
  snapshot.effectiveLevels = { T_ADEPT: 1, T_WING_BUFFET: 8.45 };
  snapshot.prodigies.known = ["T_ADEPT"];
  snapshot.prodigies.points = 0;
  return snapshot as Record<string, unknown>;
}

async function mockImages(page: Page): Promise<void> {
  await page.route("**/images/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );
}

async function mockVault(page: Page): Promise<void> {
  // Must be the API path; `**/vault*` would also intercept the client module.
  await page.route(/\/vault(\?|$)/, (route) => route.fulfill({ json: vault }));
}

async function mockSnapshot(page: Page): Promise<void> {
  await page.route("**/builder/snapshot*", (route) =>
    route.fulfill({ json: snapshotWithoutAdept() }),
  );
}

async function mockTalentDescriptions(page: Page): Promise<void> {
  await page.route("http://localhost:4173/talents/*", (route) => {
    const id = decodeURIComponent(new URL(route.request().url()).pathname.split("/").pop() ?? "");
    const name = id === "T_WING_BUFFET" ? "Wing Buffet" : id;
    const description =
      id === "T_WING_BUFFET"
        ? "<p>Initial wing buffet description.</p>"
        : `<p>Description for ${id}.</p>`;
    return route.fulfill({ json: { id, name, description } });
  });
}

async function openCharacterImport(page: Page): Promise<void> {
  await page.goto("/#/character");
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
}

async function importVault(page: Page): Promise<void> {
  await openCharacterImport(page);
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill(VAULT_URL);
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(
    page.getByRole("button", { name: /Character: Debuffy · level 13/ }),
  ).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
});

test("Search is the landing route and Character opens on Import", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await page.goto("/");

  await expect(page.getByRole("searchbox")).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav.getByRole("link", { name: "Search" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(nav.getByRole("link", { name: "Import" })).toHaveCount(0);

  await nav.getByRole("link", { name: "Character" }).click();
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(
    page.getByRole("region", { name: "Import a character", exact: true }),
  ).toBeVisible();

  // The legacy top-level Import URL redirects into Character → Import.
  await page.goto("/#/import");
  await expect(page).toHaveURL(/#\/character$/);
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
});

test("preset-only browsing greys out character screens and routes them to Character", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await page.goto("/#/search");

  const nav = page.getByRole("navigation", { name: "Main" });
  for (const label of ["Sheet", "Talents", "Prodigies"]) {
    const link = nav.getByRole("link", { name: label });
    await expect(link).toHaveAttribute("href", "#/character");
    await expect(link).toHaveAttribute("data-preset-locked", "true");
  }
  await expect(nav.getByRole("link", { name: "Character" })).not.toHaveAttribute(
    "data-preset-locked",
    "true",
  );

  await nav.getByRole("link", { name: "Talents" }).click();
  await expect(page).toHaveURL(/#\/character$/);
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
});

test("an import row loads the character while Go to vault opens the vault", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);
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
  await page.addInitScript(() => {
    const target = window as Window & { __vaultOpens?: string[] };
    target.__vaultOpens = [];
    window.open = ((url?: string | URL | null) => {
      target.__vaultOpens?.push(String(url));
      return null;
    }) as typeof window.open;
  });

  const vaultRequests: string[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname === "/vault") vaultRequests.push(url.href);
  });

  await page.goto("/#/character");
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill("gleesus");
  await page.getByRole("button", { name: "Import", exact: true }).click();

  await expect(
    page.getByRole("heading", { name: "Characters for gleesus" }),
  ).toBeVisible();
  await expect(
    page.locator(".character-import__entry").filter({ hasText: "Debuffy" }).first(),
  ).toBeVisible();

  // The vault button opens the source page and does not load the row.
  await page.getByRole("button", { name: "Go to vault for Debuffy" }).click();
  expect(
    await page.evaluate(
      () => (window as Window & { __vaultOpens?: string[] }).__vaultOpens,
    ),
  ).toEqual([PLAYER_VAULT_URL]);
  expect(vaultRequests).toHaveLength(0);
  await expect(
    page.getByRole("button", { name: "Preset: Late Game" }),
  ).toBeVisible();

  // The row itself is the load affordance.
  await page.getByRole("button", { name: "Load Debuffy" }).click();
  await expect(
    page.getByRole("button", { name: /Character: Debuffy · level 13/ }),
  ).toBeVisible();
  await expect.poll(() => vaultRequests).toHaveLength(1);
});

test("selecting a preset with a loaded character asks to replace it and confirm switches", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);

  await importVault(page);

  await page.locator(".character-chip__trigger").click();
  await page
    .getByRole("group", { name: "Presets" })
    .getByRole("button", { name: "Late Game", exact: true })
    .click();

  const dialog = page.getByRole("dialog", { name: "Replace current character?" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Replace without saving" }).click();
  await expect(dialog).toBeHidden();

  await expect(
    page.getByRole("button", { name: "Preset: Late Game" }),
  ).toBeVisible();
  // Wave 10: applying a preset from the chip lands on Search.
  await expect(page.getByRole("searchbox")).toBeVisible();

  await page.locator('a[href="#/character"]:visible').first().click();
  await expect(
    page.getByRole("heading", { name: "Late preset", level: 2 }),
  ).toBeVisible();
});

test("Adept learns T_ADEPT on a loaded character and the snapshot reflects it", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockVault(page);
  await mockImages(page);
  const snapshotBodies: SnapshotBody[] = [];
  await page.route("**/builder/snapshot*", (route) => {
    const body = route.request().postDataJSON() as SnapshotBody;
    snapshotBodies.push(body);
    const learned = body.character.ops.some(
      (op) => op.op === "learn_talent" && op.id === "T_ADEPT",
    );
    return route.fulfill({
      json: learned ? snapshotWithAdept() : snapshotWithoutAdept(),
    });
  });

  await importVault(page);
  await expect
    .poll(() => snapshotBodies.length, { timeout: 10_000 })
    .toBeGreaterThan(0);

  await page.getByRole("link", { name: "Search" }).click();
  const adept = page.locator(".search-adept input");
  await expect(adept).toBeEnabled();
  await expect(adept).not.toBeChecked();
  await adept.check();

  await expect
    .poll(() =>
      snapshotBodies.some((body) =>
        body.character.ops.some(
          (op) => op.op === "learn_talent" && op.id === "T_ADEPT",
        ),
      ),
    )
    .toBe(true);
  await expect(adept).toBeChecked();

  // The refreshed snapshot reports the prodigy as known.
  await page.getByRole("link", { name: "Prodigies" }).click();
  const adeptRow = page
    .locator(".prodigies__row")
    .filter({ has: page.getByRole("heading", { name: "Adept", level: 4 }) });
  await expect(adeptRow.getByText("Known", { exact: true })).toBeVisible();
});

test("category advanced controls stay behind the overflow menu and open via keyboard", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);
  await mockTalentDescriptions(page);

  await importVault(page);
  await page.getByRole("link", { name: "Talents" }).click();
  await expect(page.getByRole("region", { name: "Talents" })).toBeVisible();

  // At rest only the summary is visible; advanced actions are not mounted.
  await expect(
    page.getByRole("menuitem", { name: "Set exact mastery" }),
  ).toHaveCount(0);
  await expect(page.getByText("Mastery +0.2", { exact: true })).toHaveCount(0);

  const trigger = page
    .getByRole("button", { name: /^More options for / })
    .first();
  await trigger.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("menu")).toBeVisible();
  await expect(
    page.getByRole("menuitem", { name: "Set exact mastery" }),
  ).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toBeHidden();
  await expect(trigger).toBeFocused();
});

test("the initially selected talent description renders without a list click", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockSnapshot(page);
  await mockVault(page);
  await mockImages(page);
  await mockTalentDescriptions(page);

  await importVault(page);
  await page.getByRole("link", { name: "Talents" }).click();
  await expect(page.getByRole("region", { name: "Talents" })).toBeVisible();

  // T_WING_BUFFET is the first key in the snapshot, so the tab selects and
  // renders it on mount without any list interaction.
  await expect(
    page
      .getByLabel("Talent description")
      .getByText("Initial wing buffet description."),
  ).toBeVisible();
  await expect(page.getByText("No description available.")).toHaveCount(0);
});

test("result and detail talent icons use the same image and stay stable", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockImages(page);

  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("fireflash");
  const row = page
    .locator(".results__row")
    .filter({ hasText: "T_FIREFLASH" })
    .first();
  const resultIcon = row.locator(".results__icon img");
  await expect(resultIcon).toHaveAttribute(
    "src",
    "/images/talents/fireflash.png",
  );

  await row.locator("button").first().click();
  const activeSection = page.locator(
    '.talent-category__talent[data-active="true"]',
  );
  const detailIcon = activeSection.locator(".talent-detail__icon img");
  await expect(detailIcon).toHaveAttribute(
    "src",
    "/images/talents/fireflash.png",
  );
  await expect(resultIcon).toHaveAttribute(
    "src",
    "/images/talents/fireflash.png",
  );
});

test("missing talent images fall back once on both result and detail icons", async ({
  page,
}) => {
  await mockBuilderApi(page);
  await mockImages(page);
  await page.route("**/images/talents/fireflash.png", (route) =>
    route.fulfill({ status: 404, contentType: "text/plain", body: "" }),
  );

  await page.goto("/#/search");
  await page.getByLabel("Find a talent or category").fill("fireflash");
  const row = page
    .locator(".results__row")
    .filter({ hasText: "T_FIREFLASH" })
    .first();
  const resultIcon = row.locator(".results__icon");
  await expect(resultIcon).toHaveText("F");
  await expect(resultIcon.locator("img")).toHaveCount(0);

  await row.locator("button").first().click();
  const activeSection = page.locator(
    '.talent-category__talent[data-active="true"]',
  );
  const detailIcon = activeSection.locator(".talent-detail__icon");
  await expect(detailIcon).toHaveText("F");
  await expect(detailIcon.locator("img")).toHaveCount(0);

  // The fallback does not flash back to a broken image on later renders.
  await page.waitForTimeout(200);
  await expect(resultIcon).toHaveText("F");
  await expect(detailIcon).toHaveText("F");
});
