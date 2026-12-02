/*
 * The shell's sheets and lazy bodies (moved to the kit by task 5381, P4c2).
 * Progressive enhancement, inert outside .o_pk_app[data-pk-app-shell].
 *
 * - Sheets: a native <dialog class="o_pk_sheet"> (bemade_portal_kit.pk_sheet)
 *   opened by any [data-pk-sheet-open="<dialog id>"] control; closed by
 *   [data-pk-sheet-close] or a click on the backdrop. A lazy body
 *   (data-pk-lazy-url) is fetched once through pk_fetch, or on EVERY open
 *   with data-pk-lazy-fresh="1" (a history the page can change). An opener
 *   with data-pk-sheet-url loads that body into the shared sheet, fresh on
 *   every open (it is a link to the full page: a new-tab click, or a page
 *   without the sheet, follows the link). A [data-pk-sheet-refetch] link
 *   inside a sheet reloads its body from its href (filter chips), the sheet
 *   staying open. data-pk-sheet-open-on-load: the sheet opens on load (e.g.
 *   a form the server answered an error in).
 * - Lazy rows: a <details data-pk-lazy-url> fetches its body
 *   (.o_pk_lazy_body) on first open; a row « Details » control
 *   ([data-pk-row-expand="<region id>"]) shows / hides that region (a
 *   data-pk-lazy-url region fetches its body on first open) and marks its
 *   .o_pk_row_group « o_pk_row_open »; a refreshed row face
 *   (« pk:fragments ») follows the region it controls.
 * - A loaded body is marked data-pk-loaded="1" ("0" after a failure: retried
 *   on the next open). An answer with nothing in it (no li, a, tr, form,
 *   owl-component, .o_pk_empty, [data-pk-fragment] or [data-pk-lazy-filled],
 *   the explicit marker) reads « Nothing to show. ».
 * - Task 5654: a lazy body behaves like an inline one. Its public
 *   interactions start once it is in (its OWL islands mount, through
 *   pk_lazy_edit's fillLazyBody); what a body held is stopped before it is
 *   replaced (a fresh reopen, a refetch link: no leak, no double mount).
 *   Then « pk:lazy-loaded » (bubbling, from the body) lets the boot hooks
 *   run on it: edit cards (open on load), clamps, form guard, date bounds.
 *   A save inside it refreshes its fragments from its own URL
 *   (pk_fragments.js).
 * - Task 5654: prefetch on finger-down. A « pointerdown » (finger, pen or
 *   the main mouse button; never a hover) on an opener whose body is still
 *   to fetch — [data-pk-sheet-open] (its sheet's data-pk-lazy-url, or its
 *   data-pk-sheet-url), the <summary> of a <details data-pk-lazy-url>, a
 *   [data-pk-row-expand] of a lazy region — starts the fetch; the click /
 *   toggle that follows takes that answer (one request per tap). An answer
 *   is kept per full URL for 10 s, used once, and dropped by any save
 *   (« pk:saved »).
 *
 * Exports openSheet(id), bootSheets() (what runs on load), prefetchBody(url)
 * and LAZY_FILLED (what counts as content).
 */
import { _t } from "@web/core/l10n/translation";
import { pkFetch } from "@bemade_portal_kit/js/pk_fetch";
import { clearLazyBody, fillLazyBody } from "@bemade_portal_kit/js/pk_lazy_edit";

function app() {
    return document.querySelector(".o_pk_app[data-pk-app-shell]");
}

// ------------------------------------------------------------ lazy load
/** What makes a fetched body content (else « Nothing to show. »). */
export const LAZY_FILLED =
    "li, a, tr, form, owl-component, .o_pk_empty, [data-pk-fragment], [data-pk-lazy-filled]";
const PREFETCH_TTL_MS = 10000;
// url -> {promise, at}: a body fetched on finger-down, taken by the open.
const prefetched = new Map();

/** Start fetching the body at ``url`` (kept 10 s for the open that follows). */
export function prefetchBody(url) {
    if (!url) {
        return;
    }
    const kept = prefetched.get(url);
    if (kept && Date.now() - kept.at < PREFETCH_TTL_MS) {
        return;
    }
    const promise = pkFetch(url, { as: "html", toast: false });
    // Never an unhandled rejection: the open that takes it handles it.
    promise.catch(() => {});
    prefetched.set(url, { promise, at: Date.now() });
}

function fetchBody(url) {
    const kept = prefetched.get(url);
    prefetched.delete(url);
    if (kept && Date.now() - kept.at < PREFETCH_TTL_MS) {
        return kept.promise;
    }
    return pkFetch(url, { as: "html" });
}

function emptyNote(text) {
    const note = document.createElement("p");
    note.className = "o_pk_empty";
    note.textContent = text;
    return note;
}

async function loadLazy(container, url, target) {
    if (!url || !target || container.dataset.pkLoaded === "1") {
        return;
    }
    container.dataset.pkLoaded = "1";
    let html;
    try {
        html = await fetchBody(url);
    } catch {
        container.dataset.pkLoaded = "0"; // retry on next open
        clearLazyBody(target, emptyNote(_t("Could not load. Close and open again to retry.")));
        return;
    }
    const probe = document.createElement("template");
    probe.innerHTML = html;
    if (!probe.content.querySelector(LAZY_FILLED)) {
        clearLazyBody(target, emptyNote(_t("Nothing to show.")));
        return;
    }
    try {
        await fillLazyBody(target, html);
    } catch {
        // An island that failed to start: the rest of the body stays.
    }
    // The boot hooks enhance the injected body (edit cards, clamps, form
    // guard, date bounds), its islands mounted.
    target.dispatchEvent(new CustomEvent("pk:lazy-loaded", { bubbles: true }));
}

// <details> « toggle » does not bubble: listen in the capture phase.
document.addEventListener(
    "toggle",
    (ev) => {
        const details = ev.target;
        if (
            details instanceof HTMLDetailsElement &&
            details.open &&
            details.dataset.pkLazyUrl &&
            details.closest(".o_pk_app")
        ) {
            loadLazy(details, details.dataset.pkLazyUrl, details.querySelector(".o_pk_lazy_body"));
        }
    },
    true
);

// A row's « Details » control: a button, not a <details>, so the row's main
// link stays one stretched link and the detail spans the row's full width.
document.addEventListener("click", (ev) => {
    const toggle = ev.target.closest && ev.target.closest("[data-pk-row-expand]");
    if (!toggle || !toggle.closest(".o_pk_app")) {
        return;
    }
    const region = document.getElementById(toggle.dataset.pkRowExpand);
    if (!region) {
        return;
    }
    ev.preventDefault();
    const open = region.hidden;
    region.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.closest(".o_pk_row_group")?.classList.toggle("o_pk_row_open", open);
    if (open && region.dataset.pkLazyUrl) {
        loadLazy(region, region.dataset.pkLazyUrl, region.querySelector(".o_pk_lazy_body"));
    }
});

document.addEventListener("pk:fragments", () => {
    for (const toggle of document.querySelectorAll(".o_pk_app [data-pk-row-expand]")) {
        const region = document.getElementById(toggle.dataset.pkRowExpand);
        if (region) {
            toggle.setAttribute("aria-expanded", region.hidden ? "false" : "true");
        }
    }
});

// --------------------------------------------------------------- sheets
function refetchSheet(dialog, url) {
    const body = dialog.querySelector(".o_pk_sheet_body");
    dialog.dataset.pkLoaded = "0";
    const loading = document.createElement("p");
    loading.className = "o_pk_empty o_pk_lazy_loading";
    loading.textContent = _t("Loading…");
    clearLazyBody(body, loading);
    return loadLazy(dialog, url, body);
}

/** Open the sheet ``id`` (its lazy body loaded, or reloaded when fresh). */
export function openSheet(id) {
    const dialog = document.getElementById(id);
    if (!dialog || typeof dialog.showModal !== "function") {
        return;
    }
    if (!dialog.open) {
        dialog.showModal();
    }
    if (dialog.dataset.pkLazyUrl) {
        if (dialog.dataset.pkLazyFresh === "1") {
            refetchSheet(dialog, dialog.dataset.pkLazyUrl);
            return;
        }
        loadLazy(dialog, dialog.dataset.pkLazyUrl, dialog.querySelector(".o_pk_sheet_body"));
    }
}

document.addEventListener("click", (ev) => {
    const root = app();
    if (!root || !root.contains(ev.target)) {
        return;
    }
    const opener = ev.target.closest("[data-pk-sheet-open]");
    if (opener) {
        const url = opener.dataset.pkSheetUrl;
        if (url) {
            const dialog = document.getElementById(opener.dataset.pkSheetOpen);
            if (!dialog || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) {
                return;
            }
            dialog.dataset.pkLazyUrl = url;
            dialog.dataset.pkLazyFresh = "1";
        }
        ev.preventDefault();
        openSheet(opener.dataset.pkSheetOpen);
        return;
    }
    const refetch = ev.target.closest("dialog.o_pk_sheet [data-pk-sheet-refetch]");
    if (refetch && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey) {
        ev.preventDefault();
        refetchSheet(refetch.closest("dialog"), refetch.getAttribute("href"));
        return;
    }
    const closer = ev.target.closest("[data-pk-sheet-close]");
    if (closer) {
        const dialog = closer.closest("dialog");
        if (dialog) {
            dialog.close();
        }
        return;
    }
    // A click on the backdrop lands on the <dialog> itself.
    if (ev.target instanceof HTMLDialogElement && ev.target.classList.contains("o_pk_sheet")) {
        const rect = ev.target.getBoundingClientRect();
        const inside =
            ev.clientX >= rect.left && ev.clientX <= rect.right &&
            ev.clientY >= rect.top && ev.clientY <= rect.bottom;
        if (!inside) {
            ev.target.close();
        }
    }
});

// ------------------------------------------------------------- prefetch
/** The body URL a finger-down on ``target`` will open, if still to fetch. */
function prefetchUrl(target, ev) {
    const opener = target.closest("[data-pk-sheet-open]");
    if (opener) {
        if (opener.dataset.pkSheetUrl) {
            // A modified click follows the link (no sheet).
            return ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey ? null : opener.dataset.pkSheetUrl;
        }
        const dialog = document.getElementById(opener.dataset.pkSheetOpen);
        const url = dialog && dialog.dataset.pkLazyUrl;
        return url && (dialog.dataset.pkLazyFresh === "1" || dialog.dataset.pkLoaded !== "1") ? url : null;
    }
    const summary = target.closest("summary");
    const details = summary && summary.parentElement;
    if (details instanceof HTMLDetailsElement && details.dataset.pkLazyUrl) {
        return !details.open && details.dataset.pkLoaded !== "1" ? details.dataset.pkLazyUrl : null;
    }
    const toggle = target.closest("[data-pk-row-expand]");
    const region = toggle && document.getElementById(toggle.dataset.pkRowExpand);
    if (region && region.hidden && region.dataset.pkLazyUrl && region.dataset.pkLoaded !== "1") {
        return region.dataset.pkLazyUrl;
    }
    return null;
}

document.addEventListener(
    "pointerdown",
    (ev) => {
        // Finger, pen or the main mouse button (never a hover).
        if (ev.button !== 0 || !(ev.target instanceof Element)) {
            return;
        }
        const root = app();
        if (!root || !root.contains(ev.target)) {
            return;
        }
        prefetchBody(prefetchUrl(ev.target, ev));
    },
    { capture: true, passive: true }
);

// A save makes every kept answer stale.
document.addEventListener("pk:saved", () => prefetched.clear());

/** What runs on load (exported for the tests). */
export function bootSheets() {
    const root = app();
    const reopen = root && root.querySelector("dialog.o_pk_sheet[data-pk-sheet-open-on-load]");
    if (reopen) {
        openSheet(reopen.id);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootSheets);
} else {
    bootSheets();
}
