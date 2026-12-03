const SHELL_CACHE = "star327-shell-v3";
const API_CACHE = "star327-api-v1";
const SHELL_FILES = [
  "/index.html",
  "/offline.html",
  "/favicon.ico",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/icon-512-maskable.png",
  "/background.webp",
];

function isCacheableApi(pathname) {
  if (pathname === "/api/home") return true;
  if (pathname === "/api/docs-settings") return true;
  if (pathname === "/api/docs" || pathname.startsWith("/api/docs/")) return true;
  if (pathname === "/api/forms") return true;
  if (pathname === "/api/equipment") return true;
  if (pathname.startsWith("/api/uploads/")) return true;
  return false;
}

async function networkFirst(request) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      try {
        const cache = await caches.open(API_CACHE);
        await cache.put(request, response.clone());
      } catch {
        // Cache storage failures must not break online requests.
      }
    }
    return response;
  } catch {
    const cached = await caches.match(request, { cacheName: API_CACHE });
    if (cached) return cached;
    return new Response(JSON.stringify({ detail: "Нет соединения. Эти данные не были сохранены для офлайн-доступа." }), {
      status: 503,
      headers: { "Content-Type": "application/json" },
    });
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) => cache.addAll(SHELL_FILES)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((names) => Promise.all(
      names.filter((name) => name !== SHELL_CACHE && name !== API_CACHE).map((name) => caches.delete(name)),
    )),
  );
  self.clients.claim();
});

self.addEventListener("message", (event) => {
  if (event.data?.type === "CLEAR_API_CACHE") {
    event.waitUntil(caches.delete(API_CACHE));
  }
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/api/")) {
    if (!isCacheableApi(url.pathname)) return;
    event.respondWith(networkFirst(request));
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) void caches.open(SHELL_CACHE).then((cache) => cache.put("/index.html", response.clone()));
          return response;
        })
        .catch(async () => (await caches.match("/index.html")) || caches.match("/offline.html")),
    );
    return;
  }

  // Only built application files and public shell assets are cached. API responses
  // are handled above; admin endpoints, profiles and authentication stay online-only.
  const isShellAsset = url.pathname.startsWith("/assets/") || SHELL_FILES.includes(url.pathname);
  if (!isShellAsset) return;

  event.respondWith(
    caches.match(request).then((cached) => cached || fetch(request).then((response) => {
      if (response.ok) void caches.open(SHELL_CACHE).then((cache) => cache.put(request, response.clone()));
      return response;
    })),
  );
});
