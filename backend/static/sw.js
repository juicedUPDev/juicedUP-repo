"use strict";
/* ejesse.com service worker: offline fallback + safe caching.
   - HTML navigations: network-first, cached copy, then /offline.
   - Versioned static assets (?v=...): cache-first (immutable by URL).
   - Other same-origin static assets: stale-while-revalidate.
   - Never caches API/admin/health/docs, non-GET, or cross-origin. */
const VERSION = "ejesse-v1";
const PAGE_CACHE = VERSION + "-pages";
const STATIC_CACHE = VERSION + "-static";
const PRECACHE_URLS = [
  "/offline",
  "/site.webmanifest",
  "/static/icon-192.png",
  "/static/icon-512.png",
];
const KEY_PAGES = new Set([
  "/",
  "/consult",
  "/process",
  "/cards",
  "/hustlehack/resources",
  "/periodic-table-ai",
  "/genai-stack-architect",
]);
const NEVER_CACHE_PREFIXES = ["/api/", "/admin", "/docs", "/redoc", "/health"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(PAGE_CACHE)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => !key.startsWith(VERSION))
            .map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

function isNeverCache(pathname) {
  return NEVER_CACHE_PREFIXES.some(
    (prefix) => pathname === prefix || pathname.startsWith(prefix)
  );
}

async function networkFirstPage(request) {
  const cache = await caches.open(PAGE_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok && KEY_PAGES.has(new URL(request.url).pathname)) {
      cache.put(request, response.clone());
    }
    return response;
  } catch (error) {
    const cached = await cache.match(request, { ignoreSearch: true });
    if (cached) return cached;
    const offline = await cache.match("/offline");
    if (offline) return offline;
    throw error;
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(STATIC_CACHE);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then((response) => {
      if (response.ok) cache.put(request, response.clone());
      return response;
    })
    .catch(() => cached);
  return cached || network;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (isNeverCache(url.pathname)) return;
  if (request.mode === "navigate") {
    event.respondWith(networkFirstPage(request));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      url.searchParams.has("v")
        ? cacheFirst(request)
        : staleWhileRevalidate(request)
    );
  }
});
