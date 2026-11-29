/**
 * Character creation screen: new random character or preset template (T2.6).
 *
 * The component owns form state only. It emits a store-compatible request and
 * never mutates the T2.2 store directly; hosts wire
 * `materialiseCreateRequest(store, request)` to the callback.
 */

import { useId, useState, type FormEvent } from "react";

import type {
  Campaign,
  Catalog,
  PresetId,
  RandomCharacter,
} from "../../../lib/types";
import {
  applyRandom,
  buildCreateRequest,
  classNames,
  createFormState,
  raceNames,
  rerollName,
  subclassNames,
  subraceNames,
  setAdept,
  setCampaign,
  setClass,
  setDifficulty,
  setMode,
  setName,
  setPermadeath,
  setPreset,
  setRace,
  setSex,
  setSubclass,
  setSubrace,
  type CharacterFormState,
  type CreateCharacterRequest,
  type CreateMode,
} from "./form";
import {
  campaignOptions,
  difficultyOptions,
  permadeathOptions,
  randomCharacter,
  type RandomSource,
} from "./random";
import "./character-create.css";

export type RandomCharacterLoader = (
  campaign: Campaign,
) => Promise<RandomCharacter>;

export interface CharacterCreateProps {
  catalog: Catalog;
  /** Host applies this through `materialiseCreateRequest`. */
  onCreate: (request: CreateCharacterRequest) => void;
  /** Optional server-backed roll for the Reroll combo action. */
  loadRandom?: RandomCharacterLoader;
  /** Deterministic first combo, useful for tests and draft recovery. */
  initialRandom?: RandomCharacter;
  /** Optional RNG shared by the client roll and name reroll. */
  rng?: RandomSource;
  initialMode?: CreateMode;
  initialPreset?: PresetId;
  initialAdept?: boolean;
  className?: string;
}

type StatusTone = "info" | "success" | "error";

interface StatusMessage {
  tone: StatusTone;
  message: string;
}

const INITIAL_STATUS: StatusMessage = {
  tone: "info",
  message: "Review the rolled character, then create it.",
};

function errorMessage(error: unknown): string {
  return error instanceof Error && error.message
    ? error.message
    : "unknown error";
}

function joinClassNames(...values: Array<string | undefined>): string {
  return values.filter(Boolean).join(" ");
}

export function CharacterCreate({
  catalog,
  onCreate,
  loadRandom,
  initialRandom,
  rng = Math.random,
  initialMode,
  initialPreset,
  initialAdept,
  className,
}: CharacterCreateProps) {
  const baseId = useId();
  const headingId = `${baseId}-heading`;
  const modeName = `${baseId}-mode`;
  const presetName = `${baseId}-preset`;
  const [form, setForm] = useState<CharacterFormState>(() =>
    createFormState(catalog, {
      random: initialRandom,
      rng,
      mode: initialMode,
      preset: initialPreset,
      adept: initialAdept,
    }),
  );
  const [status, setStatus] = useState<StatusMessage>(INITIAL_STATUS);
  const [busy, setBusy] = useState(false);

  const update = (change: (current: CharacterFormState) => CharacterFormState) => {
    setForm((current) => change(current));
  };

  const rerollCombo = async () => {
    setBusy(true);
    setStatus({ tone: "info", message: "Rolling a new race and class…" });

    try {
      const rolled = loadRandom
        ? await loadRandom(form.campaign.world)
        : randomCharacter(catalog, { campaign: form.campaign.world, rng });
      update((current) =>
        applyRandom(current, catalog, rolled, { keepName: true }),
      );
      setStatus({
        tone: "success",
        message: `Rolled ${rolled.race} ${rolled.class}.`,
      });
    } catch (error) {
      setStatus({
        tone: "error",
        message: `Random roll failed: ${errorMessage(error)}`,
      });
    } finally {
      setBusy(false);
    }
  };

  const rollName = () => {
    update((current) => rerollName(current, rng));
    setStatus({ tone: "success", message: "Rolled a new name." });
  };

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!form.name.trim()) {
      setStatus({ tone: "error", message: "Enter a character name first." });
      return;
    }

    const request = buildCreateRequest(catalog, form);
    try {
      onCreate(request);
      setStatus({
        tone: "success",
        message:
          request.kind === "preset"
            ? `Materialised the ${form.preset} preset.`
            : `Created ${request.input.name}.`,
      });
    } catch (error) {
      setStatus({
        tone: "error",
        message: `Could not create the character: ${errorMessage(error)}`,
      });
    }
  };

  const identity = form.identity;

  return (
    <section
      className={joinClassNames("character-create", className)}
      aria-labelledby={headingId}
      aria-busy={busy || undefined}
    >
      <header className="character-create__header">
        <h2 id={headingId} className="character-create__title">
          Create a character
        </h2>
        <p className="character-create__lead">
          Start from a random legal combination, adjust it, or materialise a
          preset template.
        </p>
      </header>

      <fieldset className="character-create__group">
        <legend className="character-create__legend">Creation path</legend>
        <div className="character-create__choices">
          <label className="character-create__choice">
            <input
              type="radio"
              name={modeName}
              value="new"
              checked={form.mode === "new"}
              onChange={() => update((current) => setMode(current, "new"))}
            />
            <span>New character</span>
          </label>
          <label className="character-create__choice">
            <input
              type="radio"
              name={modeName}
              value="preset"
              checked={form.mode === "preset"}
              onChange={() => update((current) => setMode(current, "preset"))}
            />
            <span>Preset template</span>
          </label>
        </div>
      </fieldset>

      <form className="character-create__form" onSubmit={submit} noValidate>
        <div className="character-create__preview" role="group" aria-label="Selected character">
          <p className="character-create__preview-name">{form.name || "Unnamed"}</p>
          <p className="character-create__preview-line">
            {identity.race} {identity.subrace} · {identity.class}{" "}
            {identity.subclass} · {identity.sex}
          </p>
        </div>

        <div className="character-create__rolls">
          <button
            type="button"
            className="character-create__button"
            disabled={busy}
            onClick={rerollCombo}
          >
            Reroll combo
          </button>
          <button
            type="button"
            className="character-create__button"
            disabled={busy}
            onClick={rollName}
          >
            Reroll name
          </button>
        </div>

        <div className="character-create__field">
          <label className="character-create__label" htmlFor={`${baseId}-name`}>
            Character name
          </label>
          <input
            id={`${baseId}-name`}
            className="character-create__input"
            type="text"
            required
            autoComplete="off"
            value={form.name}
            onChange={(event) => {
              const value = event.currentTarget.value;
              update((current) => setName(current, value));
            }}
          />
        </div>

        <fieldset className="character-create__group">
          <legend className="character-create__legend">Campaign</legend>

          <div className="character-create__field">
            <label className="character-create__label" htmlFor={`${baseId}-campaign`}>
              Campaign
            </label>
            <select
              id={`${baseId}-campaign`}
              className="character-create__select"
              value={form.campaign.world}
              onChange={(event) => {
                const world = event.currentTarget.value as Campaign;
                update((current) => setCampaign(current, catalog, world));
              }}
            >
              {campaignOptions(catalog).map((option) => (
                <option key={option.id} value={option.id}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label
              className="character-create__label"
              htmlFor={`${baseId}-difficulty`}
            >
              Difficulty
            </label>
            <select
              id={`${baseId}-difficulty`}
              className="character-create__select"
              value={form.campaign.difficulty}
              onChange={(event) => {
                const value = event.currentTarget.value;
                update((current) => setDifficulty(current, value));
              }}
            >
              {difficultyOptions(catalog, form.campaign.world).map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label
              className="character-create__label"
              htmlFor={`${baseId}-permadeath`}
            >
              Permadeath
            </label>
            <select
              id={`${baseId}-permadeath`}
              className="character-create__select"
              value={form.campaign.permadeath}
              onChange={(event) => {
                const value = event.currentTarget.value;
                update((current) => setPermadeath(current, value));
              }}
            >
              {permadeathOptions(catalog, form.campaign.world).map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </div>
        </fieldset>

        <fieldset className="character-create__group">
          <legend className="character-create__legend">Identity</legend>

          <div className="character-create__field">
            <label className="character-create__label" htmlFor={`${baseId}-race`}>
              Race
            </label>
            <select
              id={`${baseId}-race`}
              className="character-create__select"
              value={form.identity.race}
              onChange={(event) => {
                const race = event.currentTarget.value;
                update((current) => setRace(current, catalog, race));
              }}
            >
              {raceNames(catalog).map((race) => (
                <option key={race} value={race}>
                  {race}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label
              className="character-create__label"
              htmlFor={`${baseId}-subrace`}
            >
              Subrace
            </label>
            <select
              id={`${baseId}-subrace`}
              className="character-create__select"
              value={form.identity.subrace}
              onChange={(event) => {
                const subrace = event.currentTarget.value;
                update((current) => setSubrace(current, subrace));
              }}
            >
              {subraceNames(catalog, form.identity.race).map((subrace) => (
                <option key={subrace} value={subrace}>
                  {subrace}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label className="character-create__label" htmlFor={`${baseId}-class`}>
              Class
            </label>
            <select
              id={`${baseId}-class`}
              className="character-create__select"
              value={form.identity.class}
              onChange={(event) => {
                const className = event.currentTarget.value;
                update((current) => setClass(current, catalog, className));
              }}
            >
              {classNames(catalog).map((characterClass) => (
                <option key={characterClass} value={characterClass}>
                  {characterClass}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label
              className="character-create__label"
              htmlFor={`${baseId}-subclass`}
            >
              Subclass
            </label>
            <select
              id={`${baseId}-subclass`}
              className="character-create__select"
              value={form.identity.subclass}
              onChange={(event) => {
                const subclass = event.currentTarget.value;
                update((current) => setSubclass(current, subclass));
              }}
            >
              {subclassNames(catalog, form.identity.class).map((subclass) => (
                <option key={subclass} value={subclass}>
                  {subclass}
                </option>
              ))}
            </select>
          </div>

          <div className="character-create__field">
            <label className="character-create__label" htmlFor={`${baseId}-sex`}>
              Sex
            </label>
            <select
              id={`${baseId}-sex`}
              className="character-create__select"
              value={form.identity.sex}
              onChange={(event) => {
                const sex = event.currentTarget.value as "Male" | "Female";
                update((current) => setSex(current, sex));
              }}
            >
              <option value="Female">Female</option>
              <option value="Male">Male</option>
            </select>
          </div>
        </fieldset>

        {form.mode === "preset" ? (
          <fieldset className="character-create__group">
            <legend className="character-create__legend">Preset tier</legend>
            <div className="character-create__choices">
              {(["early", "mid", "late"] as const).map((preset) => (
                <label key={preset} className="character-create__choice">
                  <input
                    type="radio"
                    name={presetName}
                    value={preset}
                    checked={form.preset === preset}
                    onChange={() => update((current) => setPreset(current, preset))}
                  />
                  <span>
                    {preset === "early"
                      ? "Early"
                      : preset === "mid"
                        ? "Mid"
                        : "Late"}
                  </span>
                </label>
              ))}
            </div>
            <label className="character-create__choice">
              <input
                type="checkbox"
                checked={form.adept}
                onChange={(event) => {
                  const adept = event.currentTarget.checked;
                  update((current) => setAdept(current, adept));
                }}
              />
              <span>Adept preset</span>
            </label>
          </fieldset>
        ) : null}

        <div className="character-create__submit-row">
          <button type="submit" className="character-create__submit" disabled={busy}>
            {form.mode === "preset" ? "Materialise preset" : "Create character"}
          </button>
        </div>

        <p className="character-create__status" role="status" data-tone={status.tone}>
          {status.message}
        </p>
      </form>
    </section>
  );
}
