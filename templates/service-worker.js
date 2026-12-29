{% autoescape off %}// A help page on public addresses while there is no connection. See docs/OFFLINE.md.
// It stores the pages listed in CONFIG and nothing else.
'use strict';

const PREFIX = 'mentoroai-offline-';
{% if enabled %}
const CONFIG = {{ config }};
const CACHE = PREFIX + CONFIG.version;
const LANGUAGES = Object.keys(CONFIG.pages).join('|');
const PUBLIC = new RegExp(`^/(?:(${LANGUAGES})/(?:(?:${CONFIG.areas.join('|')})(?:/.*)?)?)?$`);

const store = async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(Object.values(CONFIG.pages).map(async (address) => {
        // Without cookies: the page is the same for everyone.
        const response = await fetch(address, {credentials: 'omit', cache: 'no-cache', redirect: 'error'});
        if (!response.ok) throw new Error(`${address}: ${response.status}`);
        await cache.put(address, response);
    }));
};

const helpPage = async (language) => {
    const cache = await caches.open(CACHE);
    const page = await cache.match(CONFIG.pages[language]);
    // Without it the browser shows its own message, as it would without this script.
    if (!page) return Response.error();
    return new Response(page.body, {status: 503, statusText: 'Offline', headers: page.headers});
};

self.addEventListener('install', (event) => {
    event.waitUntil(store().then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
    event.waitUntil(caches.keys().then((names) => Promise.all(
        names.filter((name) => name.startsWith(PREFIX) && name !== CACHE).map((name) => caches.delete(name)),
    )));
});

self.addEventListener('fetch', (event) => {
    const {request} = event;
    if (request.method !== 'GET' || request.mode !== 'navigate') return;
    const address = new URL(request.url);
    if (address.origin !== self.location.origin) return;
    const found = PUBLIC.exec(address.pathname);
    if (!found) return;
    const guess = Object.keys(CONFIG.pages).find((code) => navigator.language.toLowerCase().startsWith(code));
    // fetch() fails only when no answer came. A 404 or 500 is an answer and is shown as it is.
    event.respondWith(fetch(request).catch(() => helpPage(found[1] || guess || CONFIG.fallback)));
});
{% else %}
// Switched off (OFFLINE_HELP): a worker from before removes itself and what it stored.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => {
    event.waitUntil(caches.keys()
        .then((names) => Promise.all(names.filter((name) => name.startsWith(PREFIX)).map((name) => caches.delete(name))))
        .then(() => self.registration.unregister()));
});
{% endif %}{% endautoescape %}
