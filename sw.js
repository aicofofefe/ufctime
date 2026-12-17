"use strict";

self.addEventListener("install", event => {
    self.skipWaiting();
});

self.addEventListener("activate", event => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener("push", event => {
    let msg = {};

    try {
        msg = event.data?.json() || {};
    } catch {}

    const target = new URL(
        typeof msg.url === "string"
            ? msg.url
            : "/dashboard.html",
        self.location.origin
    );

    const url =
        target.origin === self.location.origin &&
        target.pathname === "/dashboard.html"
            ? target.href
            : new URL(
                "/dashboard.html",
                self.location.origin
            ).href;

    event.waitUntil(
        self.registration.showNotification(
            typeof msg.title === "string"
                ? msg.title
                : "UFC ALERT",
            {
                body: typeof msg.body === "string"
                    ? msg.body
                    : "관심 경기 알림",

                tag: typeof msg.tag === "string"
                    ? msg.tag
                    : "ufc-alert",

                data: { url }
            }
        )
    );
});

self.addEventListener("notificationclick", event => {
    event.notification.close();

    const target =
        event.notification.data?.url ||
        "/dashboard.html";

    let url = new URL(
        target,
        self.location.origin
    );

    if (
        url.origin !== self.location.origin ||
        url.pathname !== "/dashboard.html"
    ) {
        url = new URL(
            "/dashboard.html",
            self.location.origin
        );
    }

    event.waitUntil((async () => {
        const clients = await self.clients.matchAll({
            type: "window",
            includeUncontrolled: true
        });

        for (const client of clients) {
            if (
                new URL(client.url).origin === self.location.origin &&
                new URL(client.url).pathname === "/dashboard.html"
            ) {
                await client.navigate(url.href);
                return client.focus();
            }
        }

        return self.clients.openWindow(url.href);
    })());
});
