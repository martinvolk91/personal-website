// Self-removing service worker.
//
// The site used to register a caching service worker at this URL. Browsers
// that still have it check this file for updates on each visit; this version
// replaces it, deletes its caches, unregisters itself and reloads open tabs so
// they get the current site from the server. Keep this file for a while so
// returning visitors are cleaned up; it can be deleted after a few months.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
    event.waitUntil(
        (async () => {
            const keys = await caches.keys();
            await Promise.all(keys.map((key) => caches.delete(key)));
            await self.registration.unregister();
            const clients = await self.clients.matchAll({type: "window"});
            clients.forEach((client) => client.navigate(client.url));
        })()
    );
});
