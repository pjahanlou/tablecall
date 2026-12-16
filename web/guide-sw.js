// This worker belongs only to the public Pages guide. Only release files are
// cached. Never write a request, query string or page-generated response here.
const prefix = "tablecall-public-guide-v1-";
const files = __PUBLIC_FILES__;
const cacheName = prefix + "__RELEASE__";
const urls = new Map(
  Object.entries(files).map(([path, sha]) => [
    new URL(path, self.registration.scope).href,
    sha,
  ]),
);

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(cacheName).then((cache) =>
      cache.addAll(
        [...urls].map(
          ([url, integrity]) =>
            new Request(url, {
              credentials: "omit",
              cache: "reload",
              redirect: "error",
              integrity,
            }),
        ),
      ),
    ),
  );
});

// Leave open tabs on their matching release until they close.
self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith(prefix) && name !== cacheName)
          await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || !urls.has(request.url)) return;
  event.respondWith(
    (async () => {
      const cache = await caches.open(cacheName);
      return (await cache.match(request.url)) || fetch(request);
    })(),
  );
});
