"use strict";

const WINDOW = 10 * 60 * 1000;
const RECENT = 12 * 60 * 1000;

const toMs = s => s ? Date.parse(s) : NaN;

function candidates(events, fights, now = Date.now()) {

    const found = [];

    for (const e of events) {

        if (!["scheduled", "live"].includes(e.status)) {
            continue;
        }

        const ordered = fights
            .filter(f => String(f.event_id) === String(e.id))
            .sort((a, b) => a.bout_order - b.bout_order);

        const heads = ordered.filter(
            f => f.card_type === "main_event"
        );

        const unique = new Set(
            ordered.map(f => f.bout_order)
        ).size === ordered.length;

        const anchored =
            unique &&
            heads.length === 1 &&
            ordered.length > 0 &&
            (
                heads[0] === ordered[0] ||
                heads[0] === ordered[ordered.length - 1]
            );

        const chron =
            anchored && heads[0] === ordered[0]
                ? [...ordered].reverse()
                : ordered;

        for (let i = 0; i < chron.length; i++) {

            const f = chron[i];

            if (f.status !== "scheduled") {
                continue;
            }

            const eta =
                toMs(f.estimated_start_at) - now;

            const eventEta =
                toMs(e.starts_at) - now;

            const previous =
                anchored && i > 0
                    ? chron[i - 1]
                    : null;

            const elapsed =
                previous
                    ? now - toMs(previous.finished_observed_at)
                    : NaN;

            if (
                e.status === "live" &&
                previous?.status === "finished" &&
                elapsed >= 0 &&
                elapsed <= RECENT &&
                !chron.some(
                    (b, j) =>
                        j > i &&
                        ["live", "finished"].includes(b.status)
                ) &&
                !chron.some(b => b.status === "live")
            ) {

                found.push({
                    f,
                    e,
                    reason: "previous"
                });

                continue;
            }

            if (
                Number.isFinite(eta) &&
                eta >= 0 &&
                eta <= WINDOW
            ) {

                found.push({
                    f,
                    e,
                    reason: "estimated"
                });

                continue;
            }

            if (
                anchored &&
                i === 0 &&
                e.status === "scheduled" &&
                eventEta >= 0 &&
                eventEta <= WINDOW
            ) {

                found.push({
                    f,
                    e,
                    reason: "event"
                });
            }
        }
    }

    return found;
}

function safeEndpoint(s) {

    try {

        const u = new URL(s);
        const h = u.hostname.toLowerCase();

        return (
            u.protocol === "https:" &&
            !u.username &&
            !u.password &&
            !u.port &&
            !u.hash &&
            (
                h === "fcm.googleapis.com" ||
                h === "updates.push.services.mozilla.com" ||
                h === "web.push.apple.com" ||
                h.endsWith(".push.apple.com") ||
                h.endsWith(".notify.windows.com")
            )
        );

    } catch {

        return false;
    }
}

function keyOK(s) {

    return (
        /^[A-Za-z0-9_-]+$/.test(s.p256dh || "") &&
        Buffer.from(s.p256dh, "base64url").length === 65 &&
        /^[A-Za-z0-9_-]+$/.test(s.auth || "") &&
        Buffer.from(s.auth, "base64url").length === 16
    );
}

async function main() {

    const webpush = require("web-push");

    const base = (process.env.SUPABASE_URL || "")
        .trim()
        .replace(/\/$/, "")
        .replace(/\/rest\/v1$/, "");

    const secret = process.env.SUPABASE_SECRET_KEY;
    const priv = process.env.VAPID_PRIVATE_KEY;

    if (!secret || !priv || !base.startsWith("https://")) {

        throw Error("Missing required push configuration");
    }

    async function db(
        table,
        params = {},
        method = "GET",
        data,
        prefer
    ) {

        const url = new URL(base + "/rest/v1/" + table);

        for (const [k, v] of Object.entries(params)) {

            url.searchParams.set(k, String(v));
        }

        const r = await fetch(url, {

            method,

            headers: {
                apikey: secret,
                "Content-Type": "application/json",
                ...(prefer ? { Prefer: prefer } : {})
            },

            body:
                data === undefined
                    ? undefined
                    : JSON.stringify(data),

            redirect: "error",

            signal: AbortSignal.timeout(15000)

        });

        if (!r.ok) {

            throw Error(
                table + " " + method + " HTTP " + r.status
            );
        }

        const text = await r.text();

        return text ? JSON.parse(text) : null;
    }

    async function all(
        table,
        select,
        order,
        filters = {}
    ) {

        let rows = [];
        let offset = 0;

        for (;;) {

            const batch = await db(table, {

                select,
                order,
                ...filters,
                limit: 500,
                offset

            });

            if (!Array.isArray(batch)) {

                throw Error("Invalid database response");
            }

            rows.push(...batch);

            if (!batch.length) {

                return rows;
            }

            offset += batch.length;
        }
    }

    const conf = await db("push_config", {

        select: "public_key",
        id: "eq.1"

    });

    if (!conf?.[0]?.public_key) {

        throw Error("Public VAPID key not registered");
    }

    const pub = conf[0].public_key;

    const crypto = require("node:crypto");

    const ecdh = crypto.createECDH("prime256v1");

    ecdh.setPrivateKey(
        Buffer.from(priv, "base64url")
    );

    if (
        ecdh.getPublicKey().toString("base64url") !== pub
    ) {

        throw Error("VAPID key pair does not match");
    }

    webpush.setVapidDetails(

        "https://ufctime.vercel.app",
        pub,
        priv

    );

    // 테스트 알림 발송

    const tests = await all(

        "push_subscriptions",

        "id,user_id,endpoint,p256dh,auth,test_requested_at,test_claimed_at",

        "id.asc",

        {
            test_requested_at: "not.is.null"
        }

    );

    let testSent = 0;
    let testFailed = 0;

    for (const s of tests) {

        const when = toMs(s.test_requested_at);
        const previous = toMs(s.test_claimed_at);
        const now = Date.now();

        if (
            !safeEndpoint(s.endpoint) ||
            !keyOK(s) ||
            !Number.isFinite(when) ||
            when > now ||
            now - when > 24 * 60 * 60 * 1000 ||
            (
                Number.isFinite(previous) &&
                (
                    when <= previous ||
                    now - previous < 15 * 60 * 1000
                )
            )
        ) {

            continue;
        }

        const claim = await db(

            "push_subscriptions",

            {
                id: "eq." + s.id,

                test_requested_at:
                    "eq." + s.test_requested_at,

                test_claimed_at:
                    s.test_claimed_at
                        ? "eq." + s.test_claimed_at
                        : "is.null"
            },

            "PATCH",

            {
                test_claimed_at:
                    new Date().toISOString()
            },

            "return=representation"

        );

        if (!claim?.length) continue;

        try {

            await webpush.sendNotification(

                {
                    endpoint: s.endpoint,

                    keys: {
                        p256dh: s.p256dh,
                        auth: s.auth
                    }
                },

                JSON.stringify({

                    title: "UFC ALERT · 테스트",

                    body: "이 기기에서 경기 임박 알림을 받을 수 있습니다.",

                    tag: "ufc-test",

                    url: "/dashboard.html"

                }),

                {
                    TTL: 120,
                    timeout: 12000
                }

            );

            testSent++;

        } catch (err) {

            testFailed++;
const code = Number(err?.statusCode);
console.log("Test push failed HTTP:", Number.isFinite(code) ? code : "transport error");

            if (
                [404, 410].includes(Number(err?.statusCode))
            ) {

                await db(
                    "push_subscriptions",
                    { id: "eq." + s.id },
                    "DELETE"
                );
            }
        }
    }

    console.log(
        "Test pushes accepted:",
        testSent,
        "failed:",
        testFailed
    );

    // UFC 경기 데이터 조회

    const [events, fights] = await Promise.all([

        all(

            "events",

            "id,name,name_ko,status,starts_at",

            "id.asc",

            {
                status: "in.(live,scheduled)"
            }

        ),

        all(

            "fights",

            "id,event_id,red_fighter,blue_fighter,red_profile,blue_profile,bout_order,card_type,status,estimated_start_at,finished_observed_at",

            "id.asc"

        )

    ]);

    const due = candidates(events, fights);

    let sent = 0;
    let failed = 0;

    for (const { f, e, reason } of due) {

        const alerts = await all(

            "user_alerts",

            "id,user_id,fight_id,enabled",

            "id.asc",

            {
                fight_id: "eq." + f.id,
                enabled: "eq.true"
            }

        );

        for (const a of alerts) {

            const subs = await all(

                "push_subscriptions",

                "id,user_id,endpoint,p256dh,auth",

                "created_at.desc,id.asc",

                {
                    user_id: "eq." + a.user_id
                }

            );

            const s = subs.find(

                s => safeEndpoint(s.endpoint) && keyOK(s)

            );

            if (!s) continue;

            const current = await db("fights", {

                select: "status",
                id: "eq." + f.id

            });

            const preference = await db("user_alerts", {

                select: "enabled",

                user_id: "eq." + a.user_id,

                fight_id: "eq." + f.id

            });

            if (
                current?.[0]?.status !== "scheduled" ||
                preference?.[0]?.enabled !== true
            ) {

                continue;
            }

            // 중복 알림 방지

            const claimed = await db(

                "push_deliveries",

                {
                    on_conflict: "user_id,fight_id"
                },

                "POST",

                {
                    user_id: a.user_id,
                    fight_id: f.id
                },

                "resolution=ignore-duplicates,return=representation"

            );

            if (!claimed?.length) continue;

            const red =
                f.red_profile?.name_ko ||
                f.red_fighter;

            const blue =
                f.blue_profile?.name_ko ||
                f.blue_fighter;

            const body =

                reason === "previous"

                    ? "직전 경기 종료 확인 · " +
                      red + " 대 " + blue

                    : "예상 시작 임박 · " +
                      red + " 대 " + blue;

            let status = "sent";

            try {

                await webpush.sendNotification(

                    {
                        endpoint: s.endpoint,

                        keys: {
                            p256dh: s.p256dh,
                            auth: s.auth
                        }
                    },

                    JSON.stringify({

                        title: "UFC ALERT · 경기 임박",

                        body,

                        tag: "ufc-" + f.id,

                        url: "/dashboard.html?fight=" + f.id

                    }),

                    {
                        TTL: 180,
                        urgency: "high",
                        timeout: 12000
                    }

                );

                sent++;

            } catch (err) {

                const code = Number(err?.statusCode);

                status =

                    code === 404 || code === 410

                        ? "expired"

                        : Number.isFinite(code)

                            ? "failed"

                            : "uncertain";

                failed++;

                if (status === "expired") {

                    await db(
                        "push_subscriptions",
                        { id: "eq." + s.id },
                        "DELETE"
                    );
                }
            }

            await db(

                "push_deliveries",

                {
                    user_id: "eq." + a.user_id,

                    fight_id: "eq." + f.id
                },

                "PATCH",

                {
                    status,

                    sent_at:
                        status === "sent"
                            ? new Date().toISOString()
                            : null
                }

            );
        }
    }

    console.log(

        "Web Push candidates:",
        due.length,

        "accepted:",
        sent,

        "failed/uncertain:",
        failed

    );

    if (failed || testFailed) {

        process.exitCode = 1;
    }
}

if (require.main === module) {

    main().catch(err => {

        console.error(

            "Web Push:",

            err?.message?.startsWith("Web Push") ||

            /^(Missing|Public VAPID|VAPID key|[a-z_]+ (GET|POST|PATCH|DELETE) HTTP|Invalid database response)/.test(
                err?.message || ""
            )

                ? err.message

                : "configuration or transport error"

        );

        process.exitCode = 1;

    });
}

module.exports = {
    candidates,
    safeEndpoint,
    keyOK
};
