import { useEffect, useRef, useState } from "react";
import { useOnlineStatus } from "../hooks/useOnlineStatus";

const TOAST_DURATION_MS = 2_000;

export function OfflineToast() {
  const isOnline = useOnlineStatus();
  const [isVisible, setIsVisible] = useState(() => !navigator.onLine);
  const wasOnline = useRef(isOnline);

  useEffect(() => {
    if (!isOnline && wasOnline.current) {
      setIsVisible(true);
    } else if (isOnline) {
      setIsVisible(false);
    }
    wasOnline.current = isOnline;
  }, [isOnline]);

  useEffect(() => {
    if (!isVisible) return;
    const timer = window.setTimeout(() => setIsVisible(false), TOAST_DURATION_MS);
    return () => window.clearTimeout(timer);
  }, [isVisible]);

  if (!isVisible) return null;

  return (
    <button
      type="button"
      className="offline-toast"
      onClick={() => setIsVisible(false)}
      title="Нажмите, чтобы скрыть"
      aria-live="polite"
    >
      Нет интернета — показаны сохранённые данные
    </button>
  );
}
