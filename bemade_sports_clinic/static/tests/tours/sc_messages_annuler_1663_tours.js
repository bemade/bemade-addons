/*
 * Task 1663 — « Annuler » after an announcement archive, and an activity's
 * « Delete » with its confirm (tests/test_messages_annuler_1663.py, phone).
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

tours.add("sc_1663_announcement_undo", {
    steps: () => [
        {
            content: "The announcement is there; archive it",
            trigger: ".o_sc_announcement_body:contains(Synthetic tour announcement)",
            expectUnloadPage: true,
            run() {
                document.querySelector('[data-pk-section="team.announcement.archive"] button[type="submit"]').click();
            },
        },
        {
            content: "Archived at once; the toast offers « Undo »",
            trigger: '.o_pk_toast:not([hidden]) button[data-pk-toast-action]',
            expectUnloadPage: true,
            run() {
                assert(!document.querySelector(".o_sc_announcement_body"), "the announcement is still shown");
                assert(!window.location.search.includes("announcement_archived"), "the address still offers the undo");
                this.anchor.click();
            },
        },
        {
            content: "The announcement is back",
            trigger: ".o_sc_announcement_body:contains(Synthetic tour announcement)",
        },
    ],
});

// Task 1804: the to-do's delete is the kit's (bemade_portal_kit_activities:
// « Delete to-do », « Undo »), tested by its own suite.
