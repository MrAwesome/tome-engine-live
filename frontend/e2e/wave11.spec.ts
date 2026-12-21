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
  mastery?: number;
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
  // Make the auto-selected talent the one with mocked mechanics, and include a
  // known `no_unlearn_last` talent so the protected state renders.
  snapshot.known.talents = { T_WING_BUFFET: 5, T_ARMOUR_TRAINING: 5 };
  return snapshot;
}

function refundableSnapshot(): TestSnapshot {
  const snapshot = defaultSnapshot();
  // Imported default is 1.3, so 1.5 is above the saved mastery.
  snapshot.known.categories["wild-gift/fire-drake"] = {
    known: true,
    mastery: 1.5,
  };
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
    if (op.op === "set_mastery" && op.id && typeof op.mastery === "number") {
      snapshot.known.categories[op.id] = {
        known: true,
        mastery: op.mastery,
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
    const name =
      id === "T_WING_BUFFET"
        ? "Wing Buffet"
        : id === "T_FIREFLASH"
          ? "Fireflash"
          : id.replace(/^T_/, "").replaceAll("_", " ");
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
      { timeout: 5_000 },
    )
    .catch(() => undefined);
  await page.waitForTimeout(150);
}

async function selectTalentsCategory(
  page: Page,
  categoryId: string,
): Promise<void> {
  await page.getByTestId(`talents-category-name-${categoryId}`).click();
  await expect(
    page.getByRole("complementary", { name: "Talent category" }),
  ).toBeVisible();
}

test("Wave 11 Talents desktop layout, stat rail, learned and protected tiles", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop screenshot only");
  await page.setViewportSize({ width: 1280, height: 720 });
  await setupTalents(page);

  // The stat column is the contract's narrow 9.5–10.5rem rail.
  const statsPanel = page.locator('[data-panel="stats"]');
  const statsBox = await statsPanel.boundingBox();
  expect(statsBox).not.toBeNull();
  expect(statsBox!.width).toBeGreaterThanOrEqual(150);
  expect(statsBox!.width).toBeLessThanOrEqual(172);

  // `current (base)` with no floating-point noise.
  const values = await page
    .locator('[data-testid^="stat-value-"]')
    .allTextContents();
  expect(values).toHaveLength(6);
  for (const value of values) {
    expect(value).toMatch(/^\d+(?:\.\d+)? \(\d+(?:\.\d+)?\)$/);
  }

  const learned = page.getByTestId("talents-talent-T_WING_BUFFET");
  await expect(learned).toHaveAttribute("data-learned", "true");
  await expect(learned).toHaveAttribute("data-state", "learned");
  await expect(learned.locator(".talents-tile__points")).toHaveText("5/5");

  // A known `no_unlearn_last` talent keeps its protection logically, but the
  // tile shows no note and no red border; the detail mechanics own the copy.
  const protectedTile = page.getByTestId("talents-talent-T_ARMOUR_TRAINING");
  await expect(protectedTile).toHaveAttribute("data-learned", "true");
  await expect(protectedTile).not.toHaveAttribute("data-protected");
  // 5/5 is a learned state even when the talent is protected.
  await expect(protectedTile).toHaveAttribute("data-state", "learned");
  await expect(
    page.getByTestId("talent-protected-T_ARMOUR_TRAINING"),
  ).toHaveCount(0);
  const protectedBorder = await protectedTile
    .locator(".talents-tile__icon-button")
    .evaluate((node) => getComputedStyle(node).borderColor);
  expect(protectedBorder).not.toBe("rgb(255, 125, 125)");

  // Level controls are centered while the step buttons stay full size.
  const controls = page.getByTestId("talents-level-controls");
  await expect(controls).toBeVisible();
  const layout = await controls.evaluate((node) => {
    const style = getComputedStyle(node);
    const steps = Array.from(
      node.querySelectorAll<HTMLButtonElement>(".talents-level__step"),
    );
    const rects = steps.map((step) => step.getBoundingClientRect());
    return {
      justifyContent: style.justifyContent,
      stepWidth: rects[0]?.width ?? 0,
      symmetric: Math.abs(rects[0]!.left - node.getBoundingClientRect().left - (node.getBoundingClientRect().right - rects[1]!.right)) < 1.5,
    };
  });
  expect(layout.justifyContent).toBe("center");
  expect(layout.stepWidth).toBeGreaterThanOrEqual(28);
  expect(layout.symmetric).toBe(true);

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-talents-desktop.png"),
  });
});

test("Wave 11 category detail shows mastery and refund controls", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop detail pane");
  await page.setViewportSize({ width: 1280, height: 720 });
  await setupTalents(page, refundableSnapshot());

  await selectTalentsCategory(page, "wild-gift/fire-drake");
  const pane = page.getByRole("complementary", { name: "Talent category" });
  await expect(pane.getByRole("heading", { name: /fire drake aspect/ })).toBeVisible();
  await expect(page.getByTestId("category-mastery-control")).toContainText(
    "1.5",
  );
  await expect(page.getByTestId("category-mastery-minus")).toBeEnabled();
  await expect(page.getByTestId("category-mastery-plus")).toBeDisabled();

  // The grid overflow menu still owns invest/refund/reset.
  await page
    .getByTestId("talents-overflow-wild-gift/fire-drake")
    .click();
  const menu = page.getByRole("menu");
  await expect(
    menu.getByRole("menuitem", { name: /^Refund cat point \(-0\.2\)$/ }),
  ).toBeVisible();
  await expect(
    menu.getByRole("menuitem", { name: /^Invest cat point \(\+0\.2\)$/ }),
  ).toHaveCount(0);
  await expect(
    menu.getByRole("menuitem", { name: /^Reset category$/ }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-category-detail.png"),
  });
});

test("Wave 11 talent context menu drops mastery and level radios", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop context menu");
  await setupTalents(page);

  await page.getByRole("button", { name: "More actions for Wing Buffet" }).click();
  const menu = page.getByRole("menu");
  await expect(menu).toBeVisible();
  await expect(menu.getByRole("menuitemradio")).toHaveCount(0);
  await expect(menu.getByText(/mastery|talent level/i)).toHaveCount(0);
  await expect(
    menu.getByRole("menuitem", { name: "Copy deep link" }),
  ).toBeVisible();
  await expect(
    menu.getByRole("menuitem", { name: "View in Search" }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
});

test("Wave 11 deep links round-trip between Talents and Search", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop navigation");

  await setupTalents(page);

  const go = (hash: string) =>
    page.evaluate((target) => {
      window.location.hash = target;
    }, hash);

  // Talents category deep link.
  await go("#/talents/category/wild-gift%2Ffire-drake");
  await expect(
    page.getByRole("complementary", { name: "Talent category" }),
  ).toBeVisible();
  await expect(
    page.getByTestId("talents-category-name-wild-gift/fire-drake"),
  ).toHaveAttribute("aria-current", "true");

  // Talents -> Search category. Search expands the category in Browse.
  await page
    .getByRole("button", { name: /More actions for .* category/ })
    .click();
  await page.getByRole("menuitem", { name: "View in Search" }).click();
  await expect(page).toHaveURL(
    /#\/search\/category\/(wild-gift%2Ffire-drake|wild-gift\/fire-drake)$/,
  );

  // Search talent link opens the shared category pane, whose category menu
  // navigates back to the Talents category route.
  await go("#/talent/T_FIREFLASH");
  await expect(page.getByRole("heading", { name: "Fireflash" })).toBeVisible();
  await page
    .getByRole("button", { name: /More actions for .* category/ })
    .click();
  await page.getByRole("menuitem", { name: "View in Talents page" }).click();
  await expect(page).toHaveURL(/#\/talents\/category\/spell\/fire$/);
  await expect(
    page.getByRole("complementary", { name: "Talent category" }),
  ).toBeVisible();

  // Talents talent deep link.
  await go("#/talents/talent/T_WING_BUFFET");
  await expect(page.getByRole("heading", { name: "Wing Buffet" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Talent details" }),
  ).toBeVisible();

  // Talents -> Search talent.
  await page
    .getByRole("button", { name: "More actions for Wing Buffet" })
    .click();
  await page.getByRole("menuitem", { name: "View in Search" }).click();
  await expect(page).toHaveURL(/#\/talent\/T_WING_BUFFET$/);
  await expect(page.getByRole("heading", { name: "Wing Buffet" })).toBeVisible();

  // Search -> Talents talent.
  await page
    .getByRole("button", { name: "More actions for Wing Buffet" })
    .click();
  await page.getByRole("menuitem", { name: "View in Talents page" }).click();
  await expect(page).toHaveURL(/#\/talents\/talent\/T_WING_BUFFET$/);
  await expect(
    page.getByRole("region", { name: "Talent details" }),
  ).toBeVisible();
});

test("Wave 11 mechanics order and effective-level label", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop detail panel");
  await page.setViewportSize({ width: 1280, height: 720 });
  await setupTalents(page);

  const mechanics = page.getByRole("region", { name: "Talent mechanics" });
  await expect(mechanics).toBeVisible();

  // Current raw level precedes the requirements, then the effective values.
  const text = await mechanics.innerText();
  expect(text.indexOf("Current raw level")).toBeGreaterThanOrEqual(0);
  expect(text.indexOf("Current raw level")).toBeLessThan(
    text.indexOf("- Level"),
  );
  expect(text.indexOf("- Level")).toBeLessThan(
    text.indexOf("Effective talent level:"),
  );
  expect(text.indexOf("Effective talent level:")).toBeLessThan(
    text.indexOf("Mode"),
  );

  await expect(
    mechanics.locator(".talent-detail__effective-levels-label"),
  ).toHaveText("Effective talent level:");
  await expect(mechanics.getByRole("group", { name: "Effective levels" })).toBeVisible();

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-mechanics-order.png"),
  });
});

test("Wave 11 Search icons, 28px previews, and Adept scope placement", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "desktop Search");
  await page.setViewportSize({ width: 1280, height: 720 });
  await mockBuilderApi(page);
  await page.goto("/#/search");
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toBeVisible();

  // Adept lives in the scope header, not the query header, and appears once.
  await expect(page.locator(".search-filters__action .search-adept")).toBeVisible();
  await expect(page.locator(".search-screen__header .search-adept")).toHaveCount(0);
  await expect(page.getByRole("checkbox", { name: "Adept" })).toHaveCount(1);

  // 28px previews keep lazy loading, async decoding, and explicit dimensions.
  const preview = page.locator(".browse-category__icon img").first();
  await expect(preview).toBeVisible();
  await expect(preview).toHaveAttribute("width", "28");
  await expect(preview).toHaveAttribute("height", "28");
  await expect(preview).toHaveAttribute("loading", "lazy");
  await expect(preview).toHaveAttribute("decoding", "async");
  await expect(preview).toHaveAttribute("src", /\/images\/talents\//);

  // Expand the first category: rows show a 40px icon before the name.
  await page.locator(".browse-category__toggle").first().click();
  const rowIcon = page.locator(".browse-talent__icon img").first();
  await expect(rowIcon).toBeVisible();
  await expect(rowIcon).toHaveAttribute("width", "40");
  await expect(rowIcon).toHaveAttribute("height", "40");
  await expect(rowIcon).toHaveAttribute("src", /\/images\/talents\//);

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-search-icons.png"),
  });

  // Opening a talent shows the shared category pane and its action menu.
  await page.getByRole("button", { name: /^Open / }).first().click();
  await expect(
    page.getByRole("complementary", { name: "Talent category" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: /More actions for .* category/ })
    .click();
  const menu = page.getByRole("menu");
  await expect(
    menu.getByRole("menuitem", { name: "Copy deep link" }),
  ).toBeVisible();
  await expect(
    menu.getByRole("menuitem", { name: "View in Talents page" }),
  ).toBeVisible();
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-search-category-menu.png"),
  });
});

test("Wave 11 mobile Talents and Search stay usable", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "mobile screenshot only");
  await page.setViewportSize({ width: 360, height: 640 });
  await setupTalents(page);

  // The 3x2 stat rail has no horizontal overflow.
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);

  const columns = await page
    .locator(".talents-stats")
    .evaluate((node) => getComputedStyle(node).gridTemplateColumns);
  expect(columns.split(" ")).toHaveLength(3);

  mkdirSync(screenshotDir, { recursive: true });
  await settleForScreenshot(page);
  await page.screenshot({
    path: path.join(screenshotDir, "w11-talents-mobile.png"),
    scale: "css",
  });

  // Search at 360px keeps the Adept control and category previews.
  await page.evaluate(() => {
    window.location.hash = "#/search";
  });
  await expect(
    page.getByRole("region", { name: "Category browser" }),
  ).toBeVisible();
  await expect(page.locator(".search-adept")).toBeVisible();
  const searchOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(searchOverflow).toBeLessThanOrEqual(1);
});
