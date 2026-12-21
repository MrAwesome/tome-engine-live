import { useCallback, useState } from "react";

import { BottomTabs } from "../components/bottom-tabs";
import { CharacterChip } from "../components/character-chip";
import { CharacterQuickActions } from "../components/character-quick-actions";
import { OptionsModal } from "../components/options-modal";
import { showToast, ToastHost } from "../components/toast/toast";
import { BuilderProvider, useBuilderState } from "./builder-state";
import {
  DEFAULT_ROUTE,
  isRouteLockedByPreset,
  navHref,
  Router,
  NAV_ROUTES,
  useHashRoute,
} from "./router";

function ShellContent() {
  const active = useHashRoute();
  const {
    character,
    settings,
    updateSettings,
    resetSettings,
    backendStatus,
    engineMismatch,
  } = useBuilderState();
  const [optionsOpen, setOptionsOpen] = useState(false);
  const presetActive = !character.doc;

  const closeOptions = useCallback(() => setOptionsOpen(false), []);

  return (
    <div className="shell">
      <a
        className="skip-link"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to content
      </a>
      <header className="shell__header">
        <a className="shell__brand" href={`#${DEFAULT_ROUTE}`}>
          ToME Live
        </a>
        <nav className="shell__nav" aria-label="Main">
          {NAV_ROUTES.map((route) => {
            const locked = isRouteLockedByPreset(route.id, presetActive);
            return (
              <a
                key={route.id}
                href={navHref(route, presetActive)}
                className={
                  locked
                    ? "shell__nav-link shell__nav-link--locked"
                    : "shell__nav-link"
                }
                aria-current={route.id === active.id ? "page" : undefined}
                data-preset-locked={locked || undefined}
              >
                {route.label}
              </a>
            );
          })}
        </nav>
        <div className="shell__controls">
          <CharacterQuickActions />
          <CharacterChip />
          <button
            type="button"
            className="shell__gear"
            aria-label="Options"
            aria-haspopup="dialog"
            aria-expanded={optionsOpen}
            onClick={() => setOptionsOpen(true)}
          >
            <span aria-hidden="true">⚙</span>
          </button>
        </div>
      </header>
      {backendStatus === "down" ? (
        <p className="shell__banner screen__error" role="alert">
          Backend offline — some descriptions and snapshots may be out of date.
        </p>
      ) : engineMismatch ? (
        <p className="shell__banner screen__error" role="alert">
          This character tool needs a matching game version.
        </p>
      ) : null}
      <main id="main" className="shell__main" tabIndex={-1}>
        <Router />
      </main>
      <BottomTabs activeId={active.id} presetActive={presetActive} />
      <OptionsModal
        open={optionsOpen}
        onClose={closeOptions}
        settings={settings}
        onSettingsChange={updateSettings}
        onResetSettings={() => {
          resetSettings();
          showToast("Settings reset to defaults.", { tone: "success" });
        }}
      />
      <ToastHost />
    </div>
  );
}

export function Shell() {
  return (
    <BuilderProvider>
      <ShellContent />
    </BuilderProvider>
  );
}
