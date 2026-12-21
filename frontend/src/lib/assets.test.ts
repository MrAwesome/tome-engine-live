import { afterEach, describe, expect, it } from "vitest";

import { dollImageUrl, staticImageUrl } from "./assets";

const originalBase = import.meta.env.BASE_URL;
const originalImageBase = import.meta.env.VITE_IMAGE_BASE;

const mutableEnv = import.meta.env as Partial<
  Record<"BASE_URL" | "VITE_IMAGE_BASE", string>
>;

afterEach(() => {
  if (originalBase === undefined) {
    delete mutableEnv.BASE_URL;
  } else {
    mutableEnv.BASE_URL = originalBase;
  }
  if (originalImageBase === undefined) {
    delete mutableEnv.VITE_IMAGE_BASE;
  } else {
    mutableEnv.VITE_IMAGE_BASE = originalImageBase;
  }
});

describe("staticImageUrl", () => {
  it("uses the root base by default", () => {
    import.meta.env.BASE_URL = "/";
    expect(staticImageUrl("/images/talents/fireflash.png")).toBe(
      "/images/talents/fireflash.png",
    );
  });

  it("prefixes project-style base paths and tolerates missing slashes", () => {
    import.meta.env.BASE_URL = "/tome-builder/";
    expect(staticImageUrl("/images/class-icons/rogue_32_bg.png")).toBe(
      "/tome-builder/images/class-icons/rogue_32_bg.png",
    );
    expect(staticImageUrl("images/talents/flame.png")).toBe(
      "/tome-builder/images/talents/flame.png",
    );
  });

  it("normalizes a base without a trailing slash", () => {
    import.meta.env.BASE_URL = "/sub";
    expect(staticImageUrl("/images/talents/x.png")).toBe(
      "/sub/images/talents/x.png",
    );
  });
});

describe("dollImageUrl", () => {
  it("keeps the path same-origin when VITE_IMAGE_BASE is empty", () => {
    import.meta.env.VITE_IMAGE_BASE = "";
    expect(dollImageUrl("/images/gfx-tome/shockbolt/player/a.png")).toBe(
      "/images/gfx-tome/shockbolt/player/a.png",
    );
  });

  it("uses a custom backend origin and strips trailing slashes", () => {
    import.meta.env.VITE_IMAGE_BASE = "https://api.example.com/";
    expect(dollImageUrl("/images/gfx-ashes/shockbolt/player/a.png")).toBe(
      "https://api.example.com/images/gfx-ashes/shockbolt/player/a.png",
    );
  });

  it("adds a leading slash when the path has none", () => {
    import.meta.env.VITE_IMAGE_BASE = "https://api.example.com";
    expect(dollImageUrl("images/gfx-orcs/shockbolt/player/a.png")).toBe(
      "https://api.example.com/images/gfx-orcs/shockbolt/player/a.png",
    );
  });
});
