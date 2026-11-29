/** @odoo-module ignore **/
// Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
// Author: Denis Durepos <denis@bemade.org>
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
/**
 * Task 1796: « back » after a save shows the saved state again.
 *
 * The kit's screen refresh (pk_fragments.js) reloads a page shown again by
 * « back » when something was saved after it was rendered, from a
 * ``pageshow`` listener. That listener lives in the LAZY frontend bundle:
 * it is there when the browser restores the page from its back/forward
 * cache, but the chat keeps a live connection (Odoo's bus) that takes the
 * page out of that cache. « Back » then loads the page again from the HTTP
 * cache, ``pageshow`` fires before the lazy bundle runs, and the stale page
 * stayed on screen.
 *
 * This plain script is in ``web.assets_frontend_minimal`` (deferred: it
 * runs as soon as the page is parsed) and does the kit's check with the kit's keys (kept
 * in step with pk_fragments.js / pk_app_nav.js): a page shown again by
 * back / forward, rendered before the last save, reloads (once: the reload
 * is a « reload » navigation), telling the kit's nav stack it replays a
 * back step. Toolkit item: this belongs in the kit.
 */
(function () {
    "use strict";
    var DIRTY_KEY = "pk_dirty_at:v1";
    var NAV_BF_RELOAD_KEY = "pk_nav_bf_reload:v1";

    function navigationType() {
        try {
            var entry = performance.getEntriesByType("navigation")[0];
            return (entry && entry.type) || "navigate";
        } catch (e) {
            return "navigate";
        }
    }

    function isStale() {
        var root = document.querySelector(".o_pk_app");
        if (!root) {
            return false;
        }
        try {
            var dirty = Number(window.sessionStorage.getItem(DIRTY_KEY) || 0);
            var rendered = Number(root.dataset.pkRenderedAt || 0);
            return Boolean(dirty && rendered && dirty > rendered);
        } catch (e) {
            return false;
        }
    }

    // Deferred: this runs once the document is parsed, before « load » /
    // « pageshow » and before the lazy bundle (and any tour) starts: the
    // reload comes first. A bfcache restore does not run it again (the
    // kit's own listener is alive then).
    if (navigationType() === "back_forward" && isStale()) {
        try {
            window.sessionStorage.setItem(NAV_BF_RELOAD_KEY, "1");
        } catch (e) {
            // ignore: the nav stack falls back to the declared parent
        }
        window.location.reload();
    }
})();
