import { Router, ROUTES, useHashRoute } from "./router";

export function Shell() {
  const active = useHashRoute();

  return (
    <div className="shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="shell__header">
        <p className="shell__brand">ToME Builder</p>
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
      </header>
      <main id="main" className="shell__main" tabIndex={-1}>
        <Router />
      </main>
    </div>
  );
}
