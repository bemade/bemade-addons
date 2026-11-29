/** @odoo-module ignore **/
// Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
// Author: Denis Durepos <denis@bemade.org>
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
/**
 * Task 5589 (kit 1.18.1): the early « back » check.
 *
 * A page shown again by back / forward that was drawn before the last save
 * (``pk_dirty_at:v1``, the save's server time, newer than the shell root's
 * ``data-pk-rendered-at``) reloads. pk_fragments.js does it from a
 * ``pageshow`` listener in the LAZY bundle: that works when the browser
 * restores the page from its back/forward cache (the listener is alive).
 * Whatever keeps a page out of that cache (the chat's live connection,
 * ``Cache-Control: no-store``, an unload handler) makes « back » load the
 * page again from the HTTP cache: ``pageshow`` then fires before the lazy
 * bundle runs, and the stale page stayed on screen.
 *
 * This PLAIN script (no module, no import: it runs as soon as the page is
 * parsed) is in ``web.assets_frontend_minimal``, deferred, before the lazy
 * bundle. On a back_forward navigation, in the shell, it reloads a stale
 * page, once (the reload is a « reload » navigation), and sets
 * ``pk_nav_bf_reload:v1`` so the nav stack (pk_app_nav.js) treats the
 * reload as the back step. The root then carries
 * ``data-pk-stale-reload``, and the lazy scripts leave the page alone (the
 * nav stack steps back on the page drawn again). Inert outside the shell.
 *
 * The keys are the kit modules' (pk_fragments.DIRTY_KEY,
 * pk_app_nav.NAV_BF_RELOAD_KEY): a unit test fails if they ever differ.
 *
 * API, for a consumer that wants to ask: ``window.pkBackStale`` (frozen)
 * = ``{DIRTY_KEY, NAV_BF_RELOAD_KEY, isStale(), reloading}``.
 */
(function () {
    "use strict";
    var DIRTY_KEY = "pk_dirty_at:v1";
    var NAV_BF_RELOAD_KEY = "pk_nav_bf_reload:v1";

    function root() {
        return document.querySelector(".o_pk_app[data-pk-app-shell]");
    }

    function navigationType() {
        try {
            var entry = performance.getEntriesByType("navigation")[0];
            return (entry && entry.type) || "navigate";
        } catch (e) {
            return "navigate";
        }
    }

    /** Was something saved after this page was rendered? */
    function isStale() {
        var app = root();
        if (!app) {
            return false;
        }
        try {
            var dirty = Number(window.sessionStorage.getItem(DIRTY_KEY) || 0);
            var rendered = Number(app.dataset.pkRenderedAt || 0);
            return Boolean(dirty && rendered && dirty > rendered);
        } catch (e) {
            return false;
        }
    }

    // Deferred: the document is parsed, « load » / « pageshow » and the
    // lazy bundle (and any tour) come later. A bfcache restore does not run
    // this again: pk_fragments.js's listener is alive then.
    var reloading = navigationType() === "back_forward" && isStale();

    window.pkBackStale = Object.freeze({
        DIRTY_KEY: DIRTY_KEY,
        NAV_BF_RELOAD_KEY: NAV_BF_RELOAD_KEY,
        isStale: isStale,
        reloading: reloading,
    });

    if (reloading) {
        root().setAttribute("data-pk-stale-reload", "1");
        try {
            window.sessionStorage.setItem(NAV_BF_RELOAD_KEY, "1");
        } catch (e) {
            // ignore: the nav stack falls back to the declared parent
        }
        window.location.reload();
    }
})();
