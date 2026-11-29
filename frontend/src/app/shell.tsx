import { useCallback, useState } from "react";

import { BottomTabs } from "../components/bottom-tabs";
import { CharacterChip } from "../components/character-chip";
import { OptionsModal } from "../components/options-modal";
import { PresetSelector } from "../components/preset-selector";
import { showToast, ToastHost } from "../components/toast/toast";
import { BuilderProvider, useBuilderState } from "./builder-state";
import { Router, ROUTES, useHashRoute } from "./router";

function ShellContent() {
  const active = useHashRoute();
  const {
    preset,
    adept,
    setPreset,
    setAdept,
    settings,
    updateSettings,
    resetSettings,
  } = useBuilderState();
  const [optionsOpen, setOptionsOpen] = useState(false);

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
        <a className="shell__brand" href="#/search">
          ToME Builder
        </a>
        <nav className="shell__nav" aria-label="Main">
          {ROUTES.map((route) => (
            <a
              key={route.id}
              href={`#${route.path}`}
              className="shell__nav-link"
              aria-current={route.id === active.id ? "page" : undefined}
            >
              {route.label}
            </a>
          ))}
        </nav>
        <div className="shell__controls">
          <PresetSelector
            preset={preset}
            adept={adept}
            onPresetChange={setPreset}
            onAdeptChange={setAdept}
          />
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
      <main id="main" className="shell__main" tabIndex={-1}>
        <Router />
      </main>
      <BottomTabs activeId={active.id} />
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
