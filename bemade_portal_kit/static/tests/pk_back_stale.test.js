/*
 * Task 5589 — pk_back_stale.js: the early « back » check (a plain script in
 * web.assets_frontend_minimal, here in the unit-test setup bundle: it runs
 * once on load, outside any shell, and only defines window.pkBackStale).
 * Its keys are the kit modules' keys (one set: a drift fails here), and
 * isStale() answers like pk_fragments' pageIsStale(). Synthetic fixtures.
 */
import { describe, expect, getFixture, test } from "@odoo/hoot";

import { NAV_BF_RELOAD_KEY } from "@bemade_portal_kit/js/pk_app_nav";
import { DIRTY_KEY, pageIsStale } from "@bemade_portal_kit/js/pk_fragments";

function api() {
    return window.pkBackStale;
}

function mount(renderedAt) {
    const stamp = renderedAt === undefined ? "" : ` data-pk-rendered-at="${renderedAt}"`;
    getFixture().innerHTML = `<div class="o_pk_app" data-pk-app-shell="1"${stamp}></div>`;
}

function dirty(at) {
    if (at === undefined) {
        window.sessionStorage.removeItem(DIRTY_KEY);
    } else {
        window.sessionStorage.setItem(DIRTY_KEY, String(at));
    }
}

describe("pk_back_stale", () => {
    test("the plain script publishes window.pkBackStale, frozen, not reloading", () => {
        expect(typeof api()).toBe("object");
        expect(Object.isFrozen(api())).toBe(true);
        expect(typeof api().isStale).toBe("function");
        // The unit-test page is no shell page shown again by « back ».
        expect(api().reloading).toBe(false);
    });

    test("its keys are the kit modules' keys (one set)", () => {
        expect(api().DIRTY_KEY).toBe(DIRTY_KEY);
        expect(api().NAV_BF_RELOAD_KEY).toBe(NAV_BF_RELOAD_KEY);
    });

    test("no shell root: not stale", () => {
        dirty(5000);
        expect(api().isStale()).toBe(false);
        dirty();
    });

    test("no stamp: not stale", () => {
        mount(1000);
        dirty();
        expect(api().isStale()).toBe(false);
        expect(pageIsStale()).toBe(false);
    });

    test("no render time on the root: not stale", () => {
        mount();
        dirty(5000);
        expect(api().isStale()).toBe(false);
        dirty();
    });

    test("saved before the render: not stale", () => {
        mount(1000);
        dirty(900);
        expect(api().isStale()).toBe(false);
        dirty(1000);
        expect(api().isStale()).toBe(false);
        expect(pageIsStale()).toBe(false);
        dirty();
    });

    test("saved after the render: stale", () => {
        mount(1000);
        dirty(1500);
        expect(api().isStale()).toBe(true);
        expect(pageIsStale()).toBe(true);
        dirty();
    });

    test("a stamp that is no number: not stale", () => {
        mount(1000);
        dirty("x");
        expect(api().isStale()).toBe(false);
        dirty();
    });
});
