import { Snowflake } from "lucide-react";
import { createContext, useContext, useEffect, useState } from "react";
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

function NewYearDecorations() {
  const [snowbanks] = useState(createSnowbanks);

  return (
    <>
      <div className="new-year-snowbanks" aria-hidden="true">
        {snowbanks.map((style, index) => (
          <div key={index} className="new-year-snowbank" style={style} />
        ))}
      </div>
      <div className="new-year-decorations" aria-hidden="true">
        <div className="new-year-garland" />
        {flakes.map((style, index) => (
          <Snowflake
            key={index}
            className={index < mobileFlakeCount ? "new-year-flake" : "new-year-flake new-year-flake-extra"}
            style={style}
            focusable="false"
          />
        ))}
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
