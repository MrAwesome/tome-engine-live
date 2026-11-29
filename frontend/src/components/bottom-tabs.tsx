/** Narrow-screen tab bar. Hidden by CSS on wide screens. */

import { ROUTES, type AppRoute } from "../app/router";

export function BottomTabs({ activeId }: { activeId: string }) {
  return (
    <nav className="bottom-tabs" aria-label="Sections">
      {ROUTES.map((route: AppRoute) => (
        <a
          key={route.id}
          href={`#${route.path}`}
          className="bottom-tabs__link"
          aria-current={route.id === activeId ? "page" : undefined}
        >
          {route.label}
        </a>
      ))}
    </nav>
  );
}
