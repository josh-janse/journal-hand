import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MotionConfig } from "motion/react";
import App from "./App";
import "./styles.css";

// iOS zooms into text fields under 16px on focus; the page text is smaller than that on phones.
// iOS still lets people pinch-zoom with maximum-scale set, so this only stops the jump.
const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
if (ios) {
  const meta = document.querySelector('meta[name="viewport"]');
  meta?.setAttribute("content", "width=device-width, initial-scale=1, maximum-scale=1");
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <App />
    </MotionConfig>
  </StrictMode>,
);
