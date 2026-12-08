/*
 * Task 1652 — a player card's allergy / medical-alert pill opens the
 * player's medical popup (inert outside .o_pk_app).
 *
 * button[data-pk-sheet-open] sits inside the card (often its link or its
 * <summary>): the tap opens the page-level sheet it names and never follows
 * the card's link nor toggles the card (capture phase, so the kit's own
 * click handler never sees it). No such sheet on the page: the player's
 * Info tab (data-sc-med-fallback), as before.
 *
 * Task 1806: the page holds ONE shared sheet per family (sc_app_layout);
 * the pill's data-pk-sheet-url is the player's body, loaded on every open
 * through the kit's opener (pk_sheets.openSheet: fetch, islands mounted,
 * « pk:lazy-loaded », fragments refreshed from that URL after a save; the
 * kit's finger-down prefetch applies). The family's head pill comes with the
 * body (data-sc-med-head-src) and is shown in the sheet's head
 * (data-sc-med-head-slot), on load and after every refresh.
 */
import { openSheet } from "@bemade_portal_kit/js/pk_sheets";

function sheetFor(pill) {
    const id = pill.dataset.pkSheetOpen || "";
    const root = pill.closest(".o_pk_app");
    return (id && root && root.querySelector(`dialog.o_pk_sheet[id="${CSS.escape(id)}"]`)) || null;
}

function syncHead(dialog) {
    const slot = dialog && dialog.querySelector("[data-sc-med-head-slot]");
    if (!slot) {
        return;
    }
    const source = dialog.querySelector(".o_pk_sheet_body [data-sc-med-head-src]");
    slot.replaceChildren(...(source ? [...source.childNodes].map((node) => node.cloneNode(true)) : []));
}

document.addEventListener(
    "click",
    (ev) => {
        const pill = ev.target.closest && ev.target.closest(".o_sc_med_card_pill[data-pk-sheet-open]");
        if (!pill || !pill.closest(".o_pk_app")) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const dialog = sheetFor(pill);
        const url = pill.dataset.pkSheetUrl;
        if (dialog && url && typeof dialog.showModal === "function") {
            // #1641: no focus left inside a read fragment for the dialog to
            // give back (the card would never refresh after an edit).
            pill.blur();
            // The kit's shared-sheet opener contract (pk_sheets.js): the
            // body URL on the sheet, fresh on every open.
            dialog.dataset.pkLazyUrl = url;
            dialog.dataset.pkLazyFresh = "1";
            dialog.querySelector("[data-sc-med-head-slot]")?.replaceChildren();
            openSheet(dialog.id);
        } else if (pill.dataset.scMedFallback) {
            window.location.assign(pill.dataset.scMedFallback);
        }
    },
    true
);

// The head pill follows the body: once loaded, and after a save refreshed it.
function syncFrom(ev) {
    const dialog = ev.target instanceof Element ? ev.target.closest("dialog.o_pk_sheet") : null;
    if (dialog) {
        syncHead(dialog);
        return;
    }
    for (const sheet of document.querySelectorAll(".o_pk_app dialog.o_pk_sheet [data-sc-med-head-slot]")) {
        syncHead(sheet.closest("dialog"));
    }
}
document.addEventListener("pk:lazy-loaded", syncFrom);
document.addEventListener("pk:fragments", syncFrom);
