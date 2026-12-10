import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { mockBuilderApi } from "./support";

const fixtureDir = path.resolve(process.cwd(), "fixtures");
const screenshotDir = "/tmp/opencode";

const vault = readFileSync(path.join(fixtureDir, "vault-example.json"), "utf8");
const vaultJson = JSON.parse(vault) as { url: string };
const baseSnapshot = JSON.parse(
  readFileSync(path.join(fixtureDir, "snapshot-late.json"), "utf8"),
) as TestSnapshot;

const VAULT_URL = vaultJson.url;

// A valid 1x1 PNG so the shell's doll layers never show a broken image.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

interface TestSnapshot {
  context: {
    player: {
      stats?: Record<string, number>;
    };
  };
  known: {
    categories: Record<string, { known: boolean; mastery: number }>;
    talents: Record<string, number>;
  };
  pools: {
    stats: number;
    [key: string]: unknown;
  };
  [key: string]: unknown;
}

interface CharacterOp {
  op: string;
  id?: string;
  stat?: string;
  value?: number;
  field?: string;
}

interface SnapshotBody {
  character?: {
    ops?: CharacterOp[];
  };
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function defaultSnapshot(): TestSnapshot {
  const snapshot = clone(baseSnapshot);
  // Make the auto-selected talent the one with mocked mechanics.
  snapshot.known.talents = { T_WING_BUFFET: 5 };
  return snapshot;
}

function snapshotWithKnownCategory(
  categoryId: string,
  mastery = 1.3,
): TestSnapshot {
  const snapshot = defaultSnapshot();
  snapshot.known.categories[categoryId] = { known: true, mastery };
  return snapshot;
}

function applyOps(base: TestSnapshot, ops: CharacterOp[]): TestSnapshot {
  const snapshot = clone(base);
  for (const op of ops) {
    if (op.op === "set_stat" && op.field === "stats" && op.stat) {
      snapshot.context.player.stats = {
        ...(snapshot.context.player.stats ?? {}),
        [op.stat]: op.value as number,
      };
    }
  }
  return snapshot;
}

async function mockVault(page: Page): Promise<void> {
  // Must be the API path; `**/vault*` would also intercept the client module.
  await page.route(/\/vault(\?|$)/, (route) =>
    route.fulfill({ json: JSON.parse(vault) }),
  );
}

async function mockGfxImages(page: Page): Promise<void> {
  await page.route("**/images/gfx-*", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: PNG }),
  );
}

async function mockSnapshot(
  page: Page,
  base: TestSnapshot,
): Promise<SnapshotBody[]> {
  const requests: SnapshotBody[] = [];
  await page.route("**/builder/snapshot*", (route) => {
    const body = route.request().postDataJSON() as SnapshotBody;
    requests.push(body);
    return route.fulfill({
      json: applyOps(base, body.character?.ops ?? []),
    });
  });
  return requests;
}

async function mockTalentDescriptions(page: Page): Promise<void> {
  await page.route("http://localhost:4173/talents/*", (route) => {
    const id = decodeURIComponent(
      new URL(route.request().url()).pathname.split("/").pop() ?? "",
    );
    const name = id === "T_WING_BUFFET" ? "Wing Buffet" : id;
    const mechanics =
      id === "T_WING_BUFFET"
        ? {
            mode: "activated",
            points: 5,
            no_unlearn_last: true,
            require: [
              "Level 4, Willpower 28",
              "Level 5, Willpower 30",
              "Level 6, Willpower 32",
              "Level 7, Willpower 34",
              "Level 8, Willpower 36",
            ],
            multi_require: true,
            range:
              '<span class="talent-point talent-point-1">1</span>, ' +
              '<span class="talent-point talent-point-2">2</span>, ' +
              '<span class="talent-point talent-point-3">3</span>, ' +
              '<span class="talent-point talent-point-4">4</span>, ' +
              '<span class="talent-point talent-point-5">5</span>',
            cooldown:
              '<span class="talent-point talent-point-1">10</span>, ' +
              '<span class="talent-point talent-point-2">11</span>, ' +
              '<span class="talent-point talent-point-3">12</span>, ' +
              '<span class="talent-point talent-point-4">13</span>, ' +
              '<span class="talent-point talent-point-5">14</span>',
            cost:
              '<span class="talent-point talent-point-1">5</span>, ' +
              '<span class="talent-point talent-point-2">6</span>, ' +
              '<span class="talent-point talent-point-3">7</span>, ' +
              '<span class="talent-point talent-point-4">8</span>, ' +
              '<span class="talent-point talent-point-5">9</span> mana',
            use_speed: "Spell (100% of a turn)",
          }
        : {};
    return route.fulfill({
      json: {
        id,
        name,
        description: `<p>Description for ${name}.</p>`,
        ...mechanics,
      },
    });
  });
}

async function importVault(page: Page): Promise<void> {
  await page.goto("/#/character");
  await expect(page.getByRole("tab", { name: "Import" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page
    .getByPlaceholder("https://te4.org/characters/… or username")
    .fill(VAULT_URL);
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(
    page.getByRole("button", { name: /Character: Debuffy · level 13/ }),
  ).toBeVisible();
}

async function setupTalents(
  page: Page,
  snapshot: TestSnapshot = defaultSnapshot(),
): Promise<SnapshotBody[]> {
  await mockBuilderApi(page);
  await mockVault(page);
  await mockGfxImages(page);
  const snapshots = await mockSnapshot(page, snapshot);
  await mockTalentDescriptions(page);

  await importVault(page);
  await page.getByRole("link", { name: "Talents" }).click();
  await expect(page.getByRole("region", { name: "Talents" })).toBeVisible();
  return snapshots;
}

async function settleForScreenshot(page: Page): Promise<void> {
  await page
    .waitForFunction(
      () => Array.from(document.images).every((image) => image.complete),
      undefined,
      { timeout: 3_000 },
    )
    .catch(() => undefined);
  await page.waitForTimeout(100);
}

const STAT_ORDER = ["str", "dex", "con", "mag", "wil", "cun"];

test("class and generic panes follow the catalog generic flag", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop pane layout only");

  await setupTalents(page, snapshotWithKnownCategory("spell/undead-drake"));

  const classPanel = page.locator('[data-panel="class"]');
  const genericPanel = page.locator('[data-panel="generic"]');
  const drake = classPanel.getByTestId(
    "talents-category-spell/undead-drake",
  );
  await expect(drake).toBeVisible();
  await expect(drake).not.toHaveAttribute("data-unlearned", "true");
  await expect(
    genericPanel.getByTestId("talents-category-spell/undead-drake"),
  ).toHaveCount(0);

  // The generic-flagged category stays in Generic even though it is known.
  await expect(
    genericPanel.getByTestId("talents-category-technique/combat-training"),
  ).toBeVisible();
  await expect(
    classPanel.getByTestId("talents-category-technique/combat-training"),
  ).toHaveCount(0);
});

test("Talents chrome is reduced and the header copy is game-style", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop chrome check");

  await setupTalents(page);

  for (const selector of [
    ".talents-badge",
    ".talents-tile__steppers",
    ".talents-level__pips",
    ".talents-level__reason",
    ".talents-group__title",
    ".talents-panel__title",
    ".talents-pools",
    ".talents__pool-summary",
  ]) {
    await expect(page.locator(selector)).toHaveCount(0);
  }
  await expect(
    page.locator('[data-testid="talents-pools-summary"]'),
  ).toHaveCount(0);
  await expect(page.getByText("Stats & pools", { exact: true })).toHaveCount(0);

  const fireDrake = page.getByTestId(
    "talents-category-wild-gift/fire-drake",
  );
  const mastery = fireDrake.locator(".talents-category__mastery-value");
  await expect(mastery).toHaveText("×1.3");
  await expect(mastery).not.toContainText("Mastery");
  await expect(mastery).toHaveAttribute("aria-label", "Mastery ×1.3");

  await fireDrake
    .getByTestId("talents-overflow-wild-gift/fire-drake")
    .click();
  await expect(
    page.getByRole("menuitem", { name: /^Invest cat point \(\+0\.2\)$/ }),
  ).toBeVisible();
  await expect(page.getByText("Mastery +0.2", { exact: true })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menu")).toBeHidden();
});

test("stat rail follows game order and edits stats", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "fine-pointer stat controls");

  const snapshots = await setupTalents(page);

  const order = await page
    .locator('[data-testid^="stat-tile-"]')
    .evaluateAll((nodes) =>
      nodes.map((node) => node.getAttribute("data-testid")),
    );
  expect(order).toEqual(STAT_ORDER.map((stat) => `stat-tile-${stat}`));

  // W11: integral values render as `current (base)` from the imported vault.
  const baseStats: Record<string, string> = {
    str: "19",
    dex: "13.5",
    con: "12",
    mag: "20",
    wil: "39",
    cun: "22",
  };
  for (const stat of STAT_ORDER) {
    await expect(page.getByTestId(`stat-value-${stat}`)).toHaveText(
      `12 (${baseStats[stat]})`,
    );
  }

  await page.getByTestId("stat-row-str").hover();
  await expect(page.getByTestId("stat-detail")).toBeVisible();
  await expect(
    page.getByTestId("stat-detail").getByRole("heading", {
      name: "Strength",
    }),
  ).toBeVisible();
  await expect(page.getByTestId("stat-detail-description")).toContainText(
    "Strength defines your character's ability to apply physical force.",
  );

  // Desktop left-click adds and right-click removes through the stat row.
  await page.getByTestId("stat-tile-str").click();
  await expect(page.getByTestId("stat-value-str")).toHaveText("13 (19)");
  await page.getByTestId("stat-row-str").click({ button: "right" });
  await expect(page.getByTestId("stat-value-str")).toHaveText("12 (19)");

  await page.getByTestId("stat-row-str").hover();
  await page.getByTestId("stat-level-plus").click();
  await expect(page.getByTestId("stat-value-str")).toHaveText("13 (19)");
  await page.getByTestId("stat-level-minus").click();
  await expect(page.getByTestId("stat-value-str")).toHaveText("12 (19)");

  const statOps = snapshots
    .flatMap((body) => body.character?.ops ?? [])
    .filter((op) => op.op === "set_stat");
  expect(statOps).toEqual(
    expect.arrayContaining([
      { op: "set_stat", stat: "str", value: 13, field: "stats" },
      { op: "set_stat", stat: "str", value: 12, field: "stats" },
    ]),
  );

  mkdirSync(screenshotDir, { recursive: true });
  await page.getByTestId("stat-row-str").hover();
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w9-talents-stat-detail.png"),
  });
});

test("coarse stat rail opens the detail and adds from the footer", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "coarse pointer only");

  const snapshots = await setupTalents(page);

  await expect(page.getByTestId("stat-detail")).toHaveCount(0);
  await page.getByTestId("stat-tile-str").tap();
  await expect(page.getByTestId("stat-detail")).toBeVisible();
  await expect(
    page.getByTestId("stat-detail").getByRole("heading", {
      name: "Strength",
    }),
  ).toBeVisible();
  await expect(page.getByTestId("stat-detail-description")).toContainText(
    "Strength defines your character's ability to apply physical force.",
  );

  await page.getByRole("button", { name: "Stats", exact: true }).click();
  await page.getByTestId("stat-add-str").click();
  await expect(page.getByTestId("stat-value-str")).toHaveText("13 (19)");

  const statOps = snapshots
    .flatMap((body) => body.character?.ops ?? [])
    .filter((op) => op.op === "set_stat");
  expect(statOps).toContainEqual({
    op: "set_stat",
    stat: "str",
    value: 13,
    field: "stats",
  });

  mkdirSync(screenshotDir, { recursive: true });
  await page.getByRole("button", { name: "Stats", exact: true }).click();
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w9-talents-mobile.png"),
    scale: "css",
  });
});

test("mechanics group requirements and bold the current level", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop detail panel");

  await setupTalents(page);

  const mechanics = page.getByRole("region", { name: "Talent mechanics" });
  await expect(mechanics).toBeVisible();
  await expect(mechanics).toHaveClass(/talent-detail__mechanics--raw-5/);

  const requirements = mechanics.getByRole("list", { name: "Requirements" });
  const lines = requirements.getByRole("listitem");
  await expect(lines).toHaveCount(2);
  await expect(lines.nth(0)).toHaveText("- Level 4, 5, 6, 7, 8");
  await expect(lines.nth(0).locator("strong")).toHaveText("8");
  await expect(lines.nth(1)).toHaveText(
    "- Willpower 28, 30, 32, 34, 36",
  );
  await expect(lines.nth(1).locator("strong")).toHaveText("36");
  await expect(requirements.locator("strong")).toHaveCount(2);
  await expect(
    mechanics.getByRole("heading", { name: "Requirements" }),
  ).toHaveCount(0);

  const effectiveLevels = mechanics.getByRole("group", {
    name: "Effective levels",
  });
  // W11: the group carries the “Effective talent level:” label on the left.
  await expect(
    effectiveLevels.locator(".talent-detail__effective-levels-label"),
  ).toHaveText("Effective talent level:");
  await expect(
    effectiveLevels.locator(".talent-detail__effective-level-values"),
  ).toHaveText("1.3, 2.6, 3.9, 5.2, 6.5");
  await expect(page.getByTestId("talent-effective-level-5")).toHaveAttribute(
    "data-current",
    "true",
  );
  await expect(
    page.getByTestId("talent-effective-level-5").locator("strong"),
  ).toHaveText("6.5");
  await expect(
    page.getByTestId("talent-effective-level-4"),
  ).not.toHaveAttribute("data-current");

  for (const [label, current] of [
    ["Range", "5"],
    ["Cooldown", "14"],
    ["Cost", "9"],
  ] as const) {
    const value = mechanics
      .locator(".talent-detail__mechanic")
      .filter({ hasText: label })
      .locator(".talent-detail__mechanic-value");
    await expect(value).toHaveAttribute("data-multi", "true");
    await expect(value.locator(".talent-point-5")).toHaveText(current);
    const weights = await value.evaluate((node) => {
      const currentPoint = node.querySelector(".talent-point-5");
      const otherPoint = node.querySelector(".talent-point-4");
      return {
        current: currentPoint
          ? getComputedStyle(currentPoint).fontWeight
          : null,
        other: otherPoint ? getComputedStyle(otherPoint).fontWeight : null,
      };
    });
    expect(weights.current).toBe("700");
    expect(weights.other).not.toBe("700");
  }

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w9-mechanics.png"),
  });
});

test("captures the desktop Talents layout", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop screenshot only");

  await page.setViewportSize({ width: 1280, height: 720 });
  await setupTalents(page);

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w9-talents-desktop.png"),
  });
});
