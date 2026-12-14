import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { WhatsNewFeed } from "../types";

export function WhatsNewDialog({ feed, onDismiss }: { feed: WhatsNewFeed; onDismiss: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  return (
    <dialog ref={dialogRef} className="access-modal whats-new-dialog" aria-labelledby="whats-new-title" onCancel={(event) => {
      event.preventDefault();
      onDismiss();
    }}>
      <header className="form-modal-bar">
        <h2 id="whats-new-title">What’s new</h2>
        <button type="button" className="secondary-button icon-button" onClick={onDismiss} aria-label="Закрыть"><X size={18} /></button>
      </header>
      <div className="access-modal-body">
        {feed.documents.length > 0 && (
          <section aria-labelledby="whats-new-documents">
            <h3 id="whats-new-documents">Документация</h3>
            <ul className="whats-new-documents">
              {feed.documents.map((doc) => (
                <li key={doc.id}>Обновлён документ <a href={`#/docs/${encodeURIComponent(doc.id)}`} onClick={onDismiss}>{doc.title}</a></li>
              ))}
            </ul>
          </section>
        )}
        {feed.posts.length > 0 && (
          <section aria-labelledby="whats-new-dev-blog">
            <h3 id="whats-new-dev-blog">Dev blog</h3>
            <div className="dev-blog-list">
              {feed.posts.map((post) => (
                <article className="dev-blog-post" key={post.id}>
                  <h4>{post.title}</h4>
                  <time dateTime={post.published_at}>{new Date(post.published_at).toLocaleDateString("ru-RU")}</time>
                  <p>{post.content}</p>
                </article>
              ))}
            </div>
          </section>
        )}
      </div>
    </dialog>
  );
}
