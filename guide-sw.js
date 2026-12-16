// This worker belongs only to the public Pages guide. Only release files are
// cached. Never write a request, query string or page-generated response here.
const prefix = "tablecall-public-guide-v1-";
const files = {"index.html": "sha256-IUql3emsLAlkY2z0q1jhvWWnd/Er2ks2iMWWwmauybc=", "phone.svg": "sha256-zDclESkn4nu4ZXt5HUGim1ijCoMVrNLARYcok8BNkPU=", "directory.json": "sha256-5o4SzLGHkx3ecGAb8SFkizKWhH22WU7M6X55+ehAcxw=", "manifest.webmanifest": "sha256-RTl/+DlwIAWxiujOLHcLiJPbiNLFK52smTG23VkkX+8=", "assets/dm-sans-latin-wght-normal-Xz1IZZA0.woff2": "sha256-n+pgipR+ZwIMM8rZpv49YMVBGd+4z/h3aKgRehXtdUM=", "assets/fraunces-latin-full-italic-D2JnYqd-.woff2": "sha256-BKFOo4DbU6NaPsZRk0shBhI0aFu2BNMKrIJmO12eU5s=", "assets/fraunces-latin-full-normal-CFFu7zhK.woff2": "sha256-fnRISQKOIhniqhvEZ9xAMpgNxEh8nD2jAQCBzXLTsQM=", "assets/index-UX4GWYGX.css": "sha256-aVy8l5fmByDJKaEFs3yX98dovgoiD/ca24n7ZGr//S0=", "assets/index-uh5X6uaQ.js": "sha256-wuCy2YwZow+fongT4B2t7W3ICKHmA514oWNHQxHizP4=", "art/burger.webp": "sha256-e7hkt6qdTqvOnYkUTojjI5ORlkm9LQbW7PIV1iTb27o=", "art/chicken.webp": "sha256-ts67x7p/cMMet/dGKIwvDvHdrCWsXkaRY4aUSDiPB6g=", "art/croissant.webp": "sha256-QuQTqzW8p2TGXI0Dm2aTiGxthkmFsiKkQYRaYNIekEE=", "art/curry.webp": "sha256-xTFOFeKzAaMy4UPqUtSsu1Q4vFOBqoH7AfhHGUl0fvA=", "art/dumplings.webp": "sha256-4B1DwQXRf6QQYHdZoEmLobtZmZqhLUMAhu8r2MKSUtU=", "art/mezze.webp": "sha256-tawc47x6gYdlS0NLkE9dywrfeXKOwIAUP+NVvXBwX3s=", "art/noodles.webp": "sha256-Cjb6sgO1BI2LTLs1IA2rdM5YDLmefBl0VFcDclO25Ms=", "art/oysters.webp": "sha256-OFQPk2DtE4j/qyahqQq8WdrFoc5QrBddIFzIilx4nRQ=", "art/pancakes.webp": "sha256-tkulE2g3/10Dm2iQHu2rDDGx8Syv36yJOhe2X8kSy5A=", "art/pho.webp": "sha256-Io6QWLQsCdZuyL2oeOEl4xd18/kfUwdcWUAX/f9qhYM=", "art/phone.webp": "sha256-6ze2Tn/UlO4Y4dlvu9Mu1lNpFdeSb8UzEqEn6uG7zrM=", "art/pizza.webp": "sha256-t6z8VMjRDCvGRVzPal4P/Y2YbCO5xVH0ZLl0i1fVOUM=", "art/ramen.webp": "sha256-0kJTRZ91/gALrJt2iZkg2cdLVexPCOvIE5Um7Uqe18M=", "art/rigatoni.webp": "sha256-KNPMmOtryqLjEi/9diaNzD+hY57Nh5hrSilJPGkJhXk=", "art/salad.webp": "sha256-/s4GyM6BoXLcrf87qN92heNiWZ3cWORAe4hyFU2EPMI=", "art/steak.webp": "sha256-HUVpQzS7BuWs8DEoZRERIQJdvjD201DjpDawXg3NWXc=", "art/sub.webp": "sha256-lwL2ujUB6PLy62kRJT6ztOlIuZcd90t++ZerfBtUzxk=", "art/sushi.webp": "sha256-L3LqrcRpWDqVzga/0banlQuFtuKmOBKorHD1748Aaw0=", "art/tacos.webp": "sha256-Crci4jdMSj8GtQTurbAeXFoei+Bg5Xz3sPLZcg10WEg=", "brand/app-180.png": "sha256-rBAVd59MyJ7cXG8dAQJmepI0YxSr/O5FBt49yBY8Yf4=", "brand/app-192.png": "sha256-chLcHkn2Y2DeNX619RYpr5Nz7sTZR1hFAQFinGgjgMs=", "brand/app-512.png": "sha256-U83KnhF4hUzVeCzcYJK7do3ddiISC5fJQPFY+0mi3nE=", "./": "sha256-IUql3emsLAlkY2z0q1jhvWWnd/Er2ks2iMWWwmauybc="};
const cacheName = prefix + "8e577e7bed9914b30d";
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
