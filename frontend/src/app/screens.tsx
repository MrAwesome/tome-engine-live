/** Destination screens. Feature screens live in `app/screens/`. */

import { CharacterScreen } from "./screens/character";

export { SearchScreen } from "./screens/search";
export { SheetScreen } from "./screens/sheet";
export { TalentsScreen } from "./screens/talents";
export { ProdigiesScreen } from "./screens/prodigies";
export { CharacterScreen };

export function NotFoundScreen() {
  return (
    <section className="screen">
      <p className="screen__prompt">
        <a href="#/search">Back to Search</a>
      </p>
    </section>
  );
}
