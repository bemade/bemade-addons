/*
 * Task 1806 — the home's « Injuries to verify » cards get their body on
 * first unfold (tests/test_lazy_bodies_1806.py, phone 390 px). Synthetic
 * data; language-independent triggers.
 *
 * The card is rendered folded with an empty lazy body; its top-bar pencil
 * unfolds it, the body comes in, the Details group opens with its autosave
 * island mounted; a diagnosis edit saves and the card's title (a page
 * fragment) follows, without a reload.
 *
 * Real phone taps stay UNVERIFIED until /dev-review.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

const LINE = 'section[data-pk-dash-instance="todo"] details[data-sc-todo="verify"]';
const CARD = `${LINE} div[data-pk-edit-card="injury"]:has(.o_sc_injury_body[data-pk-lazy-url]):has([data-sc-injury-player-link]:contains("Synth, Yellow"))`;
const DIAGNOSIS = `${CARD}[data-sc-open] [data-pk-edit-card="injury-details"][data-pk-edit-open] owl-component input[id$="_diagnosis"]`;

tours.add("sc_1806_lazy_injury_card", {
    steps: () => [
        {
            content: "Open « Injuries to verify »",
            trigger: `${LINE} > summary`,
            run() {
                window.__sc1806NoReload = "1";
                this.anchor.click();
            },
        },
        {
            content: "The card comes folded, its body not rendered; tap its pencil",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-edit-toggle][data-pk-edit-for="injury-details"]`,
            run() {
                const card = this.anchor.closest(".o_sc_injury_item");
                assert(!card.hasAttribute("data-sc-open"), "the card is open");
                assert(card.querySelector(".o_pk_lazy_body .o_pk_lazy_loading"), "no lazy placeholder");
                assert(!card.querySelector(".o_sc_injury_sections"), "the body is in the page");
                this.anchor.click();
            },
        },
        {
            content: "Unfolded, body in, Details open with its island mounted: edit the diagnosis",
            trigger: DIAGNOSIS,
            run: "edit Synthetic lazy edit 1806",
        },
        {
            content: "Leave the field (saved on blur)",
            trigger: `${CARD} [data-pk-edit-card="injury-details"] .o_pk_edit_card_head`,
            run() {
                document.activeElement && document.activeElement.blur();
            },
        },
        {
            content: "The card's title follows the save, no reload",
            trigger: `${LINE} div[data-pk-edit-card="injury"] > .o_sc_injury_head .o_pk_row_title:contains("Synthetic lazy edit 1806")`,
            run() {
                assert(window.__sc1806NoReload === "1", "the page reloaded");
            },
        },
    ],
});
