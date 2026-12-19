/* Homeschool practice — the portal lesson screen (touch first, iPad).
 *
 * The server decides what comes next, XP, quests and rewards, and records the answer;
 * this screen shows an item and sends back the answer with two silent timings measured
 * from the moment the item is on screen: the first touch and the submit. Right or wrong
 * shows the instant he answers (the item carries its answer); the next item arrives with
 * the server's reply while the feedback is on screen. No clock, no countdown, no speed is
 * ever shown. Plain script (no build step), Safari on iPadOS 17+. */
(function () {
    "use strict";
    var API = "/my/homeschool/practice/api";
    var PENDING = "hp-pending-answer";
    var app = document.getElementById("app");
    // The way out of the game (✕ on the home screen): the portal app's « Today »
    // (or the stock portal's homeschool page when the app is off), set by the server.
    var EXIT_URL = document.body.getAttribute("data-exit-url") || "/my/homeschool";
    // A quest started from the portal's « Today » card (?quest=<id>): opened once.
    var startQuest = +(new URLSearchParams(window.location.search).get("quest") || 0);
    var INPUT = window.matchMedia && window.matchMedia("(pointer: coarse)").matches ? "touch" : "mouse";
    var L = {};
    // Misses in a row inside one choices unit before its trick shows on the card by itself.
    var TRICK_AFTER = 2;
    var FIGURE = /^data:image\/svg\+xml;base64,[A-Za-z0-9+\/=]+$/;
    var state = { home: null, session: null, item: null, typed: "", shownAt: 0, firstTouch: null, hintUsed: false, busy: false, onHome: false };

    // ------------------------------------------------------------------ utils
    function esc(s) {
        return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
            return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
        });
    }
    function h(html) { state.onHome = false; app.innerHTML = html; fit(); }
    // A card never scrolls: when the page is taller than the screen, the figure, the prompt,
    // the choices and the intro text step down in size until everything fits (UC-24, UC-25).
    var FIT = [[".hp-prompt", 84, 24], [".hp-choice", 40, 20], [".hp-intro-card p", 28, 17], [".hp-trick", 26, 17],
        [".hp-tile", 34, 17], [".hp-left", 30, 17], [".hp-word", 34, 20]];
    var FIGURE_MIN = 110;
    var DRAW_MIN = 96;  // a drawn board never gets smaller than this (its parts stay finger-sized)
    // the tile board's boxes step down too (task 137): a 4-pair matching card on a sideways
    // iPad is taller than the screen at full size; never under a finger-sized floor
    // the word tiles (task 143) never under 48 px high: still an easy tap
    var BOXES = [[".hp-slot", 52], [".hp-left", 48], [".hp-tile", 48], [".hp-tray", 64], [".hp-word", 48]];
    function overflows() { return document.documentElement.scrollHeight > window.innerHeight + 1; }
    function fit() {
        FIT.concat(BOXES).forEach(function (f) { app.querySelectorAll(f[0]).forEach(function (el) { el.style.fontSize = ""; el.style.minHeight = ""; }); });
        var figure = app.querySelector(".hp-figure");
        if (figure) { figure.style.height = ""; }
        // the drawn boards (task 142): the number line and the shapes step down like a figure
        var drawn = app.querySelectorAll(".hp-draw svg");
        drawn.forEach(function (el) { el.style.maxHeight = ""; });
        // the feedback bar is fixed at the bottom: it must never hide the card under it (the
        // choices after a miss, « Vérifier » while he fixes red tiles), so the card fits above it
        var lesson = app.querySelector(".hp-lesson"), bar = lesson && app.querySelector(".hp-feedback");
        if (lesson) { lesson.style.paddingBottom = bar && bar.offsetHeight ? (bar.offsetHeight + 28) + "px" : ""; }
        var board = app.querySelector(".hp-tiles-lesson");
        // An expression (« 65 + ___ = 100 », non-breaking spaces only) stays on one line: when it
        // is wider than the card, it gets smaller instead of breaking inside a number (UC-26).
        app.querySelectorAll(".hp-prompt").forEach(function (el) {
            if (/[ \t\n]/.test(el.textContent)) { return; }
            for (var i = 0; i < 20; i++) {
                var size = parseFloat(getComputedStyle(el).fontSize);
                if (el.offsetHeight <= size * 1.6 || size <= FIT[0][2]) { break; }
                el.style.fontSize = Math.max(FIT[0][2], Math.round(size * 0.9)) + "px";
            }
        });
        for (var step = 0; step < 40 && overflows(); step++) {
            var shrunk = false;
            if (figure) {
                var tall = figure.getBoundingClientRect().height;
                if (tall > FIGURE_MIN) { figure.style.height = Math.max(FIGURE_MIN, Math.round(tall * 0.9)) + "px"; shrunk = true; }
            }
            drawn.forEach(function (el) {
                var high = el.getBoundingClientRect().height;
                if (high > DRAW_MIN) { el.style.maxHeight = Math.max(DRAW_MIN, Math.round(high * 0.9)) + "px"; shrunk = true; }
            });
            FIT.forEach(function (f) {
                app.querySelectorAll(f[0]).forEach(function (el) {
                    var now = parseFloat(getComputedStyle(el).fontSize);
                    if (now > f[2]) { el.style.fontSize = Math.max(f[2], Math.round(now * 0.9)) + "px"; shrunk = true; }
                    if (f[0] === ".hp-choice") { el.style.minHeight = Math.max(56, Math.round(el.offsetHeight * 0.9)) + "px"; }
                });
            });
            BOXES.forEach(function (b) {
                app.querySelectorAll(b[0]).forEach(function (el) {
                    var now = parseFloat(getComputedStyle(el).minHeight) || 0;
                    if (now > b[1]) { el.style.minHeight = Math.max(b[1], Math.round(now * 0.9)) + "px"; shrunk = true; }
                });
            });
            if (!shrunk) { break; }
        }
        // still too tall at the smallest size, tablet sideways: a quiet « turn your tablet »
        var turn = document.getElementById("hp-turn");
        var tooTall = !!board && overflows() && window.innerWidth > window.innerHeight;
        if (tooTall && !turn) {
            document.body.insertAdjacentHTML("beforeend", '<div class="hp-turn" id="hp-turn" role="status">📱 ' + esc(L.turn_tablet || "") + "</div>");
        } else if (!tooTall && turn) { turn.remove(); }
    }
    window.addEventListener("resize", function () { fit(); });
    function uuid() {
        if (window.crypto && crypto.randomUUID) { return crypto.randomUUID(); }
        return Date.now().toString(36) + Math.random().toString(36).slice(2);
    }
    function rpc(path, params) {
        return fetch(API + path, {
            method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: params || {} }),
        }).then(function (r) {
            if (!r.ok) { throw new Error("http " + r.status); }
            return r.json();
        }).then(function (j) {
            if (j.error) {
                var name = (j.error.data && j.error.data.name) || "";
                if (name.indexOf("SessionExpired") >= 0) { location.href = "/web/login?redirect=/my/homeschool/practice"; }
                var e = new Error(j.error.message || "error"); e.server = true; throw e;
            }
            return j.result;
        });
    }
    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
    function banner(show) {
        var b = document.getElementById("hp-offline");
        if (show && !b) {
            b = document.createElement("div"); b.id = "hp-offline"; b.className = "hp-offline";
            b.textContent = L.offline || "…"; document.body.appendChild(b);
        } else if (!show && b) { b.remove(); }
    }
    /** Send an answer; on network failure keep it on the device and retry until it gets through
     *  (the server stores it once thanks to its client_uuid, with the device timestamp). */
    function sendAnswer(params) {
        try { localStorage.setItem(PENDING, JSON.stringify(params)); } catch (e) { /* private mode */ }
        var attempt = function (delay) {
            return rpc("/session/answer", params).then(function (res) {
                banner(false);
                try { localStorage.removeItem(PENDING); } catch (e) { /* ignore */ }
                return res;
            }, function (err) {
                if (err.server) { throw err; }
                banner(true);
                return sleep(delay).then(function () { return attempt(Math.min(delay * 2, 15000)); });
            });
        };
        return attempt(1500);
    }

    // ------------------------------------------------------------------ home
    function bar(value, max) {
        var pct = max > 0 ? Math.min(100, Math.round(100 * value / max)) : 0;
        return '<div class="hp-bar"><div class="hp-bar-fill" style="width:' + pct + '%"></div></div>';
    }
    function loadHome() {
        clearRefresh();
        state.session = null;
        state.busy = false;
        state.onHome = false;  // a fetch is under way: no second one on top of it
        return rpc("/home").then(function (data) {
            state.home = data; L = data.labels; renderHome();
            if (startQuest) {
                var wanted = startQuest;
                startQuest = 0;
                if (window.history && history.replaceState) { history.replaceState(null, "", window.location.pathname); }
                var quest = data.quests.filter(function (q) { return q.id === wanted && !q.done && questOpen(q); })[0];
                if (quest) { start({ quest_id: quest.id }); }
            }
        }, function () { h('<div class="hp-loading">' + esc(L.offline || "…") + "</div>"); setTimeout(loadHome, 4000); });
    }
    // A locked sitting opens by itself once its gap has passed (task 141): the home screen
    // fetches again when the server says the next one opens (``next_open_in`` seconds, read
    // here only, never drawn), every minute while a sitting is locked, and when the app comes
    // back to the foreground. Never during a round. No clock, no countdown on screen.
    var refresh = { at: null, poll: null };
    function clearRefresh() {
        if (refresh.at) { clearTimeout(refresh.at); refresh.at = null; }
        if (refresh.poll) { clearTimeout(refresh.poll); refresh.poll = null; }
    }
    function refreshHome() {
        if (!state.onHome || state.session != null || state.busy) { return; }
        // a celebration left open stays on top: the home behind it is fetched all the same, so
        // the next sitting is open when he taps « Continuer » (badges are seen on the first fetch)
        loadHome();
    }
    function scheduleRefresh(d) {
        clearRefresh();
        if (!state.onHome || state.session != null || state.busy || !d) { return; }
        var locked = (d.sittings || []).some(function (s) { return s.status === "locked"; });
        if (typeof d.next_open_in === "number") {
            refresh.at = setTimeout(refreshHome, (Math.max(0, d.next_open_in) + 2) * 1000);
        }
        if (locked) { refresh.poll = setTimeout(refreshHome, 60000); }
    }
    document.addEventListener("visibilitychange", function () {
        if (document.visibilityState === "visible") { refreshHome(); }
    });
    window.addEventListener("pageshow", function () { refreshHome(); });
    /** Sitting mode: a quest can be started only while its sitting is the open one. */
    function questOpen(q) {
        if (!q.sitting || !state.home || !state.home.sittings) { return true; }
        return state.home.sittings.some(function (s) { return s.number === q.sitting && s.status === "open"; });
    }
    function questButton(q) {
        // the practice-time quest: the day's whole minutes, here only (never inside a round)
        var prog = q.kind === "minutes" ? '<span class="hp-q-prog">' + Math.min(q.progress, q.target) + " / " + q.target + " " + esc(L.min || "min") + "</span>" :
            (q.target > 1 ? '<span class="hp-q-prog">' + q.progress + " / " + q.target + "</span>" : "");
        return '<button class="hp-quest' + (q.done ? " is-done" : "") + '" data-quest="' + q.id + '"' + (q.done ? " disabled" : "") + ">" +
            '<span class="hp-q-icon">' + (q.done ? "✅" : (q.kind === "surprise" ? "🎁" : "🎯")) + "</span>" +
            '<span class="hp-q-label">' + esc(q.label) + "</span>" + prog + bar(q.progress, q.target) + "</button>";
    }
    /** Sitting mode: « Séance n » cards. Done: ✓ and what it paid; open: its quests; locked:
     *  « Plus tard » only (never a clock, a countdown or when it opens). */
    function sittingCards(d) {
        var byId = {};
        d.quests.forEach(function (q) { byId[q.id] = q; });
        var open = d.sittings.some(function (s) { return s.status === "open"; });
        var waiting = d.sittings.some(function (s) { return s.status === "locked"; });
        var cards = d.sittings.map(function (s) {
            var title = esc(L.sitting) + " " + s.number;
            if (s.status === "done") {
                var paid = (s.rewards || []).map(function (r) { return "+" + fmt(r.amount) + " " + esc(r.unit); }).join(" · ");
                return '<div class="hp-sitting is-done" data-sitting="' + s.number + '"><h3>✅ ' + title + "</h3>" +
                    (paid ? '<span class="hp-sit-paid">' + paid + "</span>" : "") + "</div>";
            }
            if (s.status === "locked") {
                return '<div class="hp-sitting is-locked" data-sitting="' + s.number + '"><h3>' + title + "</h3>" +
                    '<span class="hp-sit-later">' + esc(L.later) + "</span></div>";
            }
            return '<div class="hp-sitting is-open" data-sitting="' + s.number + '"><h3>' + title + "</h3>" +
                '<div class="hp-quests">' + s.quests.map(function (id) { return byId[id] ? questButton(byId[id]) : ""; }).join("") + "</div></div>";
        }).join("");
        if (!open && waiting) { cards += '<p class="hp-rest">' + esc(L.next_later) + "</p>"; }
        return cards;
    }
    /** Sitting mode: the week and the month, as counts (never a streak, never « missed »). */
    function longGoals(d) {
        var g = d.long_goals;
        if (!g) { return ""; }
        var fill = function (text, n, total) { return String(text || "").replace("{n}", n).replace("{total}", total); };
        return '<div class="hp-card hp-long"><h3>🗓️ ' + esc(L.long_goals) + "</h3>" +
            '<div class="hp-goal"><span>' + esc(fill(L.week_sittings, g.week, g.week_total)) + "</span><b></b>" + bar(g.week, g.week_total) + "</div>" +
            (g.week_goal ? '<div class="hp-long-note">' + esc(fill(L.week_goal, g.week, g.week_goal)) + "</div>" : "") +
            '<div class="hp-goal"><span>' + esc(g.month_goal ? fill(L.month_sittings, g.month, g.month_goal) : fill(L.month_count, g.month, 0)) + "</span><b></b>" +
            (g.month_goal ? bar(g.month, g.month_goal) : "") + "</div></div>";
    }
    function renderHome() {
        var d = state.home;
        var into = d.xp - d.xp_level_start, span = d.xp_next_level - d.xp_level_start;
        var quests = d.sittings && d.sittings.length ? sittingCards(d) : d.quests.map(questButton).join("");
        if (d.rest_day) { quests = '<p class="hp-rest">🌤️ ' + esc(L.rest_day) + "</p>"; }
        else if (!d.quests.length) { quests = '<p class="hp-rest">' + esc(L.nothing) + "</p>"; }
        var decks = d.decks.map(function (k) {
            return '<button class="hp-free" data-deck="' + k.id + '">▶ ' + esc(k.name) + "</button>";
        }).join("");
        var goals = ["day", "week", "month"].map(function (p) {
            var g = d.goals[p];
            return '<div class="hp-goal' + (g.reached ? " is-done" : "") + '"><span>' + esc(L[p]) + "</span>" +
                "<b>" + Math.min(g.value, g.target) + " / " + g.target + (g.reached ? " ✅" : "") + "</b>" + bar(g.value, g.target) + "</div>";
        }).join("");
        var bank = d.balances.length ? d.balances.map(function (b) {
            return '<div class="hp-bank-row"><span>' + esc(b.name) + "</span><b>" + fmt(b.balance) + " " + esc(b.unit) + "</b></div>";
        }).join("") : '<div class="hp-bank-row"><span>—</span></div>';
        var badges = d.badges.map(function (b) {
            return '<span class="hp-badge' + (b.new ? " is-new" : "") + '" title="' + esc(b.name) + '">' + esc(b.icon) +
                "<small>" + esc(b.name + (b.unit ? " · " + b.unit : "")) + "</small></span>";
        }).join("");
        h('<div class="hp-home">' +
            '<section class="hp-main">' +
                '<header class="hp-level"><a class="hp-close hp-exit" id="hp-exit" href="' + esc(EXIT_URL) + '" aria-label="' +
                esc(L.exit) + '" title="' + esc(L.exit) + '">✕</a>' +
                '<div class="hp-level-num">' + esc(L.level) + " <b>" + d.level + "</b></div>" +
                '<div class="hp-level-xp">' + bar(into, span) + "<span>" + d.xp + " " + esc(L.xp) + "</span></div></header>" +
                "<h2>" + esc(L.quests) + "</h2>" + '<div class="hp-quests">' + quests + "</div>" +
                (decks ? '<h3>' + esc(L.free) + '</h3><div class="hp-decks">' + decks + "</div>" : "") +
            "</section>" +
            '<aside class="hp-side">' +
                '<div class="hp-card hp-bank"><h3>💰 ' + esc(L.bank) + "</h3>" + bank + "</div>" +
                longGoals(d) +
                '<div class="hp-card"><h3>🏁 ' + esc(L.goals) + "</h3>" + goals + "</div>" +
                '<div class="hp-card"><h3>🏅 ' + esc(L.badges) + " (" + d.badge_count + ')</h3><div class="hp-badges">' + (badges || "—") + "</div></div>" +
            "</aside></div>");
        state.onHome = true;
        scheduleRefresh(d);
        app.querySelectorAll("[data-quest]").forEach(function (b) {
            b.addEventListener("click", function () { start({ quest_id: +b.dataset.quest }); });
        });
        app.querySelectorAll("[data-deck]").forEach(function (b) {
            b.addEventListener("click", function () {
                var deck = d.decks.filter(function (k) { return k.id === +b.dataset.deck; })[0];
                picker(deck);
            });
        });
        var fresh = d.badges.filter(function (b) { return b.new; });
        if (fresh.length && !document.querySelector(".hp-celebrate")) { celebrate([{ icon: fresh[0].icon, title: L.new_badge, text: fresh[0].name }]); }
    }
    function fmt(n) { return (Math.round(n * 100) / 100).toString(); }

    // ------------------------------------------------------------------ free practice: pick the units
    function picker(deck) {
        if (!deck.units || deck.units.length < 2) { start({ deck_id: deck.id }); return; }
        var key = "hp-pick-" + deck.id, ids = deck.units.map(function (u) { return u.id; }), chosen = ids.slice();
        try {
            var saved = JSON.parse(localStorage.getItem(key) || "null");
            if (saved) {
                saved = saved.filter(function (id) { return ids.indexOf(id) >= 0; });
                if (saved.length) { chosen = saved; }
            }
        } catch (e) { /* the remembered choice is a convenience only */ }
        var draw = function () {
            var all = chosen.length === ids.length;
            h('<div class="hp-pick"><header class="hp-pick-head"><button class="hp-free" id="hp-back">← ' + esc(L.home) + "</button>" +
                "<h2>" + esc(deck.name) + "</h2></header><p>" + esc(L.pick) + "</p>" +
                '<div class="hp-units"><button class="hp-unit hp-unit-all' + (all ? " is-on" : "") + '" data-all="1">' + esc(L.all) + "</button>" +
                deck.units.map(function (u) {
                    return '<button class="hp-unit' + (chosen.indexOf(u.id) >= 0 ? " is-on" : "") + '" data-unit="' + u.id + '">' + esc(u.name.charAt(0).toUpperCase() + u.name.slice(1)) + "</button>";
                }).join("") + "</div>" +
                '<button class="hp-big" id="hp-go"' + (chosen.length ? "" : " disabled") + ">" + esc(L.start) + "</button></div>");
            app.querySelectorAll("[data-unit]").forEach(function (b) {
                b.addEventListener("click", function () {
                    var id = +b.dataset.unit, at = chosen.indexOf(id);
                    if (at >= 0) { chosen.splice(at, 1); } else { chosen.push(id); }
                    draw();
                });
            });
            app.querySelector("[data-all]").addEventListener("click", function () { chosen = all ? [] : ids.slice(); draw(); });
            document.getElementById("hp-back").addEventListener("click", renderHome);
            document.getElementById("hp-go").addEventListener("click", function () {
                if (!chosen.length) { return; }
                try { localStorage.setItem(key, JSON.stringify(chosen)); } catch (e) { /* ignore */ }
                start({ deck_id: deck.id, unit_ids: chosen.slice() });
            });
        };
        draw();
    }

    // ------------------------------------------------------------------ lesson
    function start(params) {
        if (state.busy) { return; }
        clearRefresh();
        state.busy = true;
        params.input_type = INPUT;
        params.device = (navigator.userAgent || "").slice(0, 120);
        params.frontend = "portal_lesson";
        rpc("/session/start", params).then(function (res) {
            state.busy = false;
            state.session = res.session_id;
            state.held = [];
            state.misses = {};
            if (!res.item) { finish(); return; }
            showItem(res.item);
        }, function () { state.busy = false; scheduleRefresh(state.home); });
    }
    function showItem(item) {
        state.item = item; state.typed = ""; state.firstTouch = null; state.hintUsed = false; state.busy = false;
        if (item.first_time && item.intro) {
            // the intro's drawing (task 138), an image only when it is an SVG data URI, like a card's figure
            var introFigure = FIGURE.test(item.intro_figure || "") ?
                '<img class="hp-intro-figure" src="' + item.intro_figure + '" alt="' + esc(L.figure || "") + '" draggable="false">' : "";
            h('<div class="hp-intro"><div class="hp-intro-card"><h2>✨ ' + esc(L.new_unit) + "</h2><h3>" + esc(item.unit) + "</h3>" +
                introFigure + "<p>" +
                esc(item.intro) + '</p><button class="hp-big" id="hp-intro-ok">' + esc(L.got_it) + "</button></div></div>");
            var introImg = app.querySelector(".hp-intro-figure");
            if (introImg && !introImg.complete) { introImg.addEventListener("load", fit); }
            document.getElementById("hp-intro-ok").addEventListener("click", function () { item.first_time = false; showItem(item); });
            return;
        }
        // ordering and matching cards (task 137): the tile board
        if (item.answer_mode === "order" || item.answer_mode === "match") { tileBoard(item); return; }
        // number line and shading cards (task 142): the drawn board
        if (item.answer_mode === "line" || item.answer_mode === "shade") { drawBoard(item); return; }
        // « tap the words » cards (task 143): the sentence as word tiles
        if (item.answer_mode === "words") { wordBoard(item); return; }
        var dots = "";
        for (var i = 1; i <= item.total; i++) { dots += '<i class="' + (i < item.index ? "is-past" : i === item.index ? "is-now" : "") + '"></i>'; }
        // He will not go and ask for the hint while he is struggling: after a few misses in a
        // row in this unit, the trick is on the card before he answers (recorded as hint used).
        var trick = item.answer_mode === "choices" && item.hint && (state.misses[item.unit] || 0) >= TRICK_AFTER;
        if (trick) { state.hintUsed = true; }
        // A drawn figure (UC-25) is shown as an image, and only when it is a data URI of an SVG:
        // never as markup, so a figure cannot run anything.
        var figure = FIGURE.test(item.figure || "") ?
            '<img class="hp-figure" src="' + item.figure + '" alt="' + esc(L.figure || "") + '" draggable="false">' : "";
        var pad;
        if (item.answer_mode === "choices") {
            pad = '<div class="hp-choices' + (trick ? " is-waiting" : "") + '">' + item.choices.map(function (c) {
                return '<button class="hp-choice" data-choice="' + esc(c) + '">' + esc(c) + "</button>";
            }).join("") + "</div>";
        } else {
            var keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "✓"];
            pad = '<div class="hp-keypad">' + keys.map(function (k) {
                var cls = k === "✓" ? "hp-key is-ok" : k === "⌫" ? "hp-key is-erase" : "hp-key";
                var label = k === "✓" ? esc(L.check) : k === "⌫" ? "⌫" : k;
                return '<button class="' + cls + '" data-key="' + k + '" aria-label="' + (k === "⌫" ? esc(L.erase) : label) + '">' + label + "</button>";
            }).join("") + "</div>";
        }
        h('<div class="hp-lesson">' +
            '<header class="hp-top"><button class="hp-close" id="hp-quit" aria-label="' + esc(L.home) + '">✕</button><div class="hp-dots">' + dots + "</div>" +
            parkButton(item) + "</header>" +
            '<div class="hp-stage">' +
                '<div class="hp-question' + (figure ? " has-figure" : "") + '">' + figure +
                    '<div class="hp-prompt">' + esc(item.prompt) + "</div>" +
                    (item.answer_mode === "keypad" ? '<div class="hp-typed" id="hp-typed">&nbsp;</div>' : "") +
                    (trick ? '<div class="hp-trick">💡 ' + esc(item.hint) + "</div>" :
                        item.hint ? '<button class="hp-hint" id="hp-hint">💡 ' + esc(L.hint) + "</button>" : "") +
                    '<div class="hp-hint-text" id="hp-hint-text"></div>' +
                "</div>" + '<div class="hp-input">' + pad + "</div>" +
            "</div>" + '<div class="hp-feedback" id="hp-feedback"></div></div>');
        var drawn = app.querySelector(".hp-figure");
        if (drawn && !drawn.complete) { drawn.addEventListener("load", fit); }
        var input = app.querySelector(".hp-input");
        input.addEventListener("pointerdown", function () {
            if (state.firstTouch === null && state.shownAt) { state.firstTouch = Math.round(performance.now() - state.shownAt); }
        }, { capture: true });
        app.querySelectorAll("[data-key]").forEach(function (b) {
            // A key acts as the finger lands: iOS drops the click when the finger slides a
            // little or the next finger lands before the previous one lifts (fast typing).
            b.addEventListener("pointerdown", function (e) {
                if (e.button > 0) { return; }
                e.preventDefault();
                b.classList.add("is-down");
                setTimeout(function () { b.classList.remove("is-down"); }, 120);
                key(b.dataset.key);
            });
        });
        app.querySelectorAll("[data-choice]").forEach(function (b) {
            b.addEventListener("pointerdown", function (e) {
                if (e.button > 0) { return; }
                e.preventDefault();
                submit(b.dataset.choice, b);
            });
        });
        if (trick) {
            // the answers come in a moment after the trick, so his eyes land on it first
            setTimeout(function () {
                var c = app.querySelector(".hp-choices.is-waiting");
                if (c && state.item === item) { c.classList.remove("is-waiting"); }
            }, 1200);
        }
        var hb = document.getElementById("hp-hint");
        if (hb) {
            hb.addEventListener("click", function () {
                state.hintUsed = true; hb.disabled = true;
                document.getElementById("hp-hint-text").textContent = item.hint; fit();
            });
        }
        document.getElementById("hp-quit").addEventListener("click", quit);
        bindPark(item);
        state.shownAt = 0;
        requestAnimationFrame(function () { requestAnimationFrame(function () { state.shownAt = performance.now(); }); });
    }
    // ------------------------------------------------------------------ « Revoir ensemble » (task 144)
    // On every card of a unit that is not a times table: a small header button sets the whole unit
    // aside « to go over it with an adult ». The server also offers it, once per round, when two
    // cards have been lost (``offer_park`` in the answer's reply): the sheet comes up right after
    // that card's feedback, before the next card. « Oui » ends the round as finished; « Non »
    // changes nothing. An in-app sheet, never a browser dialog.
    function parkButton(item) {
        if (!item.can_park) { return ""; }
        return '<button class="hp-park" id="hp-park" type="button" aria-label="' + esc(L.park) + '">🤝 <span>' +
            esc(L.park) + "</span></button>";
    }
    function bindPark(item) {
        var pb = document.getElementById("hp-park");
        if (!pb) { return; }
        pb.addEventListener("click", function () {
            if (state.busy) { return; }  // an answer is on its way: the next card first
            parkSheet(String(L.park_ask || "").replace("{unit}", item.unit), item.unit_id, "button", null);
        });
    }
    function parkSheet(text, unitId, how, onNo) {
        if (document.querySelector(".hp-park-sheet")) { return; }
        var layer = document.createElement("div");
        layer.className = "hp-tip hp-park-sheet";
        layer.innerHTML = '<div class="hp-tip-card hp-park-card" role="dialog" aria-modal="true"><div class="hp-cel-icon">🤝</div>' +
            "<p>" + esc(text) + '</p><div class="hp-park-actions">' +
            '<button class="hp-big" type="button" data-park="yes">' + esc(L.park_yes) + "</button>" +
            '<button class="hp-free" type="button" data-park="no">' + esc(L.park_no) + "</button></div></div>";
        document.body.appendChild(layer);
        var sent = false, sessionId = state.session;
        var no = function () { layer.remove(); if (onNo) { onNo(); } };
        layer.querySelector('[data-park="no"]').addEventListener("click", function () { if (!sent) { no(); } });
        layer.querySelector('[data-park="yes"]').addEventListener("click", function () {
            if (sent) { return; }
            sent = true;
            layer.querySelectorAll("button").forEach(function (b) { b.disabled = true; });
            rpc("/session/park", { session_id: sessionId, unit_id: unitId, how: how }).then(function (res) {
                layer.remove();
                parked(res);
            }, no);  // refused or offline: the round simply goes on
        });
    }
    function parked(res) {
        state.session = null;
        state.busy = false;
        h('<div class="hp-summary hp-parked"><div class="hp-cel-icon">🤝</div><h1>' + esc(L.parked) + "</h1>" +
            '<button class="hp-big" id="hp-home">' + esc(L.home) + "</button></div>");
        hold(eventsToCelebrations((res && res.summary) || {}));
        release();
        document.getElementById("hp-home").addEventListener("click", loadHome);
    }
    /** After a card's feedback: the next card, the round's summary, or first the offer to go over
     *  the unit together (task 144). */
    function advance(res) {
        if (res.error === "stale" || res.error === "invalid") {
            if (res.done || !res.item) { finish(); } else { showItem(res.item); }
            return;
        }
        var on = function () { if (res.done) { summary(res.summary); } else { showItem(res.next); } };
        if (res.offer_park && res.offer_park.unit_id) { parkSheet(L.park_offer, res.offer_park.unit_id, "offer", on); }
        else { on(); }
    }
    function key(k) {
        if (state.busy) { return; }
        if (k === "⌫") { state.typed = state.typed.slice(0, -1); }
        else if (k === "✓") { if (state.typed) { submit(state.typed); } return; }
        else if (state.typed.length < 6) { state.typed += k; }
        document.getElementById("hp-typed").innerHTML = state.typed ? esc(state.typed) : "&nbsp;";
    }
    /** Same rule as the server (``homeschool.practice.item._is_correct``). */
    function judge(item, given) {
        if (item.answer_mode === "order" || item.answer_mode === "match") {
            return partsRight(item, given).length === tileParts(item.answer).length;
        }
        if (item.answer_mode === "line" || item.answer_mode === "shade") {
            return drawRight(item, given).length === (item.answer_mode === "line" ? 1 : item.shapes.length);
        }
        if (item.answer_mode === "words") { return sameWords(tapped(given), item.want || []); }
        if (item.answer_mode === "keypad") {
            var g = String(given).trim();
            return /^[0-9]+$/.test(g) && g.replace(/^0+/, "") === String(item.answer).replace(/^0+/, "");
        }
        return given === item.answer;
    }
    function submit(given, btn) {
        if (state.busy) { return; }
        state.busy = true;
        var now = performance.now();
        var item = state.item;
        var submitMs = state.shownAt ? Math.round(now - state.shownAt) : 0;
        if (state.firstTouch === null) { state.firstTouch = submitMs; }
        var correct = judge(item, given);
        state.misses[item.unit] = correct ? 0 : (state.misses[item.unit] || 0) + 1;
        var reply = sendAnswer({
            session_id: state.session, item_id: item.item_id, given: given, hint_used: state.hintUsed,
            first_touch_ms: state.firstTouch, submit_ms: submitMs,
            client_ts: new Date().toISOString(), client_uuid: uuid(),
        });
        feedback(item, correct, btn, reply);
    }
    function eventsToCelebrations(res) {
        var out = [];
        (res.quests_done || []).forEach(function (q) { out.push({ icon: "🎯", title: L.quest_done, text: q }); });
        (res.sittings_done || []).forEach(function (n) { out.push({ icon: "✅", title: L.sitting_done, text: L.sitting + " " + n }); });
        (res.long_goals || []).forEach(function (k) { out.push({ icon: "🏆", title: L["long_" + k] || "", text: "" }); });
        (res.goals_reached || []).forEach(function (p) { out.push({ icon: "🏁", title: L["goal_" + p], text: "" }); });
        (res.rewards || []).forEach(function (r) { out.push({ icon: "💰", title: L.reward, text: "+" + fmt(r.amount) + " " + r.unit + " · " + r.name }); });
        if (res.level_up) { out.push({ icon: "⬆️", title: L.level_up, text: L.level + " " + res.level_up.to }); }
        (res.units_unlocked || []).forEach(function (u) { out.push({ icon: "🔓", title: L.unit_unlocked, text: u }); });
        (res.badges || []).forEach(function (b) { out.push({ icon: b.icon, title: L.new_badge, text: b.name + (b.unit ? " · " + b.unit : "") }); });
        return out;
    }
    /** Show right or wrong at once; move on when the server's reply (next item, XP,
     *  celebrations) is in. */
    function feedback(item, correct, btn, reply) {
        var fb = document.getElementById("hp-feedback");
        app.querySelectorAll("[data-choice]").forEach(function (b) {
            if (b === btn) { b.classList.add(correct ? "is-right" : "is-wrong"); }
            else if (!correct && b.dataset.choice === item.answer) { b.classList.add("is-right"); }
            else { b.classList.add("is-off"); }
        });
                var ready = reply.then(function (res) {
            if (res.error !== "stale") {
                // Celebrations earned mid-lesson are held for the end of the lesson: nothing interrupts the practice.
                hold(eventsToCelebrations(res));
                if (res.xp && fb.isConnected) {
                    fb.insertAdjacentHTML("beforeend", '<span class="hp-xp">+' + res.xp + " " + esc(L.xp) + "</span>");
                    var go = document.getElementById("hp-next");
                    if (go) { fb.appendChild(go); }
                    fit();  // the bar grew: the card moves up above it again
                }
            }
            return res;
        }, function () { showItem(item); throw new Error("answer refused"); });
        var moved = false;
        var next = function () {
            if (moved) { return; }
            moved = true;
            ready.then(advance, function () { /* the card is shown again */ });
        };
        // « Bizarre ? » (task 135): only here, once the answer is given — never a way to skip a card
        var odd = '<button class="hp-odd" id="hp-odd" type="button">' + esc(L.odd || "?") + "</button>";
        var timer = null;
        if (correct) {
            fb.className = "hp-feedback is-good";
            fb.innerHTML = "<b>" + esc(L.great) + "</b>" + odd;
            timer = setTimeout(next, 650);
        } else {
            fb.className = "hp-feedback is-miss";
            fb.innerHTML = "<div><b>" + esc(L.almost) + "</b> " + esc(L.answer_is) + " <strong>" + esc(item.answer) + "</strong>" +
                (item.hint ? '<div class="hp-fb-hint">💡 ' + esc(item.hint) + "</div>" : "") + odd + "</div>" +
                '<button class="hp-big" id="hp-next">' + esc(L.continue) + "</button>";
            document.getElementById("hp-next").addEventListener("click", next);
            fit();  // the card stays readable above the bar: the right choice is never under it
        }
        var oddBtn = document.getElementById("hp-odd"), sessionId = state.session;
        oddBtn.addEventListener("pointerdown", function (e) {
            e.preventDefault();
            if (timer) { clearTimeout(timer); timer = setTimeout(next, 900); }
            oddBtn.outerHTML = '<span class="hp-odd is-sent">' + esc(L.thanks || "") + "</span>";
            ready.then(function (res) {
                if (res.error !== "stale") { rpc("/session/report", { session_id: sessionId, item_id: item.item_id }).then(null, function () {}); }
            }, function () {});
        });
    }
    function hold(list) {
        state.held = state.held || [];
        list.forEach(function (c) {
            var dup = state.held.some(function (o) { return o.title === c.title && o.text === c.text; });
            if (!dup) { state.held.push(c); }
        });
    }
    function release() {
        var list = state.held || []; state.held = [];
        return celebrate(list);
    }
    function celebrate(list) {
        if (!list.length) { return Promise.resolve(); }
        return new Promise(function (resolve) {
            var i = 0;
            var layer = document.createElement("div"); layer.className = "hp-celebrate"; document.body.appendChild(layer);
            var show = function () {
                if (i >= list.length) { layer.remove(); resolve(); return; }
                var c = list[i++];
                var bits = "";
                for (var k = 0; k < 18; k++) { bits += '<i style="--x:' + (Math.random() * 100) + "%;--d:" + (Math.random() * 0.6) + "s;--r:" + Math.round(Math.random() * 360) + 'deg"></i>'; }
                layer.innerHTML = '<div class="hp-confetti">' + bits + '</div><div class="hp-cel-card"><div class="hp-cel-icon">' + esc(c.icon) + "</div><h2>" + esc(c.title) + "</h2><p>" + esc(c.text) + '</p><button class="hp-big">' + esc(L.continue) + "</button></div>";
                layer.querySelector("button").addEventListener("click", show);
            };
            show();
        });
    }
    function summary(s) {
        s = s || {};
        h('<div class="hp-summary"><div class="hp-cel-icon">🎉</div><h1>' + esc(L.session_done) + "</h1>" +
            "<p>" + esc(L.well_done) + "</p>" +
            '<div class="hp-sum-stats"><div><b>' + (s.answers || 0) + "</b><span>" + esc(L.answers) + "</span></div>" +
            "<div><b>" + (s.correct || 0) + "</b><span>" + esc(L.correct) + "</span></div>" +
            "<div><b>+" + (s.xp_session || 0) + "</b><span>" + esc(L.xp) + "</span></div></div>" +
            '<button class="hp-big" id="hp-home">' + esc(L.home) + "</button></div>");
        hold(eventsToCelebrations(s));
        release();
        document.getElementById("hp-home").addEventListener("click", loadHome);
    }
    function finish() {
        rpc("/session/finish", { session_id: state.session }).then(function (res) { summary(res.summary); }, loadHome);
    }
    function quit() {
        var home = function () { release().then(loadHome); };
        if (state.session) { rpc("/session/quit", { session_id: state.session }).then(home, home); } else { home(); }
    }

    // ------------------------------------------------------------------ tile board (task 137)
    // Ordering and matching cards share one board: slots (in order, or beside each left label)
    // and a tray of tiles. A tile moves by dragging it (pointer events) or by tapping it, then
    // tapping its place (tap-tap); dropping it on a taken slot swaps the two. « Vérifier »
    // checks the full board (never by itself). A miss turns the right tiles green (they stay)
    // and the others red: he corrects them and checks again; the correction is not scored.
    // No clock, no count, no speed: the timings are silent, as for every card.
    function tileParts(text) { return text ? String(text).split("|") : []; }
    function tilePairs(text) {
        return tileParts(text).map(function (p) { var at = p.indexOf("="); return [p.slice(0, at), p.slice(at + 1)]; });
    }
    /** The parts placed right (same rule as the server's ``parts_right``): slot indices of an
     *  ordering card, left-label indices of a matching card. */
    function partsRight(item, given) {
        var out = [];
        if (item.answer_mode === "order") {
            var want = tileParts(item.answer), got = tileParts(given);
            want.forEach(function (lb, i) { if (got[i] === lb) { out.push(i); } });
        } else {
            var mine = {};
            tilePairs(given).forEach(function (p) { mine[p[0]] = p[1]; });
            tilePairs(item.answer).forEach(function (p, i) { if (mine[p[0]] === p[1]) { out.push(i); } });
        }
        return out;
    }
    function tileClass(label) { return "hp-tile" + (String(label).length > 14 ? " is-long" : ""); }
    /** « Comment jouer »: a small moving picture and two sentences, once per card type
     *  (the server says when), and again from the board's ? button. */
    function tileTip(item, done) {
        var layer = document.createElement("div");
        var tiles = item.answer_mode === "order" || item.answer_mode === "match";
        layer.className = "hp-tip";
        // the moving picture is the tiles' (task 137); the drawn boards (task 142) say it in words
        layer.innerHTML = '<div class="hp-tip-card"><h2>' + esc(L.how_to_play) + "</h2>" +
            (tiles ? '<div class="hp-tip-demo ' + (item.answer_mode === "order" ? "is-order" : "is-match") + '" aria-hidden="true">' +
            '<span class="hp-tip-slot"></span><span class="hp-tip-slot"></span><span class="hp-tip-tile">1/2</span></div>' : "") +
            "<p>" + esc(L["tip_" + item.answer_mode] || "") + "</p>" +
            '<button class="hp-big" type="button">' + esc(L.got_it) + "</button></div>";
        document.body.appendChild(layer);
        layer.querySelector("button").addEventListener("click", function () { layer.remove(); if (done) { done(); } });
    }
    function tileBoard(item) {
        var order = item.answer_mode === "order";
        var labels = order ? (item.tiles || []).slice() : (item.right || []).slice();
        var lefts = order ? [] : (item.left || []).slice();
        var n = order ? labels.length : lefts.length;
        var place = [], locked = [], marks = [];  // slot → tile index (-1: empty); right / wrong marks
        for (var i = 0; i < n; i++) { place.push(-1); locked.push(false); marks.push(""); }
        var sel = -1, phase = "answer", shown = false, missAt = 0, ready = null, drag = null;
        var dots = "";
        for (var d = 1; d <= item.total; d++) { dots += '<i class="' + (d < item.index ? "is-past" : d === item.index ? "is-now" : "") + '"></i>'; }
        h('<div class="hp-lesson hp-tiles-lesson">' +
            '<header class="hp-top"><button class="hp-close" id="hp-quit" aria-label="' + esc(L.home) + '">✕</button>' +
            '<div class="hp-dots">' + dots + "</div>" + parkButton(item) +
            '<button class="hp-howto" id="hp-howto" type="button" aria-label="' + esc(L.how_to_play) + '">?</button></header>' +
            '<div class="hp-board-stage">' +
                '<div class="hp-prompt hp-board-prompt">' + esc(item.prompt) + "</div>" +
                '<div class="hp-board ' + (order ? "is-order" : "is-match") + '" id="hp-board"></div>' +
                '<div class="hp-board-actions">' +
                    (item.hint ? '<button class="hp-hint" id="hp-hint" type="button">💡 ' + esc(L.hint) + "</button>" : "") +
                    '<button class="hp-big hp-verify" id="hp-verify" type="button" disabled>' + esc(L.verify) + "</button>" +
                "</div>" +
                '<div class="hp-hint-text" id="hp-hint-text"></div>' +
            "</div>" + '<div class="hp-feedback" id="hp-feedback"></div></div>');
        var board = document.getElementById("hp-board");
        var verify = document.getElementById("hp-verify");
        var fb = document.getElementById("hp-feedback");

        function slotHtml(s) {
            var t = place[s];
            var cls = "hp-slot" + (marks[s] ? " is-" + marks[s] : "") + (locked[s] ? " is-locked" : "");
            var tile = t >= 0 ? '<div class="' + tileClass(labels[t]) + (t === sel ? " is-selected" : "") + (locked[s] ? " is-locked" : "") +
                '" data-tile="' + t + '">' + esc(labels[t]) + "</div>" : (order ? '<span class="hp-slot-n">' + (s + 1) + "</span>" : "");
            return '<div class="' + cls + '" data-slot="' + s + '">' + tile + "</div>";
        }
        function draw() {
            var slots = "";
            for (var s = 0; s < n; s++) {
                slots += order ? slotHtml(s) : '<div class="hp-pair"><div class="hp-left">' + esc(lefts[s]) + "</div>" + slotHtml(s) + "</div>";
            }
            var tray = labels.map(function (lb, t) {
                return place.indexOf(t) >= 0 ? "" : '<div class="' + tileClass(lb) + (t === sel ? " is-selected" : "") + '" data-tile="' + t + '">' + esc(lb) + "</div>";
            }).join("");
            board.innerHTML = '<div class="' + (order ? "hp-slots" : "hp-pairs") + '">' + slots + "</div>" +
                '<div class="hp-tray" data-tray="1">' + tray + "</div>";
            verify.disabled = place.indexOf(-1) >= 0 || phase === "sent" || phase === "done";
            fit();
        }
        function given() {
            if (order) { return place.map(function (t) { return labels[t]; }).join("|"); }
            return lefts.map(function (lb, s) { return lb + "=" + labels[place[s]]; }).join("|");
        }
        /** Put tile ``t`` in slot ``s``; a tile already there goes where ``t`` came from. */
        function put(t, s) {
            if (locked[s]) { return; }
            var from = place.indexOf(t), other = place[s];
            if (from === s) { return; }
            place[s] = t;
            if (from >= 0) { place[from] = other; marks[from] = ""; }
            marks[s] = "";
        }
        function unput(t) {
            var from = place.indexOf(t);
            if (from >= 0 && !locked[from]) { place[from] = -1; marks[from] = ""; }
        }
        function isLocked(t) { var s = place.indexOf(t); return s >= 0 && locked[s]; }
        function tapTile(t) {
            if (isLocked(t)) { return; }
            if (sel < 0 || sel === t) { sel = sel === t ? -1 : t; return; }
            var ts = place.indexOf(t), ss = place.indexOf(sel);
            if (ts >= 0) { put(sel, ts); sel = -1; }
            else if (ss >= 0) { put(t, ss); sel = -1; }
            else { sel = t; }
        }
        function tapSlot(s) {
            if (sel >= 0 && !locked[s]) { put(sel, s); sel = -1; }
        }
        function target(x, y) {
            var el = document.elementFromPoint(x, y);
            if (!el) { return null; }
            var slot = el.closest("[data-slot]");
            if (slot) { return { slot: +slot.dataset.slot, el: slot }; }
            var tray = el.closest("[data-tray]");
            return tray ? { tray: true, el: tray } : null;
        }
        function highlight(tg) {
            board.querySelectorAll(".is-target").forEach(function (el) { el.classList.remove("is-target"); });
            if (tg && tg.el && !(tg.slot != null && locked[tg.slot])) { tg.el.classList.add("is-target"); }
        }
        function endDrag() {
            if (drag && drag.ghost) { drag.ghost.remove(); }
            drag = null;
        }
        board.addEventListener("pointerdown", function (e) {
            if (e.button > 0 || phase === "sent" || phase === "done") { return; }
            if (state.firstTouch === null && state.shownAt) { state.firstTouch = Math.round(performance.now() - state.shownAt); }
            var tile = e.target.closest("[data-tile]");
            e.preventDefault();
            if (!tile) { drag = { tile: -1, x: e.clientX, y: e.clientY }; return; }
            drag = { tile: +tile.dataset.tile, el: tile, x: e.clientX, y: e.clientY, moved: false, ghost: null };
            try { tile.setPointerCapture(e.pointerId); } catch (err) { /* older Safari */ }
        });
        board.addEventListener("pointermove", function (e) {
            if (!drag || drag.tile < 0 || isLocked(drag.tile)) { return; }
            var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
            if (!drag.moved && dx * dx + dy * dy < 64) { return; }
            if (!drag.moved) {
                drag.moved = true;
                var r = drag.el.getBoundingClientRect();
                drag.ghost = drag.el.cloneNode(true);
                drag.ghost.classList.add("hp-ghost");
                drag.ghost.style.width = r.width + "px";
                drag.ghost.style.height = r.height + "px";
                drag.offX = drag.x - r.left; drag.offY = drag.y - r.top;
                document.body.appendChild(drag.ghost);
                drag.el.classList.add("is-lifted");
            }
            drag.ghost.style.left = (e.clientX - drag.offX) + "px";
            drag.ghost.style.top = (e.clientY - drag.offY) + "px";
            highlight(target(e.clientX, e.clientY));
        });
        board.addEventListener("pointerup", function (e) {
            if (!drag) { return; }
            var t = drag.tile, moved = drag.moved;
            endDrag();
            if (t >= 0 && moved) {
                var tg = target(e.clientX, e.clientY);
                if (tg && tg.slot != null) { put(t, tg.slot); sel = -1; }
                else if (tg && tg.tray) { unput(t); sel = -1; }
            } else if (t >= 0) {
                tapTile(t);
            } else {
                var tg2 = target(e.clientX, e.clientY);
                if (tg2 && tg2.slot != null) { tapSlot(tg2.slot); }
                else if (tg2 && tg2.tray && sel >= 0) { unput(sel); sel = -1; }
            }
            draw();
        });
        board.addEventListener("pointercancel", function () { endDrag(); draw(); });

        function mark() {
            var right = partsRight(item, given());
            for (var s = 0; s < n; s++) {
                var ok = right.indexOf(s) >= 0;
                marks[s] = ok ? "right" : "wrong";
                locked[s] = ok;
            }
            return right;
        }
        function nextCard() {
            ready.then(advance, function () { /* the card is shown again */ });
        }
        function say(kind, html) {
            fb.className = "hp-feedback " + kind;
            fb.innerHTML = html;
            fit();
        }
        verify.addEventListener("click", function () {
            if (place.indexOf(-1) >= 0) { return; }
            var g = given();
            if (phase === "answer") {
                phase = "sent";
                state.busy = true;
                var submitMs = state.shownAt ? Math.round(performance.now() - state.shownAt) : 0;
                if (state.firstTouch === null) { state.firstTouch = submitMs; }
                var correct = judge(item, g);
                var reply = sendAnswer({
                    session_id: state.session, item_id: item.item_id, given: g, hint_used: state.hintUsed,
                    first_touch_ms: state.firstTouch, submit_ms: submitMs,
                    client_ts: new Date().toISOString(), client_uuid: uuid(),
                });
                mark();
                sel = -1;
                if (correct) {  // the usual « Bravo ! », then the next card
                    phase = "done";
                    draw();
                    feedback(item, true, null, reply);
                    return;
                }
                ready = reply.then(function (res) {
                    if (res.error !== "stale") {
                        hold(eventsToCelebrations(res));  // celebrations wait for the end of the round
                        if (res.xp && fb.isConnected) { fb.insertAdjacentHTML("beforeend", '<span class="hp-xp">+' + res.xp + " " + esc(L.xp) + "</span>"); fit(); }
                    }
                    return res;
                }, function () { showItem(item); throw new Error("answer refused"); });
                state.misses[item.unit] = (state.misses[item.unit] || 0) + 1;
                phase = "fix";
                missAt = performance.now();
                draw();
                say("is-miss", "<div><b>" + esc(L.almost) + "</b> " + esc(L.fix_red) + "</div>" +
                    '<button class="hp-free hp-show" id="hp-show" type="button">' + esc(L.show_me) + "</button>");
                document.getElementById("hp-show").addEventListener("click", function () {
                    // « Montre-moi »: the tiles go to their right place; he still checks it himself
                    shown = true;
                    var want = order ? tileParts(item.answer) : tilePairs(item.answer).map(function (p) { return p[1]; });
                    for (var s = 0; s < n; s++) { place[s] = labels.indexOf(want[s]); marks[s] = locked[s] ? "right" : "shown"; }
                    sel = -1;
                    draw();
                });
                return;
            }
            if (phase !== "fix") { return; }
            var right = mark();
            sel = -1;
            if (right.length < n) { draw(); return; }
            phase = "done";
            draw();
            var correctionMs = Math.round(performance.now() - missAt), sessionId = state.session;
            ready.then(function (res) {
                if (res.error !== "stale") {  // silent: the correction is recorded, never scored
                    rpc("/session/correct", { session_id: sessionId, item_id: item.item_id, given: g,
                        correction_ms: correctionMs, shown: shown }).then(null, function () {});
                }
            }, function () {});
            say("is-good", "<div><b>" + esc(L.great) + "</b>" + '<button class="hp-odd" id="hp-odd" type="button">' + esc(L.odd || "?") + "</button></div>" +
                '<button class="hp-big" id="hp-next" type="button">' + esc(L.next) + "</button>");
            document.getElementById("hp-next").addEventListener("click", nextCard);
            var oddBtn = document.getElementById("hp-odd");
            oddBtn.addEventListener("click", function () {
                oddBtn.outerHTML = '<span class="hp-odd is-sent">' + esc(L.thanks || "") + "</span>";
                ready.then(function (res) {
                    if (res.error !== "stale") { rpc("/session/report", { session_id: sessionId, item_id: item.item_id }).then(null, function () {}); }
                }, function () {});
            });
        });
        var hb = document.getElementById("hp-hint");
        if (hb) {
            hb.addEventListener("click", function () {
                if (phase === "answer") { state.hintUsed = true; }
                hb.disabled = true;
                document.getElementById("hp-hint-text").textContent = item.hint; fit();
            });
        }
        document.getElementById("hp-quit").addEventListener("click", quit);
        document.getElementById("hp-howto").addEventListener("click", function () { tileTip(item); });
        bindPark(item);
        draw();
        var go = function () {
            state.shownAt = 0;
            requestAnimationFrame(function () { requestAnimationFrame(function () { state.shownAt = performance.now(); }); });
        };
        if (item.tip) { item.tip = false; tileTip(item, go); } else { go(); }
    }
    // --- end of the tile board

    // ------------------------------------------------------------------ drawn board (task 142)
    // Number line and shading cards: an interactive SVG drawn here from the card's spec (the
    // server sends the intervals and labels, or the shapes; labels are text, escaped). The
    // flow is the tile board's: « Vérifier », a miss corrected on the spot with « Montre-moi »,
    // the correction sent to /session/correct (never scored).
    var LINE_W = 1000, LINE_X0 = 60, LINE_X1 = 940, LINE_Y = 70, MANY_TICKS = 20;
    /** The parts right (same rule as the server's ``parts_right``): [0] when the tick is the
     *  right one; for shading, the shapes with the right NUMBER of parts shaded. */
    function drawRight(item, given) {
        if (item.answer_mode === "line") {
            // within 2 % of the line's length is right (core.LINE_TOLERANCE): ±2 ticks on a line of 100
            var tol = Math.floor(item.line.n * 0.02 + 1e-9);
            return /^[0-9]+$/.test(String(given)) && Math.abs(+given - item.line.at) <= tol ? [0] : [];
        }
        var got = String(given).split("|"), out = [];
        (item.shapes || []).forEach(function (sh, k) {
            var parts = (got[k] || "").split(",").filter(function (x) { return x !== ""; });
            if (parts.length === sh.want) { out.push(k); }
        });
        return out;
    }
    function tickX(t, n) { return LINE_X0 + (LINE_X1 - LINE_X0) * t / n; }
    function lineSvg(line, pick, mark) {
        var n = line.n, labels = {}, out = [];
        line.labels.forEach(function (l) { labels[l[0]] = l[1]; });
        var major = n > MANY_TICKS ? n / 10 : 1;  // past 20 steps: a big tick every tenth of the line
        out.push('<line class="hp-axis" x1="' + (LINE_X0 - 30) + '" y1="' + LINE_Y + '" x2="' + (LINE_X1 + 30) + '" y2="' + LINE_Y + '"/>');
        for (var t = 0; t <= n; t++) {
            var x = tickX(t, n), big = labels[t] != null || t % major === 0, half = big ? 26 : 12;
            out.push('<line class="hp-tick' + (big ? "" : " is-minor") + '" x1="' + x + '" y1="' + (LINE_Y - half) + '" x2="' + x + '" y2="' + (LINE_Y + half) + '"/>');
            if (labels[t] != null) { out.push('<text class="hp-tick-label" x="' + x + '" y="' + (LINE_Y + 66) + '">' + esc(labels[t]) + "</text>"); }
        }
        if (pick >= 0) {
            var px = tickX(pick, n);
            out.push('<g class="hp-pin' + (mark ? " is-" + mark : "") + '"><circle cx="' + px + '" cy="' + LINE_Y + '" r="17"/>' +
                '<path d="M ' + (px - 18) + " " + (LINE_Y - 58) + " L " + (px + 18) + " " + (LINE_Y - 58) + " L " + px + " " + (LINE_Y - 28) + ' Z"/></g>');
        }
        // the whole band is the target: a tap lands on the nearest tick
        out.push('<rect class="hp-hit" x="0" y="0" width="' + LINE_W + '" height="170"/>');
        return '<svg viewBox="0 0 ' + LINE_W + ' 170" role="img" aria-label="' + esc(L.number_line || "") + '">' + out.join("") + "</svg>";
    }
    function shapeSvg(sh, on) {
        var out = [], i, part = function (shape, k) {
            return shape.replace("/>", ' class="hp-part' + (on[k] ? " is-on" : "") + '" data-part="' + k + '"/>');
        };
        if (sh.kind === "circle") {
            var c = 150, r = 135, at = function (k) {
                var a = 2 * Math.PI * k / sh.parts;
                return (c + r * Math.sin(a)).toFixed(1) + " " + (c - r * Math.cos(a)).toFixed(1);
            };
            for (i = 0; i < sh.parts; i++) {
                out.push(part('<path d="M ' + c + " " + c + " L " + at(i) + " A " + r + " " + r + " 0 0 1 " + at(i + 1) + ' Z"/>', i));
            }
            return '<svg viewBox="0 0 300 300">' + out.join("") + "</svg>";
        }
        if (sh.kind === "grid") {
            for (i = 0; i < sh.parts; i++) {
                out.push(part('<rect x="' + (10 + (i % sh.cols) * 100) + '" y="' + (10 + Math.floor(i / sh.cols) * 100) + '" width="100" height="100"/>', i));
            }
            return '<svg viewBox="0 0 ' + (sh.cols * 100 + 20) + " " + (sh.rows * 100 + 20) + '">' + out.join("") + "</svg>";
        }
        var w = 980 / sh.parts;
        for (i = 0; i < sh.parts; i++) { out.push(part('<rect x="' + (10 + i * w).toFixed(1) + '" y="10" width="' + w.toFixed(1) + '" height="160"/>', i)); }
        return '<svg viewBox="0 0 1000 180">' + out.join("") + "</svg>";
    }
    function drawBoard(item) {
        var isLine = item.answer_mode === "line", line = item.line || { n: 0, at: -1, labels: [] };
        var shapes = item.shapes || [], total = isLine ? 1 : shapes.length;
        var pick = -1, lineMark = "";
        var on = shapes.map(function (sh) { var a = []; for (var i = 0; i < sh.parts; i++) { a.push(false); } return a; });
        var marks = shapes.map(function () { return ""; }), locked = shapes.map(function () { return false; });
        var phase = "answer", shown = false, missAt = 0, ready = null, sliding = false;
        var dots = "";
        for (var d = 1; d <= item.total; d++) { dots += '<i class="' + (d < item.index ? "is-past" : d === item.index ? "is-now" : "") + '"></i>'; }
        var nudge = isLine && line.n > MANY_TICKS;
        h('<div class="hp-lesson hp-tiles-lesson hp-draw-lesson">' +
            '<header class="hp-top"><button class="hp-close" id="hp-quit" aria-label="' + esc(L.home) + '">✕</button>' +
            '<div class="hp-dots">' + dots + "</div>" + parkButton(item) +
            '<button class="hp-howto" id="hp-howto" type="button" aria-label="' + esc(L.how_to_play) + '">?</button></header>' +
            '<div class="hp-board-stage">' +
                '<div class="hp-prompt hp-board-prompt">' + esc(item.prompt) + "</div>" +
                '<div class="hp-board hp-draw ' + (isLine ? "is-line" : "is-shade") + '" id="hp-board"></div>' +
                '<div class="hp-board-actions">' +
                    (nudge ? '<button class="hp-free hp-nudge" id="hp-left" type="button" aria-label="' + esc(L.tick_left) + '">◀</button>' : "") +
                    (item.hint ? '<button class="hp-hint" id="hp-hint" type="button">💡 ' + esc(L.hint) + "</button>" : "") +
                    '<button class="hp-big hp-verify" id="hp-verify" type="button" disabled>' + esc(L.verify) + "</button>" +
                    (nudge ? '<button class="hp-free hp-nudge" id="hp-right" type="button" aria-label="' + esc(L.tick_right) + '">▶</button>' : "") +
                "</div>" +
                '<div class="hp-hint-text" id="hp-hint-text"></div>' +
            "</div>" + '<div class="hp-feedback" id="hp-feedback"></div></div>');
        var board = document.getElementById("hp-board");
        var verify = document.getElementById("hp-verify");
        var fb = document.getElementById("hp-feedback");
        function ready2go() {
            if (isLine) { return pick >= 0; }
            return on.every(function (parts) { return parts.indexOf(true) >= 0; });
        }
        function draw() {
            if (isLine) {
                board.innerHTML = '<div class="hp-line">' + lineSvg(line, pick, lineMark) + "</div>";
            } else {
                board.innerHTML = '<div class="hp-shapes">' + shapes.map(function (sh, k) {
                    return '<div class="hp-shape is-' + esc(sh.kind) + (marks[k] ? " is-" + marks[k] : "") + (locked[k] ? " is-locked" : "") +
                        '" data-shape="' + k + '" role="group" aria-label="' + esc(L.shape || "") + '">' + shapeSvg(sh, on[k]) + "</div>";
                }).join("") + "</div>";
            }
            verify.disabled = !ready2go() || phase === "sent" || phase === "done";
            fit();
        }
        function given() {
            if (isLine) { return String(pick); }
            return on.map(function (parts) {
                return parts.map(function (v, i) { return v ? i : -1; }).filter(function (i) { return i >= 0; }).join(",");
            }).join("|");
        }
        function canTouch() { return phase === "answer" || phase === "fix"; }
        function firstTouch() {
            if (state.firstTouch === null && state.shownAt) { state.firstTouch = Math.round(performance.now() - state.shownAt); }
        }
        /** The tick nearest to the finger (a tap snaps; on a line of 100 small steps too). */
        function tickPos(clientX) {  // the finger's position in ticks, not rounded
            var svg = board.querySelector("svg"), r = svg.getBoundingClientRect();
            var scale = Math.min(r.width / LINE_W, r.height / 170);  // the drawing is centred in its box
            var x = (clientX - r.left - (r.width - LINE_W * scale) / 2) / scale;
            return Math.max(0, Math.min(line.n, (x - LINE_X0) / (LINE_X1 - LINE_X0) * line.n));
        }
        function tickAt(clientX) { return Math.round(tickPos(clientX)); }
        // Sliding is less twitchy (owner UAT, 2026-12-19): it starts only after the finger has moved
        // SLIDE_START px (a tap, or the wobble of lifting the finger, never moves the pin), and the pin
        // leaves its tick only once the finger is 3/4 of the way to the next one (hysteresis).
        var SLIDE_START = 12, HYSTERESIS = 0.75, downX = null;
        function setPick(t) {
            if (t === pick) { return; }
            pick = t; lineMark = "";
            draw();
        }
        board.addEventListener("pointerdown", function (e) {
            if (e.button > 0 || !canTouch()) { return; }
            firstTouch();
            e.preventDefault();
            if (isLine) {
                sliding = false; downX = e.clientX;
                try { board.setPointerCapture(e.pointerId); } catch (err) { /* older Safari */ }
                setPick(tickAt(e.clientX));
                return;
            }
            var part = e.target.closest("[data-part]"), shape = e.target.closest("[data-shape]");
            if (!part || !shape) { return; }
            var k = +shape.dataset.shape, i = +part.dataset.part;
            if (locked[k]) { return; }
            on[k][i] = !on[k][i];
            marks[k] = "";
            draw();
        });
        board.addEventListener("pointermove", function (e) {
            if (downX === null || !canTouch()) { return; }
            if (!sliding && Math.abs(e.clientX - downX) < SLIDE_START) { return; }
            sliding = true;  // slide along the line to adjust
            var pos = tickPos(e.clientX);
            if (pick < 0 || Math.abs(pos - pick) >= HYSTERESIS) { setPick(Math.round(pos)); }
        });
        board.addEventListener("pointerup", function () { sliding = false; downX = null; });
        board.addEventListener("pointercancel", function () { sliding = false; downX = null; });
        if (nudge) {
            [["hp-left", -1], ["hp-right", 1]].forEach(function (b) {
                document.getElementById(b[0]).addEventListener("click", function () {
                    if (!canTouch()) { return; }
                    firstTouch();
                    setPick(pick < 0 ? Math.round(line.n / 2) : Math.max(0, Math.min(line.n, pick + b[1])));
                });
            });
        }
        function mark() {
            var right = drawRight(item, given());
            if (isLine) { lineMark = right.length ? "right" : "wrong"; return right; }
            for (var k = 0; k < shapes.length; k++) {
                var ok = right.indexOf(k) >= 0;
                marks[k] = ok ? "right" : "wrong";
                locked[k] = ok;
            }
            return right;
        }
        function nextCard() {
            ready.then(advance, function () { /* the card is shown again */ });
        }
        function say(kind, html) {
            fb.className = "hp-feedback " + kind;
            fb.innerHTML = html;
            fit();
        }
        verify.addEventListener("click", function () {
            if (!ready2go()) { return; }
            var g = given();
            if (phase === "answer") {
                phase = "sent";
                state.busy = true;
                var submitMs = state.shownAt ? Math.round(performance.now() - state.shownAt) : 0;
                if (state.firstTouch === null) { state.firstTouch = submitMs; }
                var correct = judge(item, g);
                var reply = sendAnswer({
                    session_id: state.session, item_id: item.item_id, given: g, hint_used: state.hintUsed,
                    first_touch_ms: state.firstTouch, submit_ms: submitMs,
                    client_ts: new Date().toISOString(), client_uuid: uuid(),
                });
                mark();
                if (correct) {
                    phase = "done";
                    draw();
                    feedback(item, true, null, reply);
                    return;
                }
                ready = reply.then(function (res) {
                    if (res.error !== "stale" && res.error !== "invalid") {
                        hold(eventsToCelebrations(res));  // celebrations wait for the end of the round
                        if (res.xp && fb.isConnected) { fb.insertAdjacentHTML("beforeend", '<span class="hp-xp">+' + res.xp + " " + esc(L.xp) + "</span>"); fit(); }
                    }
                    return res;
                }, function () { showItem(item); throw new Error("answer refused"); });
                state.misses[item.unit] = (state.misses[item.unit] || 0) + 1;
                phase = "fix";
                missAt = performance.now();
                draw();
                say("is-miss", "<div><b>" + esc(L.almost) + "</b> " + esc(isLine ? L.fix_line : L.fix_shade) + "</div>" +
                    '<button class="hp-free hp-show" id="hp-show" type="button">' + esc(L.show_me) + "</button>");
                document.getElementById("hp-show").addEventListener("click", function () {
                    // « Montre-moi »: the right tick, or the right number of parts; he still checks it himself
                    shown = true;
                    if (isLine) { pick = line.at; lineMark = "shown"; }
                    else {
                        shapes.forEach(function (sh, k) {
                            if (locked[k]) { return; }
                            for (var i = 0; i < sh.parts; i++) { on[k][i] = i < sh.want; }
                            marks[k] = "shown";
                        });
                    }
                    draw();
                });
                return;
            }
            if (phase !== "fix") { return; }
            var right = mark();
            if (right.length < total) { draw(); return; }
            phase = "done";
            draw();
            var correctionMs = Math.round(performance.now() - missAt), sessionId = state.session;
            ready.then(function (res) {
                if (res.error !== "stale" && res.error !== "invalid") {  // silent: the correction is recorded, never scored
                    rpc("/session/correct", { session_id: sessionId, item_id: item.item_id, given: g,
                        correction_ms: correctionMs, shown: shown }).then(null, function () {});
                }
            }, function () {});
            say("is-good", "<div><b>" + esc(L.great) + "</b>" + '<button class="hp-odd" id="hp-odd" type="button">' + esc(L.odd || "?") + "</button></div>" +
                '<button class="hp-big" id="hp-next" type="button">' + esc(L.next) + "</button>");
            document.getElementById("hp-next").addEventListener("click", nextCard);
            var oddBtn = document.getElementById("hp-odd");
            oddBtn.addEventListener("click", function () {
                oddBtn.outerHTML = '<span class="hp-odd is-sent">' + esc(L.thanks || "") + "</span>";
                ready.then(function (res) {
                    if (res.error !== "stale") { rpc("/session/report", { session_id: sessionId, item_id: item.item_id }).then(null, function () {}); }
                }, function () {});
            });
        });
        var hb = document.getElementById("hp-hint");
        if (hb) {
            hb.addEventListener("click", function () {
                if (phase === "answer") { state.hintUsed = true; }
                hb.disabled = true;
                document.getElementById("hp-hint-text").textContent = item.hint; fit();
            });
        }
        document.getElementById("hp-quit").addEventListener("click", quit);
        document.getElementById("hp-howto").addEventListener("click", function () { tileTip(item); });
        bindPark(item);
        draw();
        var go = function () {
            state.shownAt = 0;
            requestAnimationFrame(function () { requestAnimationFrame(function () { state.shownAt = performance.now(); }); });
        };
        if (item.tip) { item.tip = false; tileTip(item, go); } else { go(); }
    }
    // --- end of the drawn board

    // ------------------------------------------------------------------ word board (task 143)
    // « Touche tous les mots du sujet » : the sentence as word tiles. A tap lights a word, a
    // second tap turns it off; « Vérifier » checks the exact set (a word missing or one too
    // many is a miss). After a miss the words he got right turn green and stay, the extra
    // ones turn red; he fixes it (or « Montre-moi ») and checks again, never scored.
    function tapped(given) {
        return String(given || "").split(",").filter(function (x) { return x !== ""; }).map(Number);
    }
    function sameWords(a, b) {
        var x = a.slice().sort(function (p, q) { return p - q; }), y = b.slice().sort(function (p, q) { return p - q; });
        return x.length === y.length && x.every(function (v, i) { return v === y[i]; });
    }
    function wordBoard(item) {
        var words = item.words || [], want = item.want || [];
        var on = words.map(function () { return false; }), marks = words.map(function () { return ""; });
        var locked = words.map(function () { return false; });
        var phase = "answer", shown = false, missAt = 0, ready = null;
        var dots = "";
        for (var d = 1; d <= item.total; d++) { dots += '<i class="' + (d < item.index ? "is-past" : d === item.index ? "is-now" : "") + '"></i>'; }
        h('<div class="hp-lesson hp-tiles-lesson hp-words-lesson">' +
            '<header class="hp-top"><button class="hp-close" id="hp-quit" aria-label="' + esc(L.home) + '">✕</button>' +
            '<div class="hp-dots">' + dots + "</div>" + parkButton(item) +
            '<button class="hp-howto" id="hp-howto" type="button" aria-label="' + esc(L.how_to_play) + '">?</button></header>' +
            '<div class="hp-board-stage">' +
                '<div class="hp-prompt hp-board-prompt">' + esc(item.prompt) + "</div>" +
                '<div class="hp-board hp-sentence" id="hp-board" role="group" aria-label="' + esc(L.sentence || "") + '"></div>' +
                '<div class="hp-board-actions">' +
                    (item.hint ? '<button class="hp-hint" id="hp-hint" type="button">💡 ' + esc(L.hint) + "</button>" : "") +
                    '<button class="hp-big hp-verify" id="hp-verify" type="button" disabled>' + esc(L.verify) + "</button>" +
                "</div>" +
                '<div class="hp-hint-text" id="hp-hint-text"></div>' +
            "</div>" + '<div class="hp-feedback" id="hp-feedback"></div></div>');
        var board = document.getElementById("hp-board");
        var verify = document.getElementById("hp-verify");
        var fb = document.getElementById("hp-feedback");
        function given() {
            return on.map(function (v, i) { return v ? i : -1; }).filter(function (i) { return i >= 0; }).join(",");
        }
        function draw() {
            board.innerHTML = words.map(function (w, i) {
                return '<button class="hp-word' + (on[i] ? " is-on" : "") + (marks[i] ? " is-" + marks[i] : "") +
                    (locked[i] ? " is-locked" : "") + '" type="button" data-word="' + i + '" aria-pressed="' + (on[i] ? "true" : "false") + '">' +
                    esc(w) + "</button>";
            }).join("");
            verify.disabled = on.indexOf(true) < 0 || phase === "sent" || phase === "done";
            fit();
        }
        function canTouch() { return phase === "answer" || phase === "fix"; }
        board.addEventListener("pointerdown", function (e) {
            if (e.button > 0 || !canTouch()) { return; }
            var tile = e.target.closest("[data-word]");
            if (!tile) { return; }
            e.preventDefault();
            if (state.firstTouch === null && state.shownAt) { state.firstTouch = Math.round(performance.now() - state.shownAt); }
            var i = +tile.dataset.word;
            if (locked[i]) { return; }
            on[i] = !on[i];
            marks[i] = "";
            draw();
        });
        /** After « Vérifier »: the words tapped that belong to the group stay green; the extra ones turn red. */
        function mark() {
            on.forEach(function (v, i) {
                if (!v) { marks[i] = ""; return; }
                var ok = want.indexOf(i) >= 0;
                marks[i] = ok ? "right" : "wrong";
                locked[i] = ok;
            });
        }
        function say(kind, html) {
            fb.className = "hp-feedback " + kind;
            fb.innerHTML = html;
            fit();
        }
        function nextCard() {
            ready.then(advance, function () { /* the card is shown again */ });
        }
        verify.addEventListener("click", function () {
            if (on.indexOf(true) < 0) { return; }
            var g = given();
            if (phase === "answer") {
                phase = "sent";
                state.busy = true;
                var submitMs = state.shownAt ? Math.round(performance.now() - state.shownAt) : 0;
                if (state.firstTouch === null) { state.firstTouch = submitMs; }
                var correct = judge(item, g);
                var reply = sendAnswer({
                    session_id: state.session, item_id: item.item_id, given: g, hint_used: state.hintUsed,
                    first_touch_ms: state.firstTouch, submit_ms: submitMs,
                    client_ts: new Date().toISOString(), client_uuid: uuid(),
                });
                mark();
                if (correct) {
                    phase = "done";
                    draw();
                    feedback(item, true, null, reply);
                    return;
                }
                ready = reply.then(function (res) {
                    if (res.error !== "stale" && res.error !== "invalid") {
                        hold(eventsToCelebrations(res));  // celebrations wait for the end of the round
                        if (res.xp && fb.isConnected) { fb.insertAdjacentHTML("beforeend", '<span class="hp-xp">+' + res.xp + " " + esc(L.xp) + "</span>"); fit(); }
                    }
                    return res;
                }, function () { showItem(item); throw new Error("answer refused"); });
                state.misses[item.unit] = (state.misses[item.unit] || 0) + 1;
                phase = "fix";
                missAt = performance.now();
                draw();
                say("is-miss", "<div><b>" + esc(L.almost) + "</b> " + esc(L.fix_words) + "</div>" +
                    '<button class="hp-free hp-show" id="hp-show" type="button">' + esc(L.show_me) + "</button>");
                document.getElementById("hp-show").addEventListener("click", function () {
                    // « Montre-moi »: the words of the group light up; he still checks it himself
                    shown = true;
                    on = words.map(function (w, i) { return want.indexOf(i) >= 0; });
                    marks = words.map(function (w, i) { return want.indexOf(i) >= 0 && !locked[i] ? "shown" : ""; });
                    draw();
                });
                return;
            }
            if (phase !== "fix") { return; }
            mark();
            if (!sameWords(tapped(g), want)) { draw(); return; }
            phase = "done";
            draw();
            var correctionMs = Math.round(performance.now() - missAt), sessionId = state.session;
            ready.then(function (res) {
                if (res.error !== "stale" && res.error !== "invalid") {  // silent: the correction is recorded, never scored
                    rpc("/session/correct", { session_id: sessionId, item_id: item.item_id, given: g,
                        correction_ms: correctionMs, shown: shown }).then(null, function () {});
                }
            }, function () {});
            say("is-good", "<div><b>" + esc(L.great) + "</b>" + '<button class="hp-odd" id="hp-odd" type="button">' + esc(L.odd || "?") + "</button></div>" +
                '<button class="hp-big" id="hp-next" type="button">' + esc(L.next) + "</button>");
            document.getElementById("hp-next").addEventListener("click", nextCard);
            var oddBtn = document.getElementById("hp-odd");
            oddBtn.addEventListener("click", function () {
                oddBtn.outerHTML = '<span class="hp-odd is-sent">' + esc(L.thanks || "") + "</span>";
                ready.then(function (res) {
                    if (res.error !== "stale") { rpc("/session/report", { session_id: sessionId, item_id: item.item_id }).then(null, function () {}); }
                }, function () {});
            });
        });
        var hb = document.getElementById("hp-hint");
        if (hb) {
            hb.addEventListener("click", function () {
                if (phase === "answer") { state.hintUsed = true; }
                hb.disabled = true;
                document.getElementById("hp-hint-text").textContent = item.hint; fit();
            });
        }
        document.getElementById("hp-quit").addEventListener("click", quit);
        document.getElementById("hp-howto").addEventListener("click", function () { tileTip(item); });
        bindPark(item);
        draw();
        var go = function () {
            state.shownAt = 0;
            requestAnimationFrame(function () { requestAnimationFrame(function () { state.shownAt = performance.now(); }); });
        };
        if (item.tip) { item.tip = false; tileTip(item, go); } else { go(); }
    }
    // --- end of the word board

    // ------------------------------------------------------------------ boot
    document.addEventListener("gesturestart", function (e) { e.preventDefault(); });
    var pending = null;
    try { pending = JSON.parse(localStorage.getItem(PENDING) || "null"); } catch (e) { pending = null; }
    if (pending) {
        sendAnswer(pending).then(loadHome, loadHome);
    } else {
        loadHome();
    }
})();
