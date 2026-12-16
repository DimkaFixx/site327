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

const flakes = Array.from({ length: 28 }, (_, index) => {
  const offset = (index * 47) % 97;
  const duration = 10 + (index * 11) % 13;
  return {
    left: `${index % 2 === 0 ? 2 + offset / 4 : 98 - offset / 4}%`,
    "--flake-size": `${7 + (index * 5) % 10}px`,
    "--flake-duration": `${duration}s`,
    "--flake-delay": `-${(index * 7.3) % duration}s`,
    "--flake-drift": `${index % 2 === 0 ? 24 : -24}px`,
    "--flake-opacity": 0.26 + (index % 5) * 0.1,
  } as CSSProperties;
});

function NewYearDecorations() {
  return (
    <div className="new-year-decorations" aria-hidden="true">
      <div className="new-year-garland" />
      {flakes.map((style, index) => (
        <Snowflake key={index} className="new-year-flake" style={style} focusable="false" />
      ))}
    </div>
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

export function NewYearAdminSection() {
  const { settings, loadError, retry, applySettings } = useContext(NewYearContext);

  return (
    <section className="admin-section">
      <h2>Новогоднее оформление</h2>
      {loadError && (
        <>
          <div className="alert" role="alert">Не удалось загрузить настройку оформления.</div>
          <button type="button" className="secondary-button" onClick={retry}>Повторить</button>
        </>
      )}
      {!settings && !loadError && <p role="status">Загрузка настройки…</p>}
      {settings && <NewYearForm initialSettings={settings} onSave={applySettings} />}
    </section>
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
