/*
 * Task 1675 — the external and internal injury notes are edited
 * independently, one pencil each (tests/test_split_injury_notes_1675.py,
 * phone + laptop). Language-independent triggers.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

/** The block's visible text, whitespace-normalised. */
function readText(el) {
    return (el ? el.textContent : '').replace(/\s+/g, ' ').trim();
}


function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

const NOTES = 'div.o_sc_injury_item[data-sc-open] section[data-pk-section="injury.notes"]';
const EXT = `${NOTES} [data-pk-edit-card="injury-notes-external"]`;
const INT = `${NOTES} [data-pk-edit-card="injury-notes-internal"]`;

function editing(card) {
    return !document.querySelector(`${card} [data-pk-edit-view="edit"]`).hidden;
}

function noteSteps(card, scope, text, other) {
    return [
        {
            content: `The ${scope} pencil`,
            trigger: `${card} button[data-pk-edit-toggle]`,
            run(helpers) {
                // CI 2026-10-25: compare the other note's TEXT only (its « last note »
                // stamp may legitimately be redrawn by the save's refresh).
                window[`__sc1675Other_${scope}`] = readText(document.querySelector(`${other} [data-pk-edit-view="read"] .o_pk_pre`));
                return helpers.click();
            },
        },
        {
            content: `Only the ${scope} editor opens`,
            trigger: `${card}[data-pk-edit-open] .o_pk_autosave[data-pk-autosave-field="${scope}_notes"] textarea[data-pk-replace="new"]`,
            run() {
                assert(!editing(other), "the other note opened too");
                assert(!document.querySelector(`${other}[data-pk-edit-open]`), "the other card is in edit mode");
            },
        },
        {
            content: `Write a new ${scope} note`,
            trigger: `${card} .o_pk_autosave[data-pk-autosave-field="${scope}_notes"] textarea[data-pk-replace="new"]`,
            run: `edit ${text}`,
        },
        {
            content: "Leave the field so it saves",
            trigger: `${card} .o_pk_autosave[data-pk-autosave-field="${scope}_notes"] textarea[data-pk-replace="new"]`,
            run() {
                this.anchor.blur(); this.anchor.dispatchEvent(new FocusEvent("blur"));
            },
        },
        {
            content: "Saved: the card's read view holds the new text and its stamp",
            trigger: `${card} [data-pk-edit-view="read"]:not(:visible):contains(${text})`,
            run() {
                assert(this.anchor.querySelector(`[data-sc-note-stamp="${scope}"]`), "no stamp");
            },
        },
        {
            content: `Close the ${scope} note (pencil)`,
            trigger: `${card} button[data-pk-edit-toggle]`,
            run: "click",
        },
        {
            content: "Closed; the other note's read view is unchanged",
            trigger: `${card}:not([data-pk-edit-open]) [data-pk-edit-view="read"] [data-sc-note-stamp="${scope}"]`,
            run() {
                const before = window[`__sc1675Other_${scope}`];
                const after = readText(document.querySelector(`${other} [data-pk-edit-view="read"] .o_pk_pre`));
                assert(before === after, `the other note's text changed: «${before}» → «${after}»`);
                assert(!editing(other), "the other note is in edit mode");
            },
        },
    ];
}

tours.add("sc_1675_split_notes", {
    steps: () => [
        ...noteSteps(EXT, "external", "T1675 new external", INT),
        ...noteSteps(INT, "internal", "T1675 new internal", EXT),
    ],
});
