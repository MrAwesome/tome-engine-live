/** Destination screens. Feature screens live in `app/screens/`. */

import { CharacterScreen } from "./screens/character";

export { SearchScreen } from "./screens/search";
export { SheetScreen } from "./screens/sheet";
export { TalentsScreen } from "./screens/talents";
export { ProdigiesScreen } from "./screens/prodigies";
export { CharacterScreen };

export function NotFoundScreen() {
  return (
    <section className="screen" aria-labelledby="screen-title">
      <h1 id="screen-title" className="screen__title">
        Not found
      </h1>
      <p className="screen__summary">No screen matches this address.</p>
      <p className="screen__prompt">
        <a href="#/search">Back to Search</a>
      </p>
    </section>
  );
}
