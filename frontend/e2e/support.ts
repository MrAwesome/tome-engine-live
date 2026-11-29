import { readFileSync } from "node:fs";
import path from "node:path";

import type { Page } from "@playwright/test";

const fixtureDir = path.resolve(process.cwd(), "fixtures");

function readFixture<T>(name: string): T {
  return JSON.parse(readFileSync(path.join(fixtureDir, name), "utf8")) as T;
}

interface MockPresetIndex {
  preset: string;
  adept: boolean;
  categories: unknown[];
  [key: string]: unknown;
}

export const catalog = readFixture<Record<string, unknown>>("catalog.json");
const baseIndex = readFixture<MockPresetIndex>("preset-late.json");
const spellFire = readFixture<Record<string, unknown>>(
  "preset-late-category-spell-fire.json",
);

function indexFor(context: string): MockPresetIndex {
  return {
    ...baseIndex,
    preset: context.replace(/-adept$/, ""),
    adept: context.endsWith("-adept"),
  };
}

/** Mock every builder endpoint the shell needs; no Python worker involved. */
export async function mockBuilderApi(page: Page): Promise<void> {
  await page.route("**/builder/catalog*", async (route) => {
    await route.fulfill({ json: catalog });
  });

  await page.route("**/builder/presets/*/index.json*", async (route) => {
    const match = route.request().url().match(/presets\/([^/]+)\/index\.json/);
    await route.fulfill({ json: indexFor(match?.[1] ?? "early") });
  });

  await page.route("**/builder/presets/*/category/*.json*", async (route) => {
    const url = route.request().url();
    const context = url.match(/presets\/([^/]+)\//)?.[1] ?? "early";
    const slug = url.match(/category\/([^/?]+)\.json/)?.[1];
    if (slug === "spell-fire") {
      const document = JSON.parse(JSON.stringify(spellFire)) as {
        talents: Array<{ id: string; description: string }>;
      };
      if (context.startsWith("late")) {
        const talent = document.talents.find((entry) => entry.id === "T_FIREFLASH");
        if (talent) {
          talent.description = talent.description.replace(
            /doing [0-9.]+ fire damage/,
            "doing 999.99 fire damage",
          );
        }
      }
      await route.fulfill({ json: document });
      return;
    }
    await route.fulfill({
      json: {
        ...spellFire,
        category: {
          ...(spellFire.category as Record<string, unknown>),
          id: slug ?? "unknown",
          name: slug ?? "unknown",
          talentIds: [],
        },
        talents: [],
      },
    });
  });
}
