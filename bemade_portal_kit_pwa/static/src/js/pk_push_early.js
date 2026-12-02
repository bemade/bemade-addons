/** @odoo-module ignore **/
// Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
// Author: Denis Durepos <denis@bemade.org>
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
/**
 * Task 5655 (pwa 1.4): the phone notification card's state, early.
 *
 * « Settings › Notifications »'s device card ([data-pk-push-state]) waited
 * for the lazy shell bundle, then for pk_push.js's status(), which for a
 * granted permission awaits the service worker (up to 10 s): the card
 * stayed empty that long. This PLAIN script (no module, no import) is in
 * ``bemade_portal_kit.assets_shell_minimal``, deferred, before the lazy
 * bundle: it shows at once the line it can tell without a promise, and
 * pk_push.js confirms or corrects it later.
 *
 * It holds THE rules of the state (pk_push.js reads them from
 * ``window.pkPushRules``; one copy): an iPhone / iPad outside the installed
 * app → « ios-install »; no service worker / PushManager / Notification →
 * « unsupported »; permission « denied »; not granted → « off »; granted →
 * « on » when this browser's stored subscription (``pk_push:v1``) is the
 * viewer's (``meta[name=pk-push-owner]``), else « off » (pk_push.js then
 * checks the subscription itself).
 *
 * API: ``window.pkPushRules`` (frozen) = ``{STORE_KEY, isIos(nav),
 * isStandalone(win), supported(win), baseState(win), readStore(storage),
 * earlyState(win, storage, owner), showState(card, state), run(doc)}``.
 */
(function () {
    "use strict";
    var STORE_KEY = "pk_push:v1";

    /** An iPhone / iPad (iPadOS reports a Mac with touch). */
    function isIos(nav) {
        var ua = (nav && nav.userAgent) || "";
        return /iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && ((nav && nav.maxTouchPoints) || 0) > 1);
    }

    function isStandalone(win) {
        return Boolean(
            (win.matchMedia && win.matchMedia("(display-mode: standalone)").matches) ||
                (win.navigator && win.navigator.standalone === true)
        );
    }

    function supported(win) {
        return Boolean(win.navigator && win.navigator.serviceWorker && win.PushManager && win.Notification);
    }

    /** The state without the subscription: a state, or « granted ». */
    function baseState(win) {
        if (isIos(win.navigator) && !isStandalone(win)) {
            return "ios-install";
        }
        if (!supported(win)) {
            return "unsupported";
        }
        var permission = win.Notification.permission;
        if (permission === "denied") {
            return "denied";
        }
        return permission === "granted" ? "granted" : "off";
    }

    function readStore(storage) {
        try {
            return JSON.parse((storage && storage.getItem(STORE_KEY)) || "null") || {};
        } catch (e) {
            return {};
        }
    }

    /** The state shown before pk_push.js checks the subscription. */
    function earlyState(win, storage, owner) {
        var base = baseState(win);
        if (base !== "granted") {
            return base;
        }
        var stored = readStore(storage);
        return stored.endpoint && stored.owner && stored.owner === owner ? "on" : "off";
    }

    /** Show the line of ``state`` in a [data-pk-push-state] card. */
    function showState(card, state) {
        if (!card) {
            return false;
        }
        var lines = card.querySelectorAll("[data-pk-push-show]");
        for (var i = 0; i < lines.length; i++) {
            lines[i].hidden = lines[i].getAttribute("data-pk-push-show") !== state;
        }
        card.setAttribute("data-pk-push-current", state);
        return true;
    }

    function run(doc) {
        var card = doc.querySelector("[data-pk-push-state]");
        if (!card) {
            return null;
        }
        var storage = null;
        try {
            storage = window.localStorage;
        } catch (e) {
            storage = null;
        }
        var meta = doc.querySelector('meta[name="pk-push-owner"]');
        var state = earlyState(window, storage, meta ? meta.getAttribute("content") : null);
        showState(card, state);
        card.setAttribute("data-pk-push-early", state);
        return state;
    }

    window.pkPushRules = Object.freeze({
        STORE_KEY: STORE_KEY,
        isIos: isIos,
        isStandalone: isStandalone,
        supported: supported,
        baseState: baseState,
        readStore: readStore,
        earlyState: earlyState,
        showState: showState,
        run: run,
    });

    // Deferred: the document is parsed (« interactive »).
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () {
            run(document);
        });
    } else {
        run(document);
    }
})();
