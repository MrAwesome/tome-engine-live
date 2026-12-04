/**
 * Image URL helpers.
 *
 * Static talent/class icons live in the frontend and must respect the Vite
 * `BASE_URL` so project-style GitHub Pages paths work. Doll layers live on the
 * backend and use `VITE_IMAGE_BASE`, which is empty for same-origin.
 */

function appBase(): string {
  const base = import.meta.env.BASE_URL || "/";
  return base.endsWith("/") ? base : `${base}/`;
}

/** Resolve a frontend static image path (`/images/talents/...`) under BASE_URL. */
export function staticImageUrl(path: string): string {
  return `${appBase()}${path.replace(/^\/+/, "")}`;
}

function imageBase(): string {
  return (import.meta.env.VITE_IMAGE_BASE || "").replace(/\/+$/, "");
}

/** Resolve a backend doll path (`/images/gfx-*`) against VITE_IMAGE_BASE. */
export function dollImageUrl(path: string): string {
  const suffix = path.startsWith("/") ? path : `/${path}`;
  return `${imageBase()}${suffix}`;
}
