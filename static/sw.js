// SwiftLogix Driver App Service Worker (v2 - Authentication Enforced)
const CACHE_NAME = 'swiftlogix-v2';
const ASSETS_TO_CACHE = [
  '/',
  '/static/css/style.css?v=2.0.0',
  '/static/js/app.js?v=2.0.0',
  '/static/manifest.json'
];

self.addEventListener('install', event => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS_TO_CACHE))
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(key => key !== CACHE_NAME).map(key => caches.delete(key))
    ))
  );
});

self.addEventListener('fetch', event => {
  event.respondWith(
    caches.match(event.request).then(response => response || fetch(event.request))
  );
});
