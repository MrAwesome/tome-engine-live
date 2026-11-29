import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Shell } from "./app/shell";
import "./styles/global.css";

const container = document.getElementById("root");
if (!container) {
  throw new Error("missing #root element");
}

createRoot(container).render(
  <StrictMode>
    <Shell />
  </StrictMode>,
);
