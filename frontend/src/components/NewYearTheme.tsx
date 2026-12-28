import { Snowflake } from "lucide-react";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { CSSProperties, FormEvent, ReactNode } from "react";
import { api } from "../api/client";
import type { NewYearSettings } from "../types";
import "../styles/new-year.css";

type ThemeContext = {
  settings: NewYearSettings | null;
  loadError: boolean;
  retry: () => void;
  applySettings: (settings: NewYearSettings) => void;
};

const NewYearContext = createContext<ThemeContext>({
  settings: null,
  loadError: false,
  retry: () => undefined,
  applySettings: () => undefined,
});

const mobileFlakeCount = 32;

const flakes = Array.from({ length: mobileFlakeCount * 2 }, (_, index) => {
  const lane = index % mobileFlakeCount;
  const offset = index < mobileFlakeCount ? 0.3 : 0.7;
  const duration = 9 + (index * 11) % 15;
  const phase = ((index * 37) % 67) / 67;
  return {
    left: `${((lane + offset) / mobileFlakeCount) * 100}%`,
    "--flake-size": `${6 + (index * 5) % 11}px`,
    "--flake-duration": `${duration}s`,
    "--flake-delay": `-${phase * duration}s`,
    "--flake-drift": `${(index % 2 === 0 ? 1 : -1) * (12 + (index * 7) % 24)}px`,
    "--flake-opacity": 0.26 + (index % 5) * 0.08,
  } as CSSProperties;
});

function createSnowbanks(): CSSProperties[] {
  const count = 2 + Math.floor(Math.random() * 4);
  const sectionWidth = 100 / count;

  return Array.from({ length: count }, (_, index) => ({
    left: `${(index + 0.37 + Math.random() * 0.26) * sectionWidth}%`,
    // Keep the bases overlapping even when adjacent peaks drift apart.
    width: `${(1.6 + Math.random() * 0.14) * sectionWidth}%`,
    height: `${60 + Math.random() * 40}%`,
  }));
}

function Garland() {
  const [lit, setLit] = useState(true);
  const start = useRef<{ x: number; y: number } | null>(null);
  const [pull, setPull] = useState<{ x: number; y: number } | null>(null);

  const swing = useRef<Animation | null>(null);

  function toggle(cord: HTMLButtonElement, dragged = false) {
    setLit((current) => !current);
    swing.current?.cancel();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    // A click imitates the tug. A drag already stretches the cord.
    const direction = lit ? -1 : 1;
    swing.current = cord.animate([
      { "--cord-y": "0px", rotate: "0deg" },
      { "--cord-y": dragged ? "0px" : "16px", rotate: "0deg", offset: 0.18 },
      { "--cord-y": "-3px", rotate: `${direction * 12}deg`, offset: 0.38 },
      { "--cord-y": "2px", rotate: `${direction * -7}deg`, offset: 0.62 },
      { "--cord-y": "0px", rotate: `${direction * 3}deg`, offset: 0.82 },
      { "--cord-y": "0px", rotate: "0deg" },
    ], { duration: 540, delay: dragged ? 310 : 0 });
  }

  return (
    <>
      <div className={lit ? "new-year-garland" : "new-year-garland is-off"} />
      <button
        type="button"
        className="new-year-cord"
        data-pulling={pull !== null}
        aria-label="Гирлянда"
        aria-pressed={lit}
        title={lit ? "Выключить гирлянду" : "Включить гирлянду"}
        style={pull ? {
          "--cord-x": `${pull.x}px`,
          "--cord-y": `${pull.y}px`,
        } as CSSProperties : undefined}
        onPointerDown={(event) => {
          if (!event.isPrimary || event.button !== 0) return;
          swing.current?.cancel();
          event.currentTarget.setPointerCapture(event.pointerId);
          start.current = { x: event.clientX, y: event.clientY };
        }}
        onPointerMove={(event) => {
          if (!start.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
          setPull({
            x: event.clientX - start.current.x,
            y: event.clientY - start.current.y,
          });
        }}
        onPointerUp={(event) => {
          if (!start.current || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
          const distance = Math.hypot(event.clientX - start.current.x, event.clientY - start.current.y);
          if (distance >= 20 || distance < 6) toggle(event.currentTarget, distance >= 20);
        }}
        onLostPointerCapture={() => {
          start.current = null;
          setPull(null);
        }}
        onClick={(event) => {
          // Keyboard and assistive activation have no preceding pointer gesture.
          if (event.detail === 0) toggle(event.currentTarget);
        }}
      />
    </>
  );
}

function NewYearDecorations() {
  const [snowbanks] = useState(createSnowbanks);
  const snow = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function syncSnow() {
      // Shift the fall cycle by the scrolled distance, wrapping at the viewport edges.
      const cycle = Math.max(0, window.scrollY) / (window.innerHeight + 40);
      snow.current?.style.setProperty("--scroll-phase", String(cycle % 1 - 1));
    }

    syncSnow();
    window.addEventListener("scroll", syncSnow, { passive: true });
    window.addEventListener("resize", syncSnow);
    return () => {
      window.removeEventListener("scroll", syncSnow);
      window.removeEventListener("resize", syncSnow);
    };
  }, []);

  return (
    <>
      <div className="new-year-snowbanks" aria-hidden="true">
        {snowbanks.map((style, index) => (
          <div key={index} className="new-year-snowbank" style={style} />
        ))}
      </div>
      <div className="new-year-decorations">
        <Garland />
        <div ref={snow} aria-hidden="true">
          {flakes.map((style, index) => (
            <Snowflake
              key={index}
              className={index < mobileFlakeCount ? "new-year-flake" : "new-year-flake new-year-flake-extra"}
              style={style}
              focusable="false"
            />
          ))}
        </div>
      </div>
    </>
  );
}

export function NewYearTheme({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<NewYearSettings | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api.newYearSettings(controller.signal)
      .then((loaded) => {
        if (!controller.signal.aborted) setSettings(loaded);
      })
      .catch(() => {
        if (!controller.signal.aborted) setLoadError(true);
      });
    return () => controller.abort();
  }, [attempt]);

  function retry() {
    setLoadError(false);
    setAttempt((current) => current + 1);
  }

  return (
    <NewYearContext.Provider value={{ settings, loadError, retry, applySettings: setSettings }}>
      {children}
      {settings?.enabled && <NewYearDecorations />}
    </NewYearContext.Provider>
  );
}

export function NewYearGreeting() {
  const { settings } = useContext(NewYearContext);
  const greeting = settings?.enabled ? settings.greeting.trim() : "";
  return greeting ? <p className="new-year-greeting">{greeting}</p> : null;
}

export function NewYearAdmin() {
  const { settings, loadError, retry, applySettings } = useContext(NewYearContext);

  return (
    <main className="shell">
      <header className="topbar">
        <h1>Новогоднее оформление</h1>
        <a className="ghost-link" href="#/ghost-admin">К админке</a>
      </header>
      <section className="admin-section" aria-label="Настройки оформления">
        {loadError && (
          <>
            <div className="alert" role="alert">Не удалось загрузить настройку оформления.</div>
            <button type="button" className="secondary-button" onClick={retry}>Повторить</button>
          </>
        )}
        {!settings && !loadError && <p role="status">Загрузка настройки…</p>}
        {settings && <NewYearForm initialSettings={settings} onSave={applySettings} />}
      </section>
    </main>
  );
}

function NewYearForm({ initialSettings, onSave }: {
  initialSettings: NewYearSettings;
  onSave: (settings: NewYearSettings) => void;
}) {
  const [draft, setDraft] = useState(initialSettings);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const dirty = draft.enabled !== initialSettings.enabled || draft.greeting.trim() !== initialSettings.greeting;

  function updateDraft(next: NewYearSettings) {
    setDraft(next);
    setSaved(false);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || !dirty) return;
    setError("");
    setSaving(true);
    try {
      const updated = await api.updateNewYearSettings({ ...draft, greeting: draft.greeting.trim() });
      setDraft(updated);
      onSave(updated);
      setSaved(true);
    } catch (error) {
      setError(error instanceof Error ? error.message : "Не удалось сохранить настройку оформления.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="new-year-form" onSubmit={submit}>
      <label className="new-year-switch">
        <input
          type="checkbox"
          role="switch"
          checked={draft.enabled}
          disabled={saving}
          onChange={(event) => updateDraft({ ...draft, enabled: event.target.checked })}
        />
        Включить оформление на всём портале
      </label>
      <label>
        Приветствие на входе и в архиве
        <input
          value={draft.greeting}
          maxLength={120}
          disabled={saving}
          onChange={(event) => updateDraft({ ...draft, greeting: event.target.value })}
        />
      </label>
      {error && <div className="alert" role="alert">{error}</div>}
      <div className="form-actions">
        <button disabled={saving || !dirty}>{saving ? "Сохраняем…" : "Сохранить"}</button>
        {saved && <small role="status">Сохранено</small>}
      </div>
    </form>
  );
}
