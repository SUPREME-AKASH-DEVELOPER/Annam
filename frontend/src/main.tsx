import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./lib/auth";
import { I18nProvider } from "./lib/i18n";
import { ThemeProvider } from "./lib/theme";
import "leaflet/dist/leaflet.css";
import "./styles/index.css";

// The glow on hoverable tiles follows the pointer. One listener for the
// whole page, cheaper than one per tile.
window.addEventListener("pointermove", (event) => {
  const tile = (event.target as Element | null)?.closest?.(".card-hover") as HTMLElement | null;
  if (!tile) return;
  const box = tile.getBoundingClientRect();
  tile.style.setProperty("--mx", `${event.clientX - box.left}px`);
  tile.style.setProperty("--my", `${event.clientY - box.top}px`);
}, { passive: true });

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <ThemeProvider>
      <I18nProvider>
        <BrowserRouter>
          <AuthProvider>
            <App />
          </AuthProvider>
        </BrowserRouter>
      </I18nProvider>
    </ThemeProvider>
  </React.StrictMode>,
);
