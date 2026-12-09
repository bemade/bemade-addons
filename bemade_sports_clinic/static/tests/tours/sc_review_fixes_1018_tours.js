/*
 * Review fixes 2026-10-18 — browser tours (tests/test_review_fixes_tours_1018.py).
 * Language-independent triggers, synthetic fixtures.
 *
 * - sc_1018_header_pencil: the player header is a read view; its ONE pencil
 *   opens the edit view (recommendation — task 1627: the status pills are
 *   live in the read view —, both return
 *   dates, « Remove player » only there — task 1630: the allergies moved to
 *   the header's pills); the recommendation saved there shows in the read
 *   view after « Done » (no reload).
 * - sc_1018_injury_dates: on an injury card, « Resolved » hides the
 *   predicted resolution date and shows the resolution date in place.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const HERO = '[data-pk-section="player.hero"]';

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function visible(selector) {
    const el = document.querySelector(selector);
    return Boolean(el && el.offsetParent);
}

async function waitFor(check, message, timeout = 8000) {
    const start = Date.now();
    while (!check()) {
        if (Date.now() - start > timeout) {
            throw new Error(`timeout: ${message}`);
        }
        await new Promise((resolve) => setTimeout(resolve, 100));
    }
}

tours.add("sc_1018_header_pencil", {
    steps: () => [
        {
            content: "Read view: status pills (task 1627; task 1753: outside the read view), no « Remove player »; open the pencil",
            trigger: `${HERO} [data-pk-section="player.status"] [data-pk-pill-key="match"] button.o_pk_pill_select`,
            run() {
                window.__sc1018NoReload = true;
                assert(!document.querySelector(`${HERO} .o_pk_autosave[data-pk-autosave-field="sc_status"]`), "a 4-way selector");
                assert(!visible(`${HERO} [data-sc-action="player.remove"]`), "« Remove player » shown in read mode");
                document.querySelector(`${HERO} [data-pk-card-icons] > button[data-pk-edit-toggle]`).click();
            },
        },
        {
            content: "Edit view: every header field and « Remove player »",
            trigger: `${HERO} [data-pk-edit-view="edit"]:not([hidden]) .o_pk_autosave[data-pk-autosave-field="training_recommendation"] textarea`,
            run() {
                // Task 1630: no allergies in the header pencil (the pills' popups).
                assert(!document.querySelector(`${HERO} [data-pk-edit-view="edit"] .o_pk_autosave[data-pk-autosave-field^="allerg"]`), "allergies in the pencil");
                // Task 1627: no status selector in the pencil any more.
                assert(!document.querySelector(`${HERO} .o_pk_autosave[data-pk-autosave-field="sc_status"]`), "status in the pencil");
                for (const field of ["training_recommendation", "predicted_return_date", "return_date"]) {
                    assert(visible(`${HERO} .o_pk_autosave[data-pk-autosave-field="${field}"]`), `${field} missing`);
                }
                assert(visible(`${HERO} [data-sc-action="player.remove"]`), "« Remove player » hidden in edit mode");
                assert(!visible(`${HERO} [data-pk-edit-view="read"]`), "read view still shown");
            },
        },
        {
            content: "Type the recommendation",
            trigger: `${HERO} [data-pk-edit-view="edit"] .o_pk_autosave[data-pk-autosave-field="training_recommendation"] textarea`,
            run: "edit Synthetic latex",
        },
        {
            content: "Leave the field so it saves",
            trigger: `${HERO} [data-pk-edit-view="edit"] .o_pk_autosave[data-pk-autosave-field="training_recommendation"] textarea`,
            run() {
                this.anchor.blur();
                this.anchor.dispatchEvent(new FocusEvent("blur")); // headless CI
            },
        },
        {
            content: "Saved",
            trigger: `${HERO} [data-pk-edit-view="edit"] .o_pk_autosave[data-pk-autosave-field="training_recommendation"][data-pk-autosave-state="saved"]`,
        },
        {
            content: "« Done »",
            trigger: `${HERO} [data-pk-edit-view="edit"] button[data-pk-edit-done]`,
            run: "click",
        },
        {
            content: "The read view shows the recommendation (read fragment, no reload)",
            trigger: `${HERO} [data-pk-edit-view="read"]`,
            async run() {
                await waitFor(
                    () => (document.querySelector(`${HERO} [data-pk-section="player.training"]`) || {})
                        .textContent?.includes("Synthetic latex"),
                    "recommendation"
                );
                assert(window.__sc1018NoReload, "the page reloaded");
                assert(!visible(`${HERO} [data-sc-action="player.remove"]`), "« Remove player » shown after Done");
            },
        },
    ],
});

const CARD = "div.o_sc_injury_item[data-sc-open]";
const DETAILS = `${CARD} [data-pk-edit-card="injury-details"]`;

tours.add("sc_1018_injury_dates", {
    steps: () => [
        {
            content: "Open the card's details pencil",
            trigger: `${CARD} > .o_sc_injury_head button[data-pk-edit-toggle][data-pk-edit-for="injury-details"]`, // task 1736: the top-bar pencil
            run: "click",
        },
        {
            content: "Active: the predicted date, not the resolution date",
            trigger: `${DETAILS} [data-pk-edit-view="edit"]:not([hidden]) .o_pk_autosave[data-pk-autosave-field="predicted_resolution_date"]`,
            run() {
                assert(!visible(`${DETAILS} .o_pk_autosave[data-pk-autosave-field="resolution_date"]`), "resolution date shown");
            },
        },
        // Task 1631: resolved from the header pill (the resolve sheet).
        {
            content: "Open the status pill",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-pill-key="stage"]:not([aria-busy]) button.o_pk_pill_select`,
            run: "click",
        },
        {
            content: "Mark it resolved",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-pill-key="stage"] [role="menuitemradio"][data-pk-pill-value="resolved"]`,
            run: "click",
        },
        {
            content: "Confirm the date",
            trigger: "#sc_injury_resolve_sheet[open] [data-sc-injury-resolve-confirm]",
            run: "click",
        },
        {
            content: "Resolved: the resolution date shows, the predicted one goes (in place)",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-pill-key="stage"]:not([aria-busy]) button.o_pk_pill_select.o_pk_chip_green`,
            async run() {
                await waitFor(
                    () => visible(`${DETAILS} .o_pk_autosave[data-pk-autosave-field="resolution_date"]`)
                        && !visible(`${DETAILS} .o_pk_autosave[data-pk-autosave-field="predicted_resolution_date"]`),
                    "the date fields flip"
                );
                const dismiss = document.querySelector("dialog#sc_proposal_sheet[open] [data-sc-proposal-dismiss]");
                if (dismiss) {
                    dismiss.click();
                }
            },
        },
    ],
});
