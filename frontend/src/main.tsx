import "@fontsource-variable/anek-latin/standard.css";
import "@fontsource-variable/anek-devanagari/wght.css";
import "./index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Cook } from "./pages/Cook";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Cook />
  </StrictMode>,
);
