/*
 * Task 1816 — the consent hand-over view (template sc_consent_handover).
 * Inert outside [data-sc-consent-handover].
 *
 * - « Français / English »: shows the form text in the chosen language.
 * - The signature pad: a canvas drawn with pointer events (finger, pen or
 *   mouse), saved as a PNG data URL in the form's hidden « signature ».
 * - Submit: posted with fetch (ajax=1). On success the form is replaced by
 *   « Thank you… hand back the device ». Without a connection the payload
 *   (signature included, base64) is kept in localStorage under the page's
 *   key and sent again as soon as the browser is back online (or on the
 *   next load of this page); nothing else of the player is stored.
 */

function initHandover(root) {
    const form = root.querySelector("[data-sc-consent-form]");
    const canvas = root.querySelector("[data-sc-signature-pad]");
    if (!form || !canvas) {
        return;
    }
    const storeKey = root.dataset.scConsentKey;
    const errorBox = root.querySelector("[data-sc-consent-error]");
    const queuedBox = root.querySelector("[data-sc-consent-queued]");
    const doneBox = root.querySelector("[data-sc-consent-done]");
    const signatureInput = form.querySelector("[data-sc-signature-value]");

    // -- language toggle ------------------------------------------------
    for (const button of root.querySelectorAll("[data-sc-consent-lang]")) {
        button.addEventListener("click", () => {
            const lang = button.dataset.scConsentLang;
            for (const text of root.querySelectorAll("[data-sc-consent-text]")) {
                text.hidden = text.dataset.scConsentText !== lang;
            }
            for (const other of root.querySelectorAll("[data-sc-consent-lang]")) {
                const on = other === button;
                other.setAttribute("aria-pressed", on ? "true" : "false");
                other.classList.toggle("o_pk_btn_primary", on);
                other.classList.toggle("o_pk_btn_ghost", !on);
            }
        });
    }

    // -- signature pad ----------------------------------------------------
    const ctx = canvas.getContext("2d");
    let drawing = false;
    let signed = false;
    function resize() {
        const ratio = window.devicePixelRatio || 1;
        const width = canvas.clientWidth || 600;
        const height = canvas.clientHeight || 200;
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.lineWidth = 2.5;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        ctx.strokeStyle = "#111";
        signed = false;
        signatureInput.value = "";
    }
    function point(event) {
        const rect = canvas.getBoundingClientRect();
        return [event.clientX - rect.left, event.clientY - rect.top];
    }
    canvas.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        canvas.setPointerCapture(event.pointerId);
        drawing = true;
        const [x, y] = point(event);
        ctx.beginPath();
        ctx.moveTo(x, y);
    });
    canvas.addEventListener("pointermove", (event) => {
        if (!drawing) {
            return;
        }
        const [x, y] = point(event);
        ctx.lineTo(x, y);
        ctx.stroke();
        signed = true;
    });
    const stop = () => {
        if (drawing && signed) {
            signatureInput.value = canvas.toDataURL("image/png");
        }
        drawing = false;
    };
    canvas.addEventListener("pointerup", stop);
    canvas.addEventListener("pointercancel", stop);
    canvas.style.touchAction = "none";
    root.querySelector("[data-sc-signature-clear]")?.addEventListener("click", () => {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        signed = false;
        signatureInput.value = "";
    });
    resize();

    // -- submit / offline queue -------------------------------------------
    function showError(message) {
        errorBox.textContent = message;
        errorBox.hidden = !message;
    }
    function done() {
        form.hidden = true;
        queuedBox.hidden = true;
        doneBox.hidden = false;
        try {
            window.localStorage.removeItem(storeKey);
        } catch {
            // storage blocked: nothing was queued
        }
        doneBox.querySelector("a")?.focus();
    }
    async function send(entries) {
        const body = new FormData();
        for (const [name, value] of entries) {
            body.append(name, value);
        }
        body.set("ajax", "1");
        const response = await fetch(form.action, {
            method: "POST", body, credentials: "same-origin",
        });
        let payload = {};
        try {
            payload = await response.json();
        } catch {
            payload = { ok: false };
        }
        return { response, payload };
    }
    function queue(entries) {
        try {
            window.localStorage.setItem(storeKey, JSON.stringify(entries));
            queuedBox.hidden = false;
            return true;
        } catch {
            return false;
        }
    }
    async function flushQueued() {
        let entries = null;
        try {
            entries = JSON.parse(window.localStorage.getItem(storeKey) || "null");
        } catch {
            entries = null;
        }
        if (!entries) {
            return;
        }
        try {
            const { payload } = await send(entries);
            if (payload.ok) {
                done();
            } else {
                window.localStorage.removeItem(storeKey);
                queuedBox.hidden = true;
                showError(payload.error || "");
            }
        } catch {
            queuedBox.hidden = false; // still offline
        }
    }
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        showError("");
        if (!signatureInput.value) {
            showError(form.dataset.scSignMessage || canvas.getAttribute("aria-label") || "Signature");
            canvas.focus?.();
            return;
        }
        const entries = [...new FormData(form).entries()].filter(([, v]) => typeof v === "string");
        const submit = form.querySelector("[type=submit]");
        submit.disabled = true;
        try {
            const { payload } = await send(entries);
            if (payload.ok) {
                done();
            } else {
                showError(payload.error || "");
            }
        } catch {
            if (!queue(entries)) {
                showError(queuedBox.textContent);
            }
        } finally {
            submit.disabled = false;
        }
    });
    window.addEventListener("online", flushQueued);
    flushQueued();
}

function start() {
    for (const root of document.querySelectorAll("[data-sc-consent-handover]")) {
        if (!root.dataset.scConsentReady) {
            root.dataset.scConsentReady = "1";
            initHandover(root);
        }
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
} else {
    start();
}
