import "@fontsource-variable/anek-latin/standard.css";
import "@fontsource-variable/anek-devanagari/wght.css";
import "./index.css";

import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Cook } from "./pages/Cook";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user" transition={{ duration: 0.36, ease: [0.22, 1, 0.36, 1] }}>
      <Cook />
    </MotionConfig>
  </StrictMode>,
);
