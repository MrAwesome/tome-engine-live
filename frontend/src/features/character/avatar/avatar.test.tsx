import { fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import birthDolls from "../../../../../backend/data/birth_dolls.json";
import {
  buildAvatarLayers,
  buildImportedAvatarLayers,
  CharacterAvatar,
  classIconCandidates,
  DEFAULT_AVATAR_DOLLS,
  imagePackForSource,
  imagePackRoot,
  type AvatarDollData,
  type AvatarImagePack,
} from "./avatar";

const originalBase = import.meta.env.BASE_URL;
const originalImageBase = import.meta.env.VITE_IMAGE_BASE;

afterEach(() => {
  if (originalBase === undefined) {
    delete (import.meta.env as { BASE_URL?: string }).BASE_URL;
  } else {
    import.meta.env.BASE_URL = originalBase;
  }
  if (originalImageBase === undefined) {
    delete (import.meta.env as { VITE_IMAGE_BASE?: string }).VITE_IMAGE_BASE;
  } else {
    import.meta.env.VITE_IMAGE_BASE = originalImageBase;
  }
});

function imageSources(container: HTMLElement): string[] {
  return Array.from(container.querySelectorAll("img")).map(
    (image) => image.getAttribute("src") ?? "",
  );
}

function expectedPack(source: string): AvatarImagePack {
  const match = source.match(/(?:^|\/)game\/addons\/([^/]+)(?:\/|$)/);
  if (!match) return "tome";
  const shortName = match[1].replace(/^tome-/, "");
  return shortName === "ashes-urhrok" ? "ashes" : shortName.split("-")[0];
}

describe("CharacterAvatar", () => {
  it("stacks the Birther layers in layer_order for a Cornac Skirmisher", () => {
    const { container } = render(
      <CharacterAvatar
        race="Human"
        subrace="Cornac"
        characterClass="Skirmisher"
        sex="Male"
        label="Cornac Skirmisher"
      />,
    );

    expect(imageSources(container)).toEqual([
      "/images/gfx-tome/shockbolt/player/human_male/base_shadow_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/base_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/lower_body_03.png",
      "/images/gfx-tome/shockbolt/player/human_male/upper_body_29.png",
      "/images/gfx-tome/shockbolt/player/human_male/shotbag_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/right_hand_02_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/left_hand_10_01.png",
    ]);
    expect(container.firstElementChild).toHaveAttribute("role", "img");
    expect(container.firstElementChild).toHaveAttribute("aria-label", "Cornac Skirmisher");
  });

  it("uses the addon pack and race-specific base for a Doomelf", () => {
    const { container } = render(
      <CharacterAvatar
        race="Elf"
        subrace="Doomelf"
        characterClass="Alchemist"
        sex="Female"
        label="Doomelf Alchemist"
      />,
    );

    expect(imageSources(container)).toEqual([
      "/images/gfx-ashes/shockbolt/player/elf_female/base_shadow_01.png",
      "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
      "/images/gfx-ashes/shockbolt/player/elf_female/lower_body_01.png",
      "/images/gfx-ashes/shockbolt/player/elf_female/upper_body_34.png",
      "/images/gfx-ashes/shockbolt/player/elf_female/right_hand_08_01.png",
    ]);
  });

  it("resolves an orphan subrace such as Lich without a race entry", () => {
    const { container } = render(
      <CharacterAvatar race="Undead" subrace="Lich" label="Lich" />,
    );

    expect(imageSources(container)).toEqual([
      "/images/gfx-tome/shockbolt/player/skeleton/base_shadow_01.png",
      "/images/gfx-tome/shockbolt/player/skeleton/base_lich_01.png",
    ]);
  });

  it("omits underwear for nude, sexless races and keeps the same directory", () => {
    const layers = buildAvatarLayers({ race: "Undead", subrace: "Skeleton", sex: "Female" });

    expect(layers.map((layer) => layer.role)).toEqual(["shadow", "base"]);
    expect(layers[0]?.candidates[0]).toBe(
      "/images/gfx-tome/shockbolt/player/skeleton/base_shadow_01.png",
    );
  });

  it("falls back to the class icon when the race is unknown", () => {
    const { container } = render(
      <CharacterAvatar race="Martian" subrace="Alien" characterClass="Berserker" label="Alien" />,
    );

    expect(imageSources(container)).toEqual(["/images/class-icons/berserker_128_bg.png"]);
    fireEvent.error(container.querySelector("img") as HTMLImageElement);
    expect(imageSources(container)).toEqual(["/images/class-icons/berserker_32_bg.png"]);
    fireEvent.error(container.querySelector("img") as HTMLImageElement);
    expect(imageSources(container)).toEqual(["/images/class-icons/unknown_32_bg.png"]);
    fireEvent.error(container.querySelector("img") as HTMLImageElement);
    expect(imageSources(container)).toEqual([]);
  });

  it("hides a layer after every image pack 404s instead of showing a broken icon", () => {
    const { container } = render(
      <CharacterAvatar race="Human" subrace="Cornac" characterClass="Skirmisher" label="Skirmisher" />,
    );

    const first = container.querySelector("img");
    expect(first?.getAttribute("src")).toBe(
      "/images/gfx-tome/shockbolt/player/human_male/base_shadow_01.png",
    );

    fireEvent.error(first as HTMLImageElement);
    expect(container.querySelector("img")?.getAttribute("src")).toBe(
      "/images/gfx-ashes/shockbolt/player/human_male/base_shadow_01.png",
    );

    for (let attempt = 0; attempt < 4; attempt += 1) {
      fireEvent.error(container.querySelector("img") as HTMLImageElement);
    }

    expect(imageSources(container)).toEqual([
      "/images/gfx-tome/shockbolt/player/human_male/base_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/lower_body_03.png",
      "/images/gfx-tome/shockbolt/player/human_male/upper_body_29.png",
      "/images/gfx-tome/shockbolt/player/human_male/shotbag_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/right_hand_02_01.png",
      "/images/gfx-tome/shockbolt/player/human_male/left_hand_10_01.png",
    ]);
  });

  it("falls back to the class icon when more than 20% of the doll layers fail", () => {
    const { container } = render(
      <CharacterAvatar race="Human" subrace="Cornac" characterClass="Skirmisher" label="Skirmisher" />,
    );

    // 7 layers. One exhausted layer (14%) stays a hole; two (29%) replace the
    // whole doll with the class icon.
    for (let layer = 0; layer < 2; layer += 1) {
      for (let attempt = 0; attempt < 5; attempt += 1) {
        fireEvent.error(container.querySelector(".character-avatar__layer") as HTMLImageElement);
      }
    }

    expect(imageSources(container)).toEqual([
      "/images/class-icons/skirmisher_128_bg.png",
    ]);
    expect(container.querySelector(".character-avatar__fallback")).not.toBeNull();
  });

  it("resets a 404-exhausted layer when the character identity changes", () => {
    const { container, rerender } = render(
      <CharacterAvatar race="Human" subrace="Cornac" characterClass="Skirmisher" label="Skirmisher" />,
    );

    for (let attempt = 0; attempt < 5; attempt += 1) {
      fireEvent.error(container.querySelector("img") as HTMLImageElement);
    }
    expect(imageSources(container)).toHaveLength(6);

    rerender(
      <CharacterAvatar race="Elf" subrace="Shalore" characterClass="Skirmisher" label="Shalore" />,
    );

    expect(imageSources(container)).toHaveLength(7);
    expect(container.querySelector("img")?.getAttribute("src")).toBe(
      "/images/gfx-tome/shockbolt/player/elf_male/base_shadow_01.png",
    );
  });

  it("keeps the base layers when the class has no equipment or is unknown", () => {
    const known = buildAvatarLayers({
      race: "Human",
      subrace: "Cornac",
      characterClass: "Adventurer",
    });
    const unknown = buildAvatarLayers({
      race: "Human",
      subrace: "Cornac",
      characterClass: "Not a Class",
    });

    expect(known.map((layer) => layer.role)).toEqual([
      "shadow",
      "base",
      "body_lower",
      "body_upper",
    ]);
    expect(unknown.map((layer) => layer.role)).toEqual(known.map((layer) => layer.role));
    expect(buildAvatarLayers({ race: "Martian", subrace: "Alien" })).toEqual([]);
  });

  it("uses the projected class-icon slug instead of a derived one", () => {
    expect(classIconCandidates("Writhing One")[0]).toBe(
      "/images/class-icons/writhing_one_128_bg.png",
    );
  });

  it("resolves doll layers against VITE_IMAGE_BASE", () => {
    import.meta.env.VITE_IMAGE_BASE = "https://api.example.com/";
    const { container } = render(
      <CharacterAvatar race="Undead" subrace="Lich" label="Lich" />,
    );

    expect(imageSources(container)).toEqual([
      "https://api.example.com/images/gfx-tome/shockbolt/player/skeleton/base_shadow_01.png",
      "https://api.example.com/images/gfx-tome/shockbolt/player/skeleton/base_lich_01.png",
    ]);
  });

  it("uses stored vault layers instead of the race/class projection", () => {
    const layers = [
      "/images/gfx-tome/shockbolt/player/elf_female/base_shadow_01.png",
      "/images/gfx-ashes/shockbolt/player/elf_female/demonic_01.png",
      "/images/gfx-tome/shockbolt/player/elf_female/left_hand_10_01.png",
    ];
    const { container } = render(
      <CharacterAvatar
        race="Elf"
        subrace="Doomelf"
        characterClass="Wyrmic"
        sex="Female"
        layers={layers}
        label="Doomelf Wyrmic"
      />,
    );

    expect(imageSources(container)).toEqual(layers);
    expect(container.querySelectorAll(".character-avatar__layer")).toHaveLength(3);
  });

  it("rejects unsafe stored vault layers before rendering", () => {
    expect(
      buildImportedAvatarLayers([
        "/images/gfx-tome/shockbolt/player/human_male/base_01.png",
        "https://example.com/images/gfx-tome/nope.png",
        "/images/../secret.png",
      ]).map((layer) => layer.candidates[0]),
    ).toEqual(["/images/gfx-tome/shockbolt/player/human_male/base_01.png"]);
  });

  it("resolves class-icon fallbacks under a project-style BASE_URL", () => {
    import.meta.env.BASE_URL = "/tome-builder/";
    const { container } = render(
      <CharacterAvatar
        race="Martian"
        subrace="Alien"
        characterClass="Berserker"
        label="Alien"
      />,
    );

    expect(imageSources(container)).toEqual([
      "/tome-builder/images/class-icons/berserker_128_bg.png",
    ]);
  });

  it("supports a new addon image pack without hardcoded pack tables", () => {
    expect(
      imagePackForSource("game/addons/tome-newdlc/data/birth/races/new.lua"),
    ).toBe("newdlc");
    expect(imagePackRoot("newdlc")).toBe("/images/gfx-newdlc/shockbolt");

    const data: AvatarDollData = {
      ...DEFAULT_AVATAR_DOLLS,
      packs: ["tome", "newdlc"],
      races: {
        NewRace: {
          pack: "newdlc",
          subraces: {
            NewSubrace: {
              maleDir: "new_male",
              femaleDir: "new_female",
              nude: true,
              pack: "newdlc",
            },
          },
        },
      },
    };
    const layers = buildAvatarLayers({
      race: "NewRace",
      subrace: "NewSubrace",
      sex: "Male",
      data,
    });
    expect(layers[0]?.candidates).toEqual([
      "/images/gfx-newdlc/shockbolt/player/new_male/base_shadow_01.png",
      "/images/gfx-tome/shockbolt/player/new_male/base_shadow_01.png",
    ]);
  });
});

describe("DEFAULT_AVATAR_DOLLS projection", () => {
  it("matches layer_order and defaults from birth_dolls.json", () => {
    expect(DEFAULT_AVATAR_DOLLS.layerOrder).toEqual(birthDolls.layer_order);
    expect(DEFAULT_AVATAR_DOLLS.defaults).toEqual({
      shadow: birthDolls.defaults.shadow,
      base: birthDolls.defaults.base,
      lowerUnderwear: birthDolls.defaults.lower_underwear,
      upperUnderwear: birthDolls.defaults.upper_underwear,
      iconFallback: birthDolls.defaults.icon_fallback,
    });
  });

  it("matches every race_dolls subrace, including dirs, images and flags", () => {
    expect(Object.keys(DEFAULT_AVATAR_DOLLS.races).sort()).toEqual(
      Object.keys(birthDolls.race_dolls).sort(),
    );

    for (const [raceName, race] of Object.entries(birthDolls.race_dolls)) {
      const projectedRace = DEFAULT_AVATAR_DOLLS.races[raceName];
      expect(projectedRace, `${raceName} is missing from the projection`).toBeDefined();
      if (!projectedRace) continue;

      expect(Object.keys(projectedRace.subraces).sort(), raceName).toEqual(
        Object.keys(race.subraces).sort(),
      );

      for (const [subraceName, subrace] of Object.entries(race.subraces)) {
        const projected = projectedRace.subraces[subraceName];
        expect(projected, `${raceName}/${subraceName} is missing`).toBeDefined();
        if (!projected) continue;

        const context = `${raceName}/${subraceName}`;
        expect(projected.maleDir, context).toBe(subrace.moddable_tile.male);
        expect(projected.femaleDir, context).toBe(subrace.moddable_tile.female);
        expect(projected.base ?? DEFAULT_AVATAR_DOLLS.defaults.base, context).toBe(
          subrace.base_image,
        );
        expect(
          projected.lowerUnderwear ?? DEFAULT_AVATAR_DOLLS.defaults.lowerUnderwear,
          context,
        ).toBe(subrace.lower_underwear);
        expect(
          projected.upperUnderwear ?? DEFAULT_AVATAR_DOLLS.defaults.upperUnderwear,
          context,
        ).toBe(subrace.upper_underwear);
        expect(projected.headUnderwear ?? null, context).toBe(subrace.head_underwear);
        expect(Boolean(projected.nude), context).toBe(subrace.nude);
        expect(Boolean(projected.sexless), context).toBe(subrace.sexless);
        expect(projected.pack ?? projectedRace.pack ?? "tome", context).toBe(
          expectedPack(subrace.source),
        );
      }
    }
  });

  it("matches every orphan_subrace and its addon pack", () => {
    expect(Object.keys(DEFAULT_AVATAR_DOLLS.orphanSubraces).sort()).toEqual(
      Object.keys(birthDolls.orphan_subraces).sort(),
    );

    for (const [name, orphan] of Object.entries(birthDolls.orphan_subraces)) {
      const projected = DEFAULT_AVATAR_DOLLS.orphanSubraces[name];
      expect(projected, `${name} is missing from the projection`).toBeDefined();
      if (!projected) continue;

      expect(projected.maleDir, name).toBe(orphan.moddable_tile.male);
      expect(projected.femaleDir, name).toBe(orphan.moddable_tile.female);
      expect(projected.base ?? DEFAULT_AVATAR_DOLLS.defaults.base, name).toBe(
        orphan.base_image,
      );
      expect(
        projected.lowerUnderwear ?? DEFAULT_AVATAR_DOLLS.defaults.lowerUnderwear,
        name,
      ).toBe(orphan.lower_underwear);
      expect(
        projected.upperUnderwear ?? DEFAULT_AVATAR_DOLLS.defaults.upperUnderwear,
        name,
      ).toBe(orphan.upper_underwear);
      expect(projected.headUnderwear ?? null, name).toBe(orphan.head_underwear);
      expect(Boolean(projected.nude), name).toBe(orphan.nude);
      expect(Boolean(projected.sexless), name).toBe(orphan.sexless);
      expect(projected.pack ?? "tome", name).toBe(expectedPack(orphan.source));
    }
  });

  it("derives the ordered image pack list from birth_dolls.json sources", () => {
    const sources = [
      ...birthDolls.sources.race_files,
      ...birthDolls.sources.class_files,
      ...birthDolls.sources.attachments,
      ...birthDolls.sources.resolvers,
    ];
    const expected = Array.from(new Set(sources.map(expectedPack)));
    expect(DEFAULT_AVATAR_DOLLS.packs).toContain("tome");
    expect(new Set(DEFAULT_AVATAR_DOLLS.packs)).toEqual(new Set(["tome", ...expected]));
    expect(new Set(DEFAULT_AVATAR_DOLLS.packs).size).toBe(
      DEFAULT_AVATAR_DOLLS.packs.length,
    );
  });

  it("matches every class_equipment layer set and class_icons slug", () => {
    expect(Object.keys(DEFAULT_AVATAR_DOLLS.classes).sort()).toEqual(
      Object.keys(birthDolls.class_equipment).sort(),
    );
    expect(Object.keys(DEFAULT_AVATAR_DOLLS.classIcons).sort()).toEqual(
      Object.keys(birthDolls.class_icons).sort(),
    );

    for (const [name, equipment] of Object.entries(birthDolls.class_equipment)) {
      expect(DEFAULT_AVATAR_DOLLS.classes[name], name).toEqual(
        equipment.layers.map((layer) => ({ role: layer.role, file: layer.tile })),
      );
    }

    for (const [name, icon] of Object.entries(birthDolls.class_icons)) {
      expect(DEFAULT_AVATAR_DOLLS.classIcons[name], name).toBe(icon.slug);
    }
  });
});
