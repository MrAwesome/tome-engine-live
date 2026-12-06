/** Narrow-screen tab bar. Hidden by CSS on wide screens. */

import {
  isRouteLockedByPreset,
  navHref,
  ROUTES,
  type AppRoute,
} from "../app/router";

export function BottomTabs({
  activeId,
  presetActive,
}: {
  activeId: string;
  presetActive: boolean;
}) {
  return (
    <nav className="bottom-tabs" aria-label="Sections">
      {ROUTES.map((route: AppRoute) => {
        const locked = isRouteLockedByPreset(route.id, presetActive);
        return (
          <a
            key={route.id}
            href={navHref(route, presetActive)}
            className={
              locked
                ? "bottom-tabs__link bottom-tabs__link--locked"
                : "bottom-tabs__link"
            }
            aria-current={route.id === activeId ? "page" : undefined}
            data-preset-locked={locked || undefined}
          >
            {route.label}
          </a>
        );
      })}
    </nav>
  );
}
