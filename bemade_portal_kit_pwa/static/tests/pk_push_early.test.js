/*
 * Task 5655 (pwa 1.4) — pk_push_early.js: the device card's early state (a
 * plain script of the minimal bundle; here in the unit-test setup bundle:
 * it runs once on load, finds no card, and only defines
 * window.pkPushRules). The rule table, alone and as pk_push.js's status()
 * applies it (one set of rules: both pinned to the same cases), and its DOM
 * effect on a card. Synthetic endpoints and owners only.
 */
import { describe, expect, getFixture, test } from "@odoo/hoot";

import { PK_PUSH_STORE_KEY, createPkPush, pkPushShowState } from "@bemade_portal_kit_pwa/js/pk_push";

const OWNER = "owner-ana";
const EP = "https://push.example.com/ep1";

function rules() {
    return window.pkPushRules;
}

function memoryStorage(value) {
    const data = value ? { [PK_PUSH_STORE_KEY]: JSON.stringify(value) } : {};
    return {
        getItem: (k) => (k in data ? data[k] : null),
        setItem: (k, v) => {
            data[k] = String(v);
        },
        removeItem: (k) => {
            delete data[k];
        },
    };
}

function fakeWin({ ua = "Android", standalone = false, permission = "default", noPush = false } = {}) {
    const win = {
        navigator: { userAgent: ua, maxTouchPoints: 0, serviceWorker: {}, standalone },
        matchMedia: () => ({ matches: standalone }),
        Notification: { permission },
    };
    if (!noPush) {
        win.PushManager = function () {};
    }
    return win;
}

// [case, window options, stored subscription, early state, status() state
// when the browser's subscription is ``EP``]
const CASES = [
    ["iPhone outside the app", { ua: "iPhone", noPush: true }, null, "ios-install", "ios-install"],
    ["iPhone in the app, not asked", { ua: "iPhone", standalone: true }, null, "off", "off"],
    ["no PushManager", { noPush: true }, null, "unsupported", "unsupported"],
    ["refused", { permission: "denied" }, null, "denied", "denied"],
    ["not asked", {}, null, "off", "off"],
    ["granted, the viewer's subscription", { permission: "granted" }, { endpoint: EP, owner: OWNER }, "on", "on"],
    ["granted, someone else's", { permission: "granted" }, { endpoint: EP, owner: "owner-ben" }, "off", "off"],
    ["granted, nothing stored", { permission: "granted" }, null, "off", "off"],
];

describe("pk_push_early", () => {
    test("the plain script publishes window.pkPushRules, frozen, with pk_push.js's store key", () => {
        expect(typeof rules()).toBe("object");
        expect(Object.isFrozen(rules())).toBe(true);
        expect(rules().STORE_KEY).toBe(PK_PUSH_STORE_KEY);
        expect(rules().run(document.createElement("div"))).toBe(null);
    });

    test("earlyState and status() follow the same rules", async () => {
        for (const [name, options, stored, early, confirmed] of CASES) {
            const win = fakeWin(options);
            expect([name, rules().earlyState(win, memoryStorage(stored), OWNER)]).toEqual([name, early]);
            const doc = document.createElement("div");
            doc.innerHTML = `<meta name="pk-push-owner" content="${OWNER}">`;
            const push = createPkPush({
                win,
                doc,
                storage: memoryStorage(stored),
                fetchFn: async () => ({ ok: true, json: async () => ({}) }),
                registration: async () => ({ pushManager: { getSubscription: async () => ({ endpoint: EP }) } }),
            });
            expect([name, (await push.status()).state]).toEqual([name, confirmed]);
        }
    });

    test("granted: the early « on » is corrected by status() when the browser lost the subscription", async () => {
        const win = fakeWin({ permission: "granted" });
        const stored = { endpoint: EP, owner: OWNER };
        expect(rules().earlyState(win, memoryStorage(stored), OWNER)).toBe("on");
        const doc = document.createElement("div");
        doc.innerHTML = `<meta name="pk-push-owner" content="${OWNER}">`;
        const push = createPkPush({
            win,
            doc,
            storage: memoryStorage(stored),
            registration: async () => ({ pushManager: { getSubscription: async () => null } }),
        });
        expect((await push.status()).state).toBe("off");
    });

    test("a broken store reads as empty", () => {
        const storage = { getItem: () => "{not json" };
        expect(rules().readStore(storage)).toEqual({});
        expect(rules().earlyState(fakeWin({ permission: "granted" }), storage, OWNER)).toBe("off");
        expect(rules().readStore(null)).toEqual({});
    });

    test("run: one line of the card shown at once, the others hidden", () => {
        const fixture = getFixture();
        fixture.innerHTML = `
            <div data-pk-push-state="1">
                <p data-pk-push-show="on" hidden="hidden">On</p>
                <div data-pk-push-show="off" hidden="hidden">Off</div>
                <p data-pk-push-show="denied" hidden="hidden">Denied</p>
                <p data-pk-push-show="ios-install" hidden="hidden">Install</p>
                <p data-pk-push-show="unsupported" hidden="hidden">Unsupported</p>
            </div>`;
        const state = rules().run(fixture);
        // This browser's own state (no stored subscription is the viewer's).
        expect(["off", "denied", "unsupported", "ios-install", "on"]).toInclude(state);
        const card = fixture.querySelector("[data-pk-push-state]");
        const shown = [...card.querySelectorAll("[data-pk-push-show]")].filter((el) => !el.hidden);
        expect(shown.map((el) => el.dataset.pkPushShow)).toEqual([state]);
        expect(card.dataset.pkPushCurrent).toBe(state);
        expect(card.dataset.pkPushEarly).toBe(state);
        // The lazy confirm switches lines in one step: never an empty card.
        const other = state === "denied" ? "off" : "denied";
        pkPushShowState(card, other);
        const after = [...card.querySelectorAll("[data-pk-push-show]")].filter((el) => !el.hidden);
        expect(after.map((el) => el.dataset.pkPushShow)).toEqual([other]);
    });
});
