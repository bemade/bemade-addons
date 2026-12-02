/*
 * Task 5199 (P4a) — pk_fragments: the screen refresh moved to the kit.
 * Key patterns, matching, applying a fragment answer (swap, missing, keep,
 * lists), the consumer markers and the « back » dirty stamp (task 5543: the
 * old sc_dirty_at:v1 key is not read any more). Task 5654: the regions of a
 * lazy body refresh from the body's own URL, never emptied; the page is asked
 * for the others only. Synthetic fixtures only.
 */
import { describe, expect, getFixture, mockFetch, test } from "@odoo/hoot";

import {
    applyFragments,
    applyLazyBody,
    DIRTY_KEY,
    flushFragments,
    FRAGMENTS_HEADER,
    lazyHolderOf,
    markDirty,
    matchFragmentKeys,
    pageIsStale,
    patternToRegExp,
    registerRefreshMarkers,
    requestRefresh,
} from "@bemade_portal_kit/js/pk_fragments";

function mount(html, renderedAt = 1000) {
    getFixture().innerHTML = `<div class="o_pk_app" data-pk-app-shell="1" data-pk-rendered-at="${renderedAt}">${html}</div>`;
    return getFixture();
}

function clearDirty() {
    window.sessionStorage.removeItem(DIRTY_KEY);
    window.sessionStorage.removeItem("sc_dirty_at:v1");
}

describe("pk_fragments", () => {
    test("the wire names are the kit's", () => {
        expect(FRAGMENTS_HEADER).toBe("X-Pk-Fragments");
        expect(DIRTY_KEY).toBe("pk_dirty_at:v1");
    });

    test("a pattern's * matches within one segment only", () => {
        const re = patternToRegExp("res.partner:*:hero");
        expect(re.test("res.partner:12:hero")).toBe(true);
        expect(re.test("res.partner:12:x:hero")).toBe(false);
        expect(patternToRegExp("page:list:*").test("page:list:rows")).toBe(true);
        expect(patternToRegExp("a.b:1:x").test("aXb:1:x")).toBe(false);
    });

    test("matchFragmentKeys lists each matching key once", () => {
        mount(`<p data-pk-fragment="m:1:a"></p><p data-pk-fragment="m:1:a"></p>
               <p data-pk-fragment="m:2:a"></p><p data-pk-fragment="n:1:a"></p>
               <p data-sc-fragment="m:3:a"></p>`);
        expect(matchFragmentKeys(["m:*:a"])).toEqual(["m:1:a", "m:2:a"]);
        expect(matchFragmentKeys([])).toEqual([]);
    });

    test("applyFragments swaps, empties the missing and keeps the kept", () => {
        const root = mount(`<div data-pk-fragment="m:1:a">old</div>
               <div data-pk-fragment="m:1:b">gone</div>
               <div data-pk-fragment="m:1:c" data-pk-fragment-keep="1">kept</div>`);
        const events = [];
        const listener = (ev) => events.push(ev.detail.keys);
        document.addEventListener("pk:fragments", listener);
        const swapped = applyFragments({
            fragments: { "m:1:a": '<div data-pk-fragment="m:1:a">new</div>' },
            missing: ["m:1:b", "m:1:c"],
        });
        document.removeEventListener("pk:fragments", listener);
        expect(swapped).toEqual(["m:1:a"]);
        expect(events).toEqual([["m:1:a"]]);
        expect(root.querySelector('[data-pk-fragment="m:1:a"]').textContent).toBe("new");
        const gone = root.querySelector('[data-pk-fragment="m:1:b"]');
        expect(gone.hidden).toBe(true);
        expect(gone.textContent).toBe("");
        expect(root.querySelector('[data-pk-fragment="m:1:c"]').textContent).toBe("kept");
    });

    test("a node holding an OWL island is never swapped", () => {
        const root = mount('<div data-pk-fragment="m:1:a"><owl-component></owl-component></div>');
        expect(applyFragments({ fragments: { "m:1:a": '<div data-pk-fragment="m:1:a">x</div>' } })).toEqual([]);
        expect(root.querySelector("owl-component")).not.toBe(null);
    });

    test("a list keeps its live items, takes the fresh order and the fold state", () => {
        const root = mount(`<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list">
                <li data-pk-fragment-item="i1">one</li><li data-pk-fragment-item="i2">two</li>
                <details data-pk-keep-open="f" open=""><summary>f</summary></details></ul>`);
        const liveOne = root.querySelector('[data-pk-fragment-item="i1"]');
        applyFragments({
            fragments: {
                "page:l:rows": `<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list">
                    <li data-pk-fragment-item="i2">two</li><li data-pk-fragment-item="i1">fresh</li>
                    <details data-pk-keep-open="f"><summary>f</summary></details></ul>`,
            },
        });
        const items = [...root.querySelectorAll("[data-pk-fragment-item]")];
        expect(items.map((el) => el.dataset.pkFragmentItem)).toEqual(["i2", "i1"]);
        expect(items[1]).toBe(liveOne);
        expect(root.querySelector("details").open).toBe(true);
    });

    test("a list with data-pk-fragment-keep-empty stays shown without items", () => {
        const root = mount(`<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list" data-pk-fragment-keep-empty="1">
                <li data-pk-fragment-item="i1">one</li></ul>`);
        applyFragments({
            fragments: {
                "page:l:rows": '<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list" data-pk-fragment-keep-empty="1"><li>none</li></ul>',
            },
        });
        const list = root.querySelector('[data-pk-fragment="page:l:rows"]');
        expect(list.hidden).toBe(false);
        expect(list.textContent.trim()).toBe("none");
    });

    test("consumer markers: an item being edited holds its list; a read view keeps hidden", () => {
        registerRefreshMarkers({ editing: ["[data-test-editing]"], keepsHidden: ["[data-test-view]"] });
        const root = mount(`<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list">
                <li data-pk-fragment-item="i1" data-test-editing="1">one</li><li data-pk-fragment-item="i2">two</li></ul>
                <div data-pk-fragment="m:1:read" data-test-view="read" hidden="">old</div>`);
        applyFragments({
            fragments: {
                "page:l:rows": `<ul data-pk-fragment="page:l:rows" data-pk-fragment-mode="list">
                    <li data-pk-fragment-item="i2">two</li></ul>`,
                "m:1:read": '<div data-pk-fragment="m:1:read" data-test-view="read">new</div>',
            },
        });
        expect([...root.querySelectorAll("[data-pk-fragment-item]")].length).toBe(2);
        const read = root.querySelector('[data-pk-fragment="m:1:read"]');
        expect(read.textContent).toBe("new");
        expect(read.hidden).toBe(true);
    });

    test("markDirty / pageIsStale compare the save with the render time", () => {
        clearDirty();
        mount("", 1000);
        expect(pageIsStale()).toBe(false);
        markDirty(900);
        expect(pageIsStale()).toBe(false);
        markDirty(1500);
        expect(window.sessionStorage.getItem(DIRTY_KEY)).toBe("1500");
        expect(pageIsStale()).toBe(true);
        markDirty(1200);
        expect(window.sessionStorage.getItem(DIRTY_KEY)).toBe("1500");
        clearDirty();
    });

    test("task 5543: the old sc_dirty_at:v1 stamp is not read any more", () => {
        clearDirty();
        window.sessionStorage.setItem("sc_dirty_at:v1", "2000");
        mount("", 1000);
        expect(pageIsStale()).toBe(false);
        expect(window.sessionStorage.getItem(DIRTY_KEY)).toBe(null);
        clearDirty();
    });

    test("the old data-sc-* markers are not read any more", () => {
        clearDirty();
        getFixture().innerHTML =
            '<div class="o_pk_app" data-pk-app-shell="1" data-sc-rendered-at="1000"><p data-sc-fragment="m:1:a"></p></div>';
        markDirty(5000);
        expect(pageIsStale()).toBe(false);
        expect(matchFragmentKeys(["m:*:a"])).toEqual([]);
        clearDirty();
    });
    // ------------------------------------------------------- task 5654
    const LAZY_PAGE = `<div data-pk-fragment="m:1:row">row</div>
        <dialog class="o_pk_sheet" data-pk-lazy-url="/pk/t/body" data-pk-loaded="1">
            <div class="o_pk_sheet_head"><span data-pk-fragment="m:1:head">head</span></div>
            <div class="o_pk_sheet_body">
                <p data-pk-fragment="m:1:body">body</p>
                <p data-pk-fragment="m:1:extra">extra</p>
            </div>
        </dialog>`;

    test("task 5654: lazyHolderOf names the lazy body's container, not its head", () => {
        const root = mount(LAZY_PAGE);
        const dialog = root.querySelector("dialog");
        expect(lazyHolderOf(root.querySelector('[data-pk-fragment="m:1:body"]'))).toBe(dialog);
        expect(lazyHolderOf(root.querySelector('[data-pk-fragment="m:1:head"]'))).toBe(null);
        expect(lazyHolderOf(root.querySelector('[data-pk-fragment="m:1:row"]'))).toBe(null);
    });

    test("task 5654: a page answer never empties a lazy body's region", () => {
        const root = mount(LAZY_PAGE);
        applyFragments({ fragments: {}, missing: ["m:1:body", "m:1:row"] });
        const body = root.querySelector('[data-pk-fragment="m:1:body"]');
        expect(body.hidden).toBe(false);
        expect(body.textContent).toBe("body");
        expect(root.querySelector('[data-pk-fragment="m:1:row"]').hidden).toBe(true);
    });

    test("task 5654: applyLazyBody swaps from the body's render, keeps what it lacks", () => {
        const root = mount(LAZY_PAGE);
        const swapped = applyLazyBody(root.querySelector("dialog"),
            '<p data-pk-fragment="m:1:body">fresh</p>', ["m:1:body", "m:1:extra"]);
        expect(swapped).toEqual(["m:1:body"]);
        expect(root.querySelector('[data-pk-fragment="m:1:body"]').textContent).toBe("fresh");
        const extra = root.querySelector('[data-pk-fragment="m:1:extra"]');
        expect(extra.textContent).toBe("extra");
        expect(extra.hidden).toBe(false);
    });

    test("task 5654: a save refreshes the body from its URL, the page for the rest", async () => {
        const root = mount(LAZY_PAGE);
        const calls = [];
        mockFetch((input, init) => {
            const url = String(input);
            const headers = new Headers((init && init.headers) || {});
            calls.push({ url, keys: headers.get("X-Pk-Fragments") });
            if (url.includes("/pk/t/body")) {
                return new Response('<p data-pk-fragment="m:1:body">body 2</p>', {
                    status: 200, headers: { "Content-Type": "text/html" },
                });
            }
            return new Response(JSON.stringify({
                fragments: {
                    "m:1:row": '<div data-pk-fragment="m:1:row">row 2</div>',
                    "m:1:head": '<span data-pk-fragment="m:1:head">head 2</span>',
                },
                missing: [],
            }), { status: 200, headers: { "Content-Type": "application/json" } });
        });
        requestRefresh(["m:1:*"], { immediate: true });
        await flushFragments();
        const page = calls.find((call) => !call.url.includes("/pk/t/body"));
        expect(page.keys.split(",").sort()).toEqual(["m:1:head", "m:1:row"]);
        expect(calls.filter((call) => call.url.includes("/pk/t/body"))).toHaveLength(1);
        expect(root.querySelector('[data-pk-fragment="m:1:row"]').textContent).toBe("row 2");
        expect(root.querySelector('[data-pk-fragment="m:1:head"]').textContent).toBe("head 2");
        expect(root.querySelector('[data-pk-fragment="m:1:body"]').textContent).toBe("body 2");
        const extra = root.querySelector('[data-pk-fragment="m:1:extra"]');
        expect(extra.hidden).toBe(false);
        expect(extra.textContent).toBe("extra");
    });
});
