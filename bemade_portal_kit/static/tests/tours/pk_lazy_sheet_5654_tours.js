/*
 * Task 5654 — a lazy sheet body behaves like an inline one, in a real
 * browser, on the style guide's « Lazy sheet » (tests/test_pk_lazy_sheet_body.py):
 * finger-down + tap = one body request; the autosave island mounts inside
 * the edit card opened on load; a save refreshes the body's fragment from
 * the body URL (never blanked), the sheet head's and the page row's from the
 * page; a fresh reopen mounts the island once. Synthetic values only.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const BODY_URL = "/pk/styleguide/sheet/body";
const SHEET = "#pk_sg_lazy_sheet";
const OPENER = 'button[data-pk-sheet-open="pk_sg_lazy_sheet"]';
const INPUT = `${SHEET}[open] .o_pk_sheet_body [data-pk-edit-card][data-pk-edit-open] owl-component input`;
const VALUE = "Lazy summary 5654";

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function bodyCalls() {
    return window.pkTourBodyCalls || 0;
}

function tap(selector) {
    const el = document.querySelector(selector);
    el.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, button: 0, pointerType: "touch" }));
    el.click();
}

tours.add("pk_lazy_sheet_5654", {
    steps: () => [
        {
            content: "Count the body requests; finger-down + tap on the opener",
            trigger: OPENER,
            run() {
                const fetch = window.fetch;
                window.pkTourBodyCalls = 0;
                window.fetch = function (input, init) {
                    if (String(input && input.url ? input.url : input).includes(BODY_URL)) {
                        window.pkTourBodyCalls += 1;
                    }
                    return fetch.call(this, input, init);
                };
                tap(OPENER);
            },
        },
        {
            content: "The island is mounted in the card opened on load; one request",
            trigger: INPUT,
            run() {
                assert(bodyCalls() === 1, `body requests on open: ${bodyCalls()}`);
                assert(document.querySelectorAll(`${SHEET} owl-component input`).length === 1, "island count");
            },
        },
        {
            content: "Edit the summary",
            trigger: INPUT,
            run: `edit ${VALUE}`,
        },
        {
            content: "Leave the field: it saves",
            trigger: INPUT,
            run() {
                const input = document.querySelector(INPUT);
                if (document.activeElement === input) {
                    input.blur();
                } else {
                    input.dispatchEvent(new FocusEvent("blur"));
                }
            },
        },
        {
            content: "The body's fragment refreshes from the body URL",
            trigger: `${SHEET} .o_pk_sheet_body [data-pk-fragment$=":sg_body"]:contains(${VALUE})`,
        },
        {
            content: "The head's and the row's fragments refresh from the page",
            trigger: `${SHEET} .o_pk_sheet_head [data-pk-fragment$=":sg_head"]:contains(${VALUE})`,
            run() {
                const body = document.querySelector(`${SHEET} .o_pk_sheet_body [data-pk-fragment$=":sg_body"]`);
                assert(!body.hidden, "the body fragment is hidden");
                assert(bodyCalls() === 2, `body requests after the save: ${bodyCalls()}`);
                assert(document.querySelectorAll(`${SHEET} owl-component input`).length === 1, "island count");
            },
        },
        {
            content: "The page row follows",
            trigger: `[data-pk-fragment$=":sg_row"]:contains(${VALUE})`,
        },
        {
            content: "Close the sheet",
            trigger: `${SHEET}[open] [data-pk-sheet-close]`,
            run: "click",
        },
        {
            content: "Reopen it (fresh)",
            trigger: OPENER,
            run() {
                tap(OPENER);
            },
        },
        {
            content: "One island again, with the saved value",
            trigger: `${INPUT}`,
            run() {
                const inputs = document.querySelectorAll(`${SHEET} owl-component input`);
                assert(inputs.length === 1, `island count after reopen: ${inputs.length}`);
                assert(inputs[0].value === VALUE, `value after reopen: ${inputs[0].value}`);
                assert(bodyCalls() === 3, `body requests after reopen: ${bodyCalls()}`);
                document.querySelector(SHEET).close();
            },
        },
    ],
});
