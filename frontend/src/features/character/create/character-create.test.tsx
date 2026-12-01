import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import catalogJson from "../../../../fixtures/catalog.json";
import type { Catalog, RandomCharacter } from "../../../lib/types";
import { CharacterCreate } from "./character-create";
import type { CreateCharacterRequest } from "./form";

const catalog = catalogJson as unknown as Catalog;

const initial: RandomCharacter = {
  race: "Human",
  subrace: "Cornac",
  class: "Warrior",
  subclass: "Bulwark",
  sex: "Female",
  name: "Initial Name",
  campaign: "Maj'Eyal",
  difficulty: "Normal",
  permadeath: "Adventure",
};

const serverRoll: RandomCharacter = {
  race: "Orc",
  subrace: "Orc",
  class: "Defiler",
  subclass: "Reaver",
  sex: "Male",
  name: "Server Name",
  campaign: "Maj'Eyal",
  difficulty: "Normal",
  permadeath: "Adventure",
};

function catalogWithOrcOptions(): Catalog {
  return {
    ...catalog,
    campaigns: catalog.campaigns.map((entry) =>
      entry.id === "Orcs"
        ? {
            ...entry,
            difficulties: ["Easy", "Insane"],
            permadeaths: ["Exploration", "Roguelike"],
          }
        : entry,
    ),
  };
}

function lastRequest(onCreate: ReturnType<typeof vi.fn>): CreateCharacterRequest {
  const request = onCreate.mock.calls.at(-1)?.[0];
  if (!request) throw new Error("expected an onCreate request");
  return request as CreateCharacterRequest;
}

describe("CharacterCreate", () => {
  it("pre-selects a random combo with labelled controls", () => {
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Character name")).toHaveValue("Initial Name");
    expect(screen.getByLabelText("Campaign")).toHaveValue("Maj'Eyal");
    expect(screen.getByLabelText("Difficulty")).toHaveValue("Normal");
    expect(screen.getByLabelText("Permadeath")).toHaveValue("Adventure");
    expect(screen.getByLabelText("Race")).toHaveValue("Cornac");
    expect(screen.getByLabelText("Class")).toHaveValue("Bulwark");
    expect(screen.getByLabelText("Sex")).toHaveValue("Female");
    expect(screen.queryByLabelText("Subrace")).toBeNull();
    expect(screen.queryByLabelText("Subclass")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Review the rolled character",
    );
  });

  it("groups race and class options by Birther superclass", () => {
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={vi.fn()}
      />,
    );

    const race = screen.getByLabelText("Race");
    const raceGroups = Array.from(race.querySelectorAll("optgroup"));
    expect(raceGroups.map((group) => group.getAttribute("label"))).toContain(
      "Human",
    );
    expect(
      raceGroups.map((group) => group.getAttribute("label")),
    ).not.toContain("Tutorial Human");

    const human = race.querySelector('optgroup[label="Human"]');
    expect(
      Array.from(human?.querySelectorAll("option") ?? []).map(
        (option) => option.textContent,
      ),
    ).toEqual(["Cornac", "Higher"]);

    const characterClass = screen.getByLabelText("Class");
    const classGroups = Array.from(characterClass.querySelectorAll("optgroup"));
    const labels = classGroups.map((group) => group.getAttribute("label"));
    expect(labels).toContain("Adventurer");
    expect(labels).toContain("Warrior");
    expect(labels).not.toContain("None");
    expect(labels).not.toContain("Tutorial Adventurer");

    const adventurer = characterClass.querySelector(
      'optgroup[label="Adventurer"]',
    );
    expect(
      Array.from(adventurer?.querySelectorAll("option") ?? []).map(
        (option) => option.textContent,
      ),
    ).toEqual(["Adventurer", "Wanderer"]);
  });

  it("updates race and class pairs from one grouped selection", () => {
    const onCreate = vi.fn();
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={onCreate}
      />,
    );

    fireEvent.change(screen.getByLabelText("Race"), {
      target: { value: "Skeleton" },
    });
    fireEvent.change(screen.getByLabelText("Class"), {
      target: { value: "Wanderer" },
    });

    expect(screen.getByLabelText("Race")).toHaveValue("Skeleton");
    expect(screen.getByLabelText("Class")).toHaveValue("Wanderer");

    fireEvent.click(screen.getByRole("button", { name: "Create character" }));

    const request = lastRequest(onCreate);
    expect(request.kind).toBe("new");
    if (request.kind !== "new") throw new Error("expected a new request");
    expect(request.input.identity).toEqual({
      race: "Undead",
      subrace: "Skeleton",
      class: "Adventurer",
      subclass: "Wanderer",
      sex: "Female",
    });
  });

  it("clamps difficulty and permadeath when the campaign changes", () => {
    const onCreate = vi.fn();
    render(
      <CharacterCreate
        catalog={catalogWithOrcOptions()}
        initialRandom={initial}
        onCreate={onCreate}
      />,
    );

    fireEvent.change(screen.getByLabelText("Campaign"), {
      target: { value: "Orcs" },
    });

    expect(screen.getByLabelText("Difficulty")).toHaveValue("Easy");
    expect(screen.getByLabelText("Permadeath")).toHaveValue("Exploration");

    fireEvent.change(screen.getByLabelText("Difficulty"), {
      target: { value: "Insane" },
    });
    fireEvent.change(screen.getByLabelText("Permadeath"), {
      target: { value: "Roguelike" },
    });

    expect(screen.getByLabelText("Difficulty")).toHaveValue("Insane");
    expect(screen.getByLabelText("Permadeath")).toHaveValue("Roguelike");

    fireEvent.click(screen.getByRole("button", { name: "Create character" }));

    const request = lastRequest(onCreate);
    expect(request.kind).toBe("new");
    if (request.kind !== "new") throw new Error("expected a new request");
    expect(request.input.campaign).toEqual({
      world: "Orcs",
      difficulty: "Insane",
      permadeath: "Roguelike",
    });
  });

  it("rerolls the combo through the injected loader and keeps the name", async () => {
    const loadRandom = vi.fn(async () => serverRoll);
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        loadRandom={loadRandom}
        onCreate={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Reroll combo" }));

    await waitFor(() =>
      expect(screen.getByLabelText("Race")).toHaveValue("Orc"),
    );
    expect(screen.getByLabelText("Class")).toHaveValue("Reaver");
    expect(screen.getByLabelText("Sex")).toHaveValue("Male");
    expect(screen.getByLabelText("Character name")).toHaveValue("Initial Name");
    expect(loadRandom).toHaveBeenCalledWith("Maj'Eyal");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Rolled Orc Defiler.",
    );
  });

  it("rerolls only the name with the injected RNG", () => {
    const rng = vi
      .fn()
      .mockReturnValueOnce(0)
      .mockReturnValueOnce(0)
      .mockReturnValueOnce(0)
      .mockReturnValue(0.5);

    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        rng={rng}
        onCreate={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Reroll name" }));
    expect(screen.getByLabelText("Character name")).toHaveValue("Aead");
    expect(screen.getByLabelText("Class")).toHaveValue("Bulwark");

    fireEvent.click(screen.getByRole("button", { name: "Reroll name" }));
    expect(screen.getByLabelText("Character name")).not.toHaveValue("Aead");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Rolled a new name.",
    );
  });

  it("emits a store-compatible new-character request", () => {
    const onCreate = vi.fn();
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={onCreate}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Create character" }));

    const request = lastRequest(onCreate);
    expect(request.kind).toBe("new");
    if (request.kind !== "new") throw new Error("expected a new request");
    expect(request.input.name).toBe("Initial Name");
    expect(request.input.identity).toEqual(initialIdentity());
    expect(request.input.level).toBe(1);
    expect(request.input.base?.talents?.T_ARMOUR_TRAINING).toBe(2);
    expect(request.input.engine?.version).toBe("1.7.6");
    expect(screen.getByRole("status")).toHaveTextContent(
      "Created Initial Name.",
    );
  });

  it("emits a preset request for the preset path", () => {
    const onCreate = vi.fn();
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={onCreate}
      />,
    );

    fireEvent.click(screen.getByRole("radio", { name: "Preset template" }));
    fireEvent.click(screen.getByRole("radio", { name: "Late Game" }));
    fireEvent.click(screen.getByLabelText("Adept preset"));
    fireEvent.click(screen.getByRole("button", { name: "Materialise preset" }));

    const request = lastRequest(onCreate);
    expect(request.kind).toBe("preset");
    if (request.kind !== "preset") {
      throw new Error("expected a preset request");
    }
    expect(request.input.preset).toBe("late");
    expect(request.input.adept).toBe(true);
    expect(request.input.identity).toEqual(initialIdentity());
    expect(screen.getByRole("status")).toHaveTextContent(
      "Materialised the late preset.",
    );
  });

  it("blocks submission until the name is not blank", () => {
    const onCreate = vi.fn();
    render(
      <CharacterCreate
        catalog={catalog}
        initialRandom={initial}
        onCreate={onCreate}
      />,
    );

    fireEvent.change(screen.getByLabelText("Character name"), {
      target: { value: "   " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create character" }));

    expect(onCreate).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Enter a character name first.",
    );
  });
});

function initialIdentity() {
  return {
    race: "Human",
    subrace: "Cornac",
    class: "Warrior",
    subclass: "Bulwark",
    sex: "Female",
  };
}
