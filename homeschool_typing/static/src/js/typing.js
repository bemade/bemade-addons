/* Homeschool typing — the touch-typing trainer (laptop keyboard, French Canadian layouts).
 *
 * Copyright 2026 Bemade Inc. — LGPL-3. Our own code (no code from other typing tutors).
 *
 * The server decides the keys, the text and the build; this screen shows one line, an
 * on-screen keyboard with the next key lit and its finger, and the build growing a block
 * per word. Grading uses the TYPED character: `beforeinput` (InputEvent.data) or, for a
 * dead-key accent, the composed text at `compositionend`; events while `isComposing` are
 * skipped. `keydown` only gives the physical key (KeyboardEvent.code) for the drawing and
 * the keyboard check. A wrong key inserts nothing: the right key pulses softly — no colour
 * change to signal it, no sound, no counter. No clock, no speed, no score is ever shown;
 * the end screen shows the day's total minutes only. Plain script (no build step). */
(function () {
    "use strict";
    var API = "/my/homeschool/typing/api";
    var app = document.getElementById("app");
    var cap = document.getElementById("ht-capture");
    var EXIT_URL = document.body.getAttribute("data-exit-url") || "/my/homeschool";
    var TOUCH_ONLY = window.matchMedia && window.matchMedia("(hover: none) and (pointer: coarse)").matches;
    var HINT_AFTER = 3; // misses on the same character before the finger hint grows
    var MODIFIERS = { ShiftLeft: 1, ShiftRight: 1, AltLeft: 1, AltRight: 1, MetaLeft: 1, MetaRight: 1,
        ControlLeft: 1, ControlRight: 1, CapsLock: 1, Tab: 1, Escape: 1, Fn: 1 };
    var CHECK_CHARS = ["é", "è", "à", "ç", "ù"];
    var L = {};
    var S = {
        mode: "home", keys: [], faded: [], layout: "unknown", layoutCodes: {}, sessionId: null,
        build: null, line: [], word: 0, pos: 0, seq: 0, events: [], last: 0, misses: 0,
        codeBuf: [], lastCode: "", deadSeen: false, showAll: false, tabHeld: false,
        composedAt: 0, composedData: "", queue: Promise.resolve(), waitingLine: false,
        check: null, toast: null, caps: false, checked: false,
    };

    // ------------------------------------------------------------------ utils
    function esc(s) {
        return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
            return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
        });
    }
    function now() { return (window.performance && performance.now) ? performance.now() : Date.now(); }
    function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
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
                if (name.indexOf("SessionExpired") >= 0) { location.href = "/web/login?redirect=/my/homeschool/typing"; }
                var e = new Error(j.error.message || "error"); e.server = true; throw e;
            }
            return j.result;
        });
    }
    function banner(show) {
        var b = document.getElementById("ht-offline");
        if (show && !b) {
            b = document.createElement("div"); b.id = "ht-offline"; b.className = "ht-offline";
            b.textContent = L.offline || "…"; document.body.appendChild(b);
        } else if (!show && b) { b.remove(); }
    }
    /** Call until it gets through (network drops); a word batch carries its `seq`, so the
     *  server counts it once. */
    function rpcRetry(path, params) {
        var attempt = function (delay) {
            return rpc(path, params).then(function (res) { banner(false); return res; }, function (err) {
                if (err.server) { throw err; }
                banner(true);
                return sleep(delay).then(function () { return attempt(Math.min(delay * 2, 15000)); });
            });
        };
        return attempt(1000);
    }
    function focusCapture() {
        if (S.mode === "type" || S.mode === "check") {
            try { cap.focus({ preventScroll: true }); } catch (e) { cap.focus(); }
        }
    }
    function fmt(label, values) {
        return String(label || "").replace(/%\((\w+)\)s/g, function (m, k) { return values[k] == null ? "" : values[k]; });
    }

    // ------------------------------------------------------------------ the keyboard
    // Physical keys (KeyboardEvent.code), ISO laptop rows. Widths in key units.
    var ROWS = [
        [["Backquote"], ["Digit1"], ["Digit2"], ["Digit3"], ["Digit4"], ["Digit5"], ["Digit6"], ["Digit7"], ["Digit8"],
            ["Digit9"], ["Digit0"], ["Minus"], ["Equal"], ["Backspace", 1.6]],
        [["Tab", 1.5], ["KeyQ"], ["KeyW"], ["KeyE"], ["KeyR"], ["KeyT"], ["KeyY"], ["KeyU"], ["KeyI"], ["KeyO"],
            ["KeyP"], ["BracketLeft"], ["BracketRight"], ["Enter", 1.1]],
        [["CapsLock", 1.8], ["KeyA"], ["KeyS"], ["KeyD"], ["KeyF"], ["KeyG"], ["KeyH"], ["KeyJ"], ["KeyK"], ["KeyL"],
            ["Semicolon"], ["Quote"], ["Backslash"], ["Enter2", 0.8]],
        [["ShiftLeft", 1.3], ["IntlBackslash"], ["KeyZ"], ["KeyX"], ["KeyC"], ["KeyV"], ["KeyB"], ["KeyN"], ["KeyM"],
            ["Comma"], ["Period"], ["Slash"], ["ShiftRight", 2.3]],
        [["Space", 6.5]],
    ];
    var FINGER = {};
    [["lp", "Backquote Digit1 Tab KeyQ CapsLock KeyA ShiftLeft IntlBackslash KeyZ"],
        ["lr", "Digit2 KeyW KeyS KeyX"], ["lm", "Digit3 KeyE KeyD KeyC"],
        ["li", "Digit4 Digit5 KeyR KeyT KeyF KeyG KeyV KeyB"],
        ["ri", "Digit6 Digit7 KeyY KeyU KeyH KeyJ KeyN KeyM"], ["rm", "Digit8 KeyI KeyK Comma"],
        ["rr", "Digit9 KeyO KeyL Period"],
        ["rp", "Digit0 Minus Equal Backspace KeyP BracketLeft BracketRight Enter Semicolon Quote Backslash Enter2 Slash ShiftRight"],
        ["th", "Space"]].forEach(function (f) { f[1].split(" ").forEach(function (c) { FINGER[c] = f[0]; }); });
    var FINGERS = ["lp", "lr", "lm", "li", "th", "ri", "rm", "rr", "rp"];
    var RIGHT_HAND = { ri: 1, rm: 1, rr: 1, rp: 1 };
    // What each key shows. Letters are the same on both layouts.
    var BASE_LABELS = { Backspace: "⌫", Tab: "⇥", Enter: "⏎", Enter2: "", CapsLock: "⇪", ShiftLeft: "⇧", ShiftRight: "⇧",
        Space: "", Minus: "-", Equal: "=", Semicolon: ";", Comma: ",", Period: ".", Slash: "é" };
    for (var d = 0; d <= 9; d++) { BASE_LABELS["Digit" + d] = String(d); }
    "abcdefghijklmnopqrstuvwxyz".split("").forEach(function (c) { BASE_LABELS["Key" + c.toUpperCase()] = c; });
    var LAYOUT_LABELS = {
        ca_csa: { Backquote: "/", BracketLeft: "^", BracketRight: "ç", Quote: "è", Backslash: "à", IntlBackslash: "ù" },
        ca_fr: { Backquote: "#", BracketLeft: "^", BracketRight: "¸", Quote: "`", Backslash: "<", IntlBackslash: "«" },
    };
    // How to type a character: the keys in order (a dead-key accent is two).
    var LAYOUT_SEQ = {
        ca_csa: { "è": [["Quote"]], "à": [["Backslash"]], "ç": [["BracketRight"]], "ù": [["IntlBackslash"]] },
        ca_fr: { "è": [["Quote", 1], ["KeyE"]], "à": [["Quote", 1], ["KeyA"]], "ç": [["BracketRight", 1], ["KeyC"]],
            "ù": [["Quote", 1], ["KeyU"]] },
    };
    var browserLabels = {};
    if (navigator.keyboard && navigator.keyboard.getLayoutMap) {
        // Chromium only: the real labels of this keyboard, where it tells.
        navigator.keyboard.getLayoutMap().then(function (map) {
            map.forEach(function (value, code) { if (value && value.length === 1) { browserLabels[code] = value; } });
            if (S.mode === "type") { renderKeyboard(); }
        }, function () { /* not allowed here: the drawing's labels stay */ });
    }
    /** The physical key behind a KeyboardEvent.code (undoes the macOS ISO swap, see applyState). */
    function physical(code) {
        if (!S.isoSwap) { return code; }
        return code === "Backquote" ? "IntlBackslash" : code === "IntlBackslash" ? "Backquote" : code;
    }
    function layoutName() { return S.layout === "ca_csa" ? "ca_csa" : "ca_fr"; }
    function keyLabel(code) {
        if (browserLabels[code] && code.indexOf("Key") !== 0 && code !== "Space") { return browserLabels[code]; }
        var lay = LAYOUT_LABELS[layoutName()];
        if (lay[code] != null) { return lay[code]; }
        return BASE_LABELS[code] != null ? BASE_LABELS[code] : "";
    }
    /** The keys this learner's keyboard used for an accent in the keyboard check. */
    function seen(ch) {
        var codes = S.layoutCodes && S.layoutCodes[ch];
        if (!codes || !codes.length) { return null; }
        if (codes.length === 1) { return [{ code: codes[0] }]; }
        return [{ code: codes[0], dead: true }, { code: codes[codes.length - 1] }];
    }
    /** [{code, shift, dead}] to type `ch` on this keyboard. */
    function keysFor(ch) {
        if (ch === " ") { return [{ code: "Space" }]; }
        if (/^[a-z]$/.test(ch)) { return [{ code: "Key" + ch.toUpperCase() }]; }
        if (ch === ",") { return [{ code: "Comma" }]; }
        if (ch === "'") { return [{ code: "Comma", shift: true }]; }
        var known = seen(ch);
        if (known) { return known; }
        if (ch === "é") { return [{ code: "Slash" }]; }
        var seq = LAYOUT_SEQ[layoutName()][ch];
        if (seq) { return seq.map(function (k) { return { code: k[0], dead: !!k[1] }; }); }
        return [];
    }
    function charOfCode(code) {
        for (var i = 0; i < S.keys.length; i++) {
            var k = keysFor(S.keys[i]);
            if (k.length === 1 && k[0].code === code && !k[0].shift) { return S.keys[i]; }
        }
        return null;
    }

    // ------------------------------------------------------------------ the build (isometric SVG)
    var ISO_A = 14, ISO_B = 8, ISO_C = 16;
    function proj(x, y, z) { return [(x - z) * ISO_A, (x + z) * ISO_B - y * ISO_C]; }
    function shade(hex, f) {
        var n = parseInt(hex.slice(1), 16), r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
        var m = function (v) { return Math.max(0, Math.min(255, Math.round(f > 0 ? v + (255 - v) * f : v * (1 + f)))); };
        return "rgb(" + m(r) + "," + m(g) + "," + m(b) + ")";
    }
    function poly(points, fill, extra) {
        return '<polygon points="' + points.map(function (p) { return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" ") +
            '" fill="' + fill + '"' + (extra || "") + "/>";
    }
    function cube(b, ghost) {
        var x = b[0], y = b[1], z = b[2], c = b[3];
        var top = [proj(x, y + 1, z), proj(x + 1, y + 1, z), proj(x + 1, y + 1, z + 1), proj(x, y + 1, z + 1)];
        var front = [proj(x, y, z + 1), proj(x + 1, y, z + 1), proj(x + 1, y + 1, z + 1), proj(x, y + 1, z + 1)];
        var side = [proj(x + 1, y, z), proj(x + 1, y, z + 1), proj(x + 1, y + 1, z + 1), proj(x + 1, y + 1, z)];
        if (ghost) {
            var g = ' stroke="currentColor" stroke-opacity=".18" stroke-width=".8"';
            return poly(top, "none", g) + poly(front, "none", g) + poly(side, "none", g);
        }
        var s = ' stroke="rgba(0,0,0,.18)" stroke-width=".6"';
        return poly(top, shade(c, 0.18), s) + poly(front, shade(c, -0.12), s) + poly(side, shade(c, -0.3), s);
    }
    function buildSvg(blocks, placed, opts) {
        opts = opts || {};
        if (!blocks || !blocks.length) { return ""; }
        var minX = 1e9, maxX = -1e9, minY = 1e9, maxY = -1e9;
        blocks.forEach(function (b) {
            [[0, 0, 0], [1, 0, 0], [0, 0, 1], [1, 0, 1], [0, 1, 0], [1, 1, 0], [0, 1, 1], [1, 1, 1]].forEach(function (o) {
                var p = proj(b[0] + o[0], b[1] + o[1], b[2] + o[2]);
                minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0]); minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1]);
            });
        });
        var order = function (list) {
            return list.slice().sort(function (a, b) { return (a[0] + a[1] + a[2]) - (b[0] + b[1] + b[2]) || a[1] - b[1]; });
        };
        var done = blocks.slice(0, placed), rest = blocks.slice(placed), html = "";
        if (opts.ghost !== false) { order(rest).forEach(function (b) { html += cube(b, true); }); }
        var last = opts.drop && placed > 0 ? blocks[placed - 1] : null;
        order(done).forEach(function (b) {
            html += b === last ? '<g class="ht-drop">' + cube(b) + "</g>" : cube(b);
        });
        var pad = 6;
        return '<svg class="ht-build-svg" viewBox="' + (minX - pad) + " " + (minY - pad) + " " + (maxX - minX + 2 * pad) + " " +
            (maxY - minY + 2 * pad) + '" role="img" aria-label="' + esc(opts.label || "") + '">' + html + "</svg>";
    }

    // ------------------------------------------------------------------ screens
    function exitButton() { return '<a class="ht-exit" href="' + esc(EXIT_URL) + '" aria-label="' + esc(L.exit || "") + '">✕</a>'; }
    function renderHome() {
        S.mode = "home";
        if (TOUCH_ONLY) {
            app.innerHTML = '<div class="ht-center">' + exitButton() + '<div class="ht-card"><h1>' + esc(L.title || "") +
                '</h1><p class="ht-big-text" data-ht-touch="1">' + esc(L.computer || "") + "</p></div></div>";
            return;
        }
        app.innerHTML = '<div class="ht-center">' + exitButton() + '<div class="ht-card"><h1>' + esc(L.title || "") + "</h1>" +
            '<p class="ht-tip">' + esc(L.place_hands || "") + "</p>" +
            '<div class="ht-actions"><button type="button" class="ht-btn ht-btn-main" data-act="start">' + esc(L.start || "") +
            '</button><button type="button" class="ht-btn" data-act="gallery">' + esc(L.gallery || "") + "</button></div></div></div>";
    }
    function applyState(data) {
        if (data.keys) { S.keys = data.keys; }
        if (data.faded) { S.faded = data.faded; }
        if (data.layout) { S.layout = data.layout; }
        if (data.layout_codes) {
            // macOS on an ISO keyboard reports the key left of Z as « Backquote » and the key
            // left of 1 as « IntlBackslash » (swapped). The keyboard check tells: ù is a key of
            // its own on CSA, physically left of Z, so seeing it on « Backquote » means the swap.
            S.isoSwap = /Mac/.test(navigator.platform || navigator.userAgent || "") &&
                JSON.stringify(data.layout_codes["ù"] || []) === '["Backquote"]';
            S.layoutCodes = {};
            Object.keys(data.layout_codes).forEach(function (ch) {
                S.layoutCodes[ch] = (data.layout_codes[ch] || []).map(physical);
            });
        }
    }
    function start() {
        S.mode = "busy";
        app.innerHTML = '<div class="ht-loading">…</div>';
        return rpcRetry("/start", { checked: S.checked }).then(function (data) {
            L = data.labels || L;
            applyState(data);
            if (data.needs_layout_check) { startCheck(); return; }
            S.sessionId = data.session_id; S.build = data.build; S.seq = 0; S.queue = Promise.resolve();
            setLine(data.line);
            S.mode = "type";
            renderTyping();
            focusCapture();
        });
    }
    function setLine(line) {
        S.line = line || []; S.word = 0; S.pos = 0; S.events = []; S.misses = 0; S.last = now();
        S.waitingLine = false; S.showAll = false;
    }
    function wordText(i) { return S.line[i] + (i < S.line.length - 1 ? " " : ""); }
    function expected() { return S.line.length && !S.waitingLine ? wordText(S.word).charAt(S.pos) : ""; }

    function renderTyping() {
        app.innerHTML = '<div class="ht-trainer">' +
            '<div class="ht-top">' + exitButton() + '<span class="ht-build-name"></span>' +
            '<button type="button" class="ht-btn ht-btn-help" data-act="help" title="Tab" aria-label="' + esc(L.help || "") + '">?</button>' +
            '<button type="button" class="ht-btn ht-btn-stop" data-act="stop">' + esc(L.stop || "") + "</button></div>" +
            '<div class="ht-build"></div>' +
            '<div class="ht-line" aria-live="off"></div>' +
            '<div class="ht-caps" hidden>' + esc(L.caps || "") + "</div>" +
            '<div class="ht-finger"></div>' +
            '<div class="ht-keyboard"></div>' +
            '<div class="ht-toast" hidden></div></div>';
        renderBuild(false); renderLine(); renderKeyboard();
    }
    function renderBuild(drop) {
        var el = app.querySelector(".ht-build");
        if (!el || !S.build) { return; }
        el.innerHTML = buildSvg(S.build.blocks, S.build.placed, { drop: drop, label: S.build.name });
        var name = app.querySelector(".ht-build-name");
        if (name) { name.textContent = S.build.name || ""; }
    }
    function renderLine() {
        var el = app.querySelector(".ht-line");
        if (!el) { return; }
        var html = "";
        S.line.forEach(function (w, i) {
            var text = wordText(i);
            for (var j = 0; j < text.length; j++) {
                var ch = text.charAt(j), cls = "ht-ch";
                if (S.waitingLine || i < S.word || (i === S.word && j < S.pos)) { cls += " is-done"; }
                else if (i === S.word && j === S.pos) { cls += " is-next"; }
                if (ch === " ") { cls += " is-space"; }
                html += '<span class="' + cls + '">' + (ch === " " ? "&#160;" : esc(ch)) + "</span>";
            }
        });
        el.innerHTML = html;
    }
    function renderKeyboard() {
        var el = app.querySelector(".ht-keyboard");
        if (!el) { return; }
        var exp = expected(), seq = exp ? keysFor(exp) : [], step = seq.length > 1 && S.deadSeen ? 1 : 0;
        var target = seq[step] || null;
        var shiftCode = target && target.shift ? (RIGHT_HAND[FINGER[target.code]] ? "ShiftLeft" : "ShiftRight") : null;
        var unlockedCodes = {};
        S.keys.forEach(function (k) { keysFor(k).forEach(function (s) { unlockedCodes[s.code] = 1; }); });
        var big = S.misses >= HINT_AFTER;
        var html = "";
        ROWS.forEach(function (row) {
            html += '<div class="ht-row">';
            row.forEach(function (k) {
                var code = k[0], w = k[1] || 1, f = FINGER[code] || "", lbl = keyLabel(code);
                var produced = charOfCode(code);
                var hide = produced && S.faded.indexOf(produced) >= 0 && !S.showAll && !S.tabHeld;
                var cls = "ht-key f-" + f + (unlockedCodes[code] ? " is-known" : "");
                if (target && code === target.code) { cls += " is-target" + (big ? " is-big" : ""); }
                if (shiftCode && code === shiftCode) { cls += " is-target is-shift"; }
                html += '<div class="' + cls + '" data-code="' + code + '" style="flex:' + w + '"><span>' +
                    (hide ? "" : esc(lbl)) + "</span></div>";
            });
            html += "</div>";
        });
        el.innerHTML = html;
        // the finger to use, and the order for a dead-key accent (« ` puis e »)
        var fEl = app.querySelector(".ht-finger");
        if (fEl) {
            var fingers = FINGERS.map(function (fk) {
                var on = target && FINGER[target.code] === fk;
                var onShift = shiftCode && FINGER[shiftCode] === fk;
                return '<span class="ht-f f-' + fk + (on || onShift ? " is-on" : "") + (on && big ? " is-big" : "") + '"></span>';
            }).join("");
            var say = "";
            if (target) {
                say = L["finger_" + FINGER[target.code]] || "";
                if (shiftCode) { say = (L["finger_" + FINGER[shiftCode]] || "") + " (" + (L.shift || "Shift") + ") + " + say; }
                if (seq.length > 1 && step === 0) {
                    say += " — " + keyLabel(seq[0].code) + " " + (L.then || "") + " " + keyLabel(seq[1].code);
                }
            }
            fEl.innerHTML = '<div class="ht-hands">' + fingers + '</div><div class="ht-finger-name' + (big ? " is-big" : "") +
                '">' + esc(say) + "</div>";
        }
    }
    function pulseTarget() {
        var el = app.querySelector(".ht-key.is-target");
        if (!el) { return; }
        el.classList.remove("is-pulse");
        void el.offsetWidth; // restart the animation
        el.classList.add("is-pulse");
    }
    function toast(text) {
        var el = app.querySelector(".ht-toast");
        if (!el) { return; }
        el.textContent = text; el.hidden = false;
        clearTimeout(S.toast);
        S.toast = setTimeout(function () { el.hidden = true; }, 3500);
    }
    function showCaps(on) {
        var el = app.querySelector(".ht-caps");
        if (el) { el.hidden = !on; }
    }

    // ------------------------------------------------------------------ typing
    function onChar(ch, composed) {
        if (S.mode === "check") { checkChar(ch, false, composed || S.deadSeen); S.deadSeen = false; return; }
        if (S.mode !== "type" || S.waitingLine || !S.line.length) { return; }
        if (ch === "?") { S.showAll = true; renderKeyboard(); return; } // never in the text: « show the letters »
        ch = ch.normalize ? ch.normalize("NFC") : ch;
        var exp = expected();
        var t = now();
        if (S.caps && ch !== exp && ch.toLowerCase() === exp) { showCaps(true); return; } // not his mistake
        S.events.push({ e: exp, t: ch, c: S.lastCode, ms: Math.round(t - S.last) });
        S.last = t;
        S.deadSeen = false;
        if (ch !== exp) {
            S.misses += 1;
            renderKeyboard();
            pulseTarget();
            return;
        }
        S.pos += 1; S.misses = 0;
        if (S.pos >= wordText(S.word).length) { wordDone(); return; }
        renderLine(); renderKeyboard();
    }
    function wordDone() {
        var events = S.events, lastWord = S.word >= S.line.length - 1;
        S.events = []; S.seq += 1; S.showAll = false;
        if (S.build && S.build.placed < S.build.blocks.length) { S.build.placed += 1; renderBuild(true); }
        var params = { session_id: S.sessionId, seq: S.seq, events: events, need_line: lastWord };
        if (lastWord) { S.waitingLine = true; } else { S.word += 1; S.pos = 0; }
        renderLine(); renderKeyboard();
        S.queue = S.queue.then(function () { return rpcRetry("/word", params); }).then(function (res) {
            if (!res || S.mode !== "type") { return; }
            var before = S.keys.length;
            applyState(res);
            if (S.build) { S.build.placed = Math.max(S.build.placed, res.placed || 0); }
            if (res.new_keys && res.new_keys.length && S.keys.length > before) {
                toast((L.new_keys || "") + "  " + res.new_keys.map(function (k) { return k === " " ? (L.space || "␣") : k; }).join("  "));
            }
            if (res.milestone) { toast(L.milestone || ""); }
            if (res.build_done) { finish(true); return; }
            if (res.line) { setLine(res.line); renderLine(); }
            renderKeyboard();
        }, function () { /* a server error: the next word goes on */ });
    }
    function finish(buildDone) {
        S.mode = "end";
        var queued = S.queue;
        return queued.then(function () {
            return rpcRetry("/finish", { session_id: S.sessionId });
        }).then(function (res) {
            var b = res.build || S.build;
            app.innerHTML = '<div class="ht-center">' + exitButton() + '<div class="ht-card ht-end">' +
                "<h1>" + esc(buildDone ? (L.build_done || "") : (b ? b.name : "")) + "</h1>" +
                '<div class="ht-build ht-build-end">' + (b ? buildSvg(b.blocks, b.placed, { label: b.name }) : "") + "</div>" +
                '<p class="ht-today">' + esc(fmt(L.today, { n: res.today_minutes })) + "</p>" +
                '<div class="ht-actions"><button type="button" class="ht-btn ht-btn-main" data-act="start">' +
                esc(buildDone ? (L.next_build || "") : (L.start || "")) + '</button><button type="button" class="ht-btn" data-act="gallery">' +
                esc(L.gallery || "") + "</button></div></div></div>";
        });
    }

    // ------------------------------------------------------------------ the keyboard check
    function startCheck() {
        S.mode = "check";
        S.check = { i: 0, codes: {} };
        S.codeBuf = [];
        renderCheck();
        focusCapture();
    }
    function renderCheck(done) {
        var c = S.check, ch = CHECK_CHARS[c.i];
        app.innerHTML = '<div class="ht-center">' + exitButton() + '<div class="ht-card"><h2>' + esc(L.check_title || "") + "</h2>" +
            (done ? '<p class="ht-big-text">' + esc(L.check_done || "") + "</p>" :
                '<p class="ht-tip">' + esc(L.check_help || "") + '</p><p class="ht-check-prompt">' + esc(L.check_press || "") +
                ' <b class="ht-check-char">' + esc(ch) + '</b></p><div class="ht-dots">' +
                CHECK_CHARS.map(function (x, i) { return '<span class="ht-dot' + (i < c.i ? " is-done" : "") + '"></span>'; }).join("") +
                '</div><div class="ht-actions"><button type="button" class="ht-btn" data-act="skip">' + esc(L.check_skip || "") +
                "</button></div>") + "</div></div>";
    }
    /** One answer of the check: the key(s) that made `want` — two for a dead-key accent
     *  (the accent, then the letter), else the last key pressed. */
    function checkChar(ch, skip, twoKeys) {
        var c = S.check, want = c && CHECK_CHARS[c.i];
        if (!want) { return; }
        if (!skip && (ch || "").normalize("NFC") !== want) { S.codeBuf = []; return; }
        c.codes[want] = skip ? [] : (twoKeys ? S.codeBuf.slice(-2) : [S.lastCode]);
        S.codeBuf = [];
        c.i += 1;
        if (c.i < CHECK_CHARS.length) { renderCheck(); return; }
        S.mode = "busy";
        rpcRetry("/layout", { codes: c.codes }).then(function (res) {
            applyState(res);
            S.checked = true;
            renderCheck(true);
            return sleep(1200);
        }).then(start);
    }

    // ------------------------------------------------------------------ gallery
    function gallery() {
        S.mode = "gallery";
        app.innerHTML = '<div class="ht-loading">…</div>';
        rpcRetry("/gallery").then(function (res) {
            var items = (res.builds || []).map(function (b) {
                return '<figure class="ht-gal-item">' + buildSvg(b.blocks, b.placed, { ghost: false, label: b.name }) +
                    "<figcaption>" + esc(b.name) + "</figcaption></figure>";
            }).join("");
            app.innerHTML = '<div class="ht-gallery">' + exitButton() + "<h1>" + esc(L.gallery || "") + "</h1>" +
                (items ? '<div class="ht-gal-grid">' + items + "</div>" : '<p class="ht-tip">' + esc(L.gallery_empty || "") + "</p>") +
                '<div class="ht-actions"><button type="button" class="ht-btn" data-act="home">' + esc(L.back || "") +
                "</button></div></div>";
        });
    }

    // ------------------------------------------------------------------ events
    cap.addEventListener("keydown", function (e) {
        S.caps = !!(e.getModifierState && e.getModifierState("CapsLock"));
        if (!S.caps) { showCaps(false); }
        if (e.key === "Tab") {
            e.preventDefault();
            if (!S.tabHeld) { S.tabHeld = true; S.showAll = true; renderKeyboard(); }
            return;
        }
        if (MODIFIERS[e.code] || !e.code) { return; }
        S.codeBuf.push(e.code);
        if (S.codeBuf.length > 6) { S.codeBuf.shift(); }
        S.lastCode = S.mode === "check" ? e.code : physical(e.code);
        if (e.key === "Dead") { S.deadSeen = true; if (S.mode === "type") { renderKeyboard(); } }
        else if (S.mode === "check" && !e.isComposing && !S.deadSeen) { S.codeBuf = [e.code]; }
        if (e.key === "Enter") { e.preventDefault(); }
    });
    cap.addEventListener("keyup", function (e) {
        if (e.key === "Tab") { S.tabHeld = false; renderKeyboard(); }
    });
    cap.addEventListener("beforeinput", function (e) {
        // a dead-key accent in progress: let the composition finish (graded at compositionend)
        if (e.isComposing || e.inputType === "insertCompositionText") { return; }
        e.preventDefault();
        if (e.inputType !== "insertText" && e.inputType !== "insertFromComposition" && e.inputType !== "insertReplacementText") { return; }
        var data = e.data || "";
        if (!data) { return; }
        // some browsers send the composed text a second time right after compositionend
        if (data === S.composedData && now() - S.composedAt < 80) { return; }
        onChar(data);
    });
    cap.addEventListener("compositionend", function (e) {
        var data = e.data || "";
        S.composedData = data; S.composedAt = now();
        setTimeout(function () { cap.value = ""; }, 0);
        if (data) { onChar(data, true); }
    });
    cap.addEventListener("input", function (e) {
        if (!e.isComposing) { cap.value = ""; }
    });
    cap.addEventListener("blur", function () { setTimeout(focusCapture, 50); });
    document.addEventListener("mousedown", function (e) {
        if (!e.target.closest || !e.target.closest("button, a")) { setTimeout(focusCapture, 0); }
    });
    app.addEventListener("click", function (e) {
        var btn = e.target.closest && e.target.closest("[data-act]");
        if (!btn) { return; }
        var act = btn.getAttribute("data-act");
        if (act === "start") { start(); }
        else if (act === "gallery") { gallery(); }
        else if (act === "home") { renderHome(); }
        else if (act === "stop") { if (S.mode === "type") { finish(false); } }
        else if (act === "help") { S.showAll = true; renderKeyboard(); focusCapture(); }
        else if (act === "skip") { checkChar("", true); focusCapture(); }
    });

    // the labels first (the home screen speaks his language), then « Start »
    rpc("/labels").then(function (res) { L = res.labels || {}; renderHome(); }, function () { renderHome(); });
})();
