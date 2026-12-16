import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { NewYearTheme } from "./components/NewYearTheme";
import { OfflineToast } from "./components/OfflineToast";
import { App } from "./pages/App";
import "./styles/styles.css";

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/service-worker.js")
      .then(() => navigator.serviceWorker.ready)
      .then((registration) => registration.active?.postMessage({ type: "PURGE_EXPIRED_API_CACHE" }))
      .catch(() => undefined);
  });
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <OfflineToast />
    <NewYearTheme>
      <App />
    </NewYearTheme>
  </StrictMode>,
);
