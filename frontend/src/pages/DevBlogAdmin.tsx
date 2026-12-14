import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { DevBlogPost } from "../types";

export function DevBlogAdmin() {
  const [posts, setPosts] = useState<DevBlogPost[] | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const titleInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    api.devBlogPosts().then((items) => {
      if (active) setPosts(items);
    }).catch((failure) => {
      if (active) setError(failure instanceof Error ? failure.message : "Не удалось загрузить записи");
    });
    return () => { active = false; };
  }, []);

  function edit(post?: DevBlogPost) {
    setEditing(post?.id ?? null);
    setTitle(post?.title ?? "");
    setContent(post?.content ?? "");
    setError("");
    if (post) titleInput.current?.focus();
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const payload = { title, content };
      const post = editing === null ? await api.publishDevBlogPost(payload) : await api.updateDevBlogPost(editing, payload);
      setPosts((items) => editing === null ? [post, ...(items ?? [])] : items?.map((item) => item.id === post.id ? post : item) ?? null);
      edit();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Не удалось сохранить запись");
    } finally {
      setBusy(false);
    }
  }

  async function remove(post: DevBlogPost) {
    if (!window.confirm(`Удалить «${post.title}»?`)) return;
    setError("");
    setBusy(true);
    try {
      await api.deleteDevBlogPost(post.id);
      setPosts((items) => items?.filter((item) => item.id !== post.id) ?? null);
      if (editing === post.id) edit();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Не удалось удалить запись");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <h1>Dev blog</h1>
        <a className="ghost-link" href="#/ghost-admin">К админке</a>
      </header>
      {error && <div className="alert" role="alert">{error}</div>}
      <section className="admin-section">
        <h2>{editing === null ? "Новая запись" : "Редактирование записи"}</h2>
        <form className="dev-blog-form" onSubmit={save}>
          <label>Заголовок<input ref={titleInput} value={title} onChange={(event) => setTitle(event.target.value)} maxLength={140} disabled={busy} required /></label>
          <label>Текст<textarea value={content} onChange={(event) => setContent(event.target.value)} maxLength={10_000} rows={7} disabled={busy} required /></label>
          <div className="form-actions">
            {editing !== null && <button type="button" className="secondary-button" onClick={() => edit()} disabled={busy}>Отмена</button>}
            <button type="submit" disabled={busy || posts === null || !title.trim() || !content.trim()}>{editing === null ? "Опубликовать" : "Сохранить"}</button>
          </div>
        </form>
      </section>
      <section className="admin-section">
        <h2>Публикации</h2>
        {posts === null && !error && <p role="status">Загрузка…</p>}
        {posts?.length === 0 && <p className="empty">Записей пока нет</p>}
        <div className="dev-blog-list">
          {posts?.map((post) => (
            <article className="dev-blog-post" key={post.id}>
              <h3>{post.title}</h3>
              <time dateTime={post.published_at}>{new Date(post.published_at).toLocaleDateString("ru-RU")}</time>
              <p>{post.content}</p>
              <div className="row-actions">
                <button className="secondary-button" onClick={() => edit(post)} disabled={busy}>Редактировать</button>
                <button className="danger-button" onClick={() => void remove(post)} disabled={busy}>Удалить</button>
              </div>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
