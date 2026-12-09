/*
 * Task 1798 — the injury card without <details>/<summary> (axe
 * « nested-interactive »), in a browser (tests/test_injury_card_a11y_1798.py).
 * Synthetic data; language-independent triggers.
 *
 * - sc_1798_player_card (player page, Injuries tab, opened with
 *   #injury-<id>): the hashed card is unfolded and the others folded; no
 *   control holds another one; the chevron is a focusable <button> whose
 *   aria-controls names the body; it folds / unfolds (aria-expanded,
 *   data-sc-open and the body follow); a hash change unfolds that card.
 * - sc_1798_home_lazy_card (home « Injuries to verify »): the chevron of a
 *   folded card whose body comes on first unfold brings the body in, then
 *   folds it again.
 *
 * Keyboard: Enter / Space on a <button> fire its « click » natively; a tour
 * cannot send trusted key events, so it checks the chevron is a focusable
 * button and activates it with click() (/dev-review checks the real keys).
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const CARD = "div.o_sc_injury_item";
const CHEVRON = ":scope > .o_sc_injury_head button[data-sc-injury-toggle]";
// A control whose content may not hold another focusable element.
const OUTER = 'a[href], button, summary, [role="button"], [role="link"]';
const INNER = 'a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"])';

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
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

function parts(card) {
    const chevron = card.querySelector(CHEVRON);
    return { chevron, body: chevron && document.getElementById(chevron.getAttribute("aria-controls")) };
}

function assertState(card, open) {
    const { chevron, body } = parts(card);
    assert(card.hasAttribute("data-sc-open") === open, `${card.id}: data-sc-open should be ${open}`);
    assert(chevron.getAttribute("aria-expanded") === String(open), `${card.id}: aria-expanded should be ${open}`);
    assert(body.hidden === !open, `${card.id}: the body should be ${open ? "shown" : "hidden"}`);
}

function assertNoNestedControls(card) {
    assert(card.tagName === "DIV", `${card.id} is a <${card.tagName.toLowerCase()}>`);
    assert(!card.querySelector(":scope > summary, :scope > .o_sc_injury_head summary, :scope > .o_sc_injury_head details"),
        `${card.id}: a summary / details in the card head`);
    for (const outer of card.querySelectorAll(OUTER)) {
        const inner = outer.querySelector(INNER);
        assert(!inner, `${card.id}: a <${inner && inner.tagName.toLowerCase()}> inside a <${outer.tagName.toLowerCase()}>`);
    }
    const { chevron, body } = parts(card);
    assert(chevron && chevron.tagName === "BUTTON" && chevron.type === "button", `${card.id}: the chevron is not a button`);
    assert(chevron.tabIndex >= 0, `${card.id}: the chevron is out of the tab order`);
    assert(chevron.getAttribute("aria-label"), `${card.id}: the chevron has no name`);
    assert(body && card.contains(body), `${card.id}: aria-controls does not name the card's body`);
}

tours.add("sc_1798_player_card", {
    steps: () => [
        {
            content: "The hashed card is unfolded, the others folded; no nested controls",
            trigger: `${CARD}[data-sc-open]`,
            async run() {
                const cards = [...document.querySelectorAll(CARD)];
                assert(cards.length >= 2, `2 cards expected, got ${cards.length}`);
                const hashed = window.location.hash.slice(1);
                await waitFor(() => document.getElementById(hashed)?.hasAttribute("data-sc-open"), "hashed card open");
                for (const card of cards) {
                    assertNoNestedControls(card);
                    assertState(card, card.id === hashed);
                }
            },
        },
        {
            content: "Keyboard: the chevron takes the focus; activating it folds the card",
            trigger: `${CARD}[data-sc-open] > .o_sc_injury_head button[data-sc-injury-toggle][aria-expanded="true"]`,
            run() {
                this.anchor.focus();
                assert(document.activeElement === this.anchor, "the chevron did not take the focus");
                this.anchor.click(); // what Enter / Space do on a <button>
            },
        },
        {
            content: "Folded: every card",
            trigger: `${CARD}:not([data-sc-open]) > .o_sc_injury_head button[data-sc-injury-toggle][aria-expanded="false"]`,
            run() {
                for (const card of document.querySelectorAll(CARD)) {
                    assertState(card, false);
                }
                assert(document.activeElement.matches("[data-sc-injury-toggle]"), "the focus left the chevron");
            },
        },
        {
            content: "The chevron unfolds it again",
            trigger: `${CARD} > .o_sc_injury_head button[data-sc-injury-toggle][aria-expanded="false"]`,
            run: "click",
        },
        {
            content: "Unfolded by the chevron",
            trigger: `${CARD}[data-sc-open] > .o_sc_injury_head button[data-sc-injury-toggle][aria-expanded="true"]`,
            run() {
                assertState(this.anchor.closest(CARD), true);
                this.anchor.click();
            },
        },
        {
            content: "A hash change unfolds that card",
            trigger: `${CARD}:not([data-sc-open])`,
            async run() {
                const cards = [...document.querySelectorAll(CARD)];
                const target = cards.find((card) => card.id !== window.location.hash.slice(1));
                window.location.hash = `#${target.id}`;
                await waitFor(() => target.hasAttribute("data-sc-open"), "the hashed card unfolds");
                assertState(target, true);
            },
        },
    ],
});

const LINE = 'section[data-pk-dash-instance="todo"] details[data-sc-todo="verify"]';

tours.add("sc_1798_home_lazy_card", {
    steps: () => [
        {
            content: "Open « Injuries to verify »",
            trigger: `${LINE} > summary`,
            run: "click",
        },
        {
            content: "A folded card with a lazy body: no nested controls; its chevron unfolds it",
            trigger: `${LINE} ${CARD}:not([data-sc-open]):has(.o_sc_injury_body[data-pk-lazy-url]) button[data-sc-injury-toggle]`,
            run() {
                const card = this.anchor.closest(CARD);
                assertNoNestedControls(card);
                assertState(card, false);
                assert(!card.querySelector(".o_sc_injury_sections"), "the body is already in");
                window.__sc1798Card = card.id;
                this.anchor.click();
            },
        },
        {
            content: "Unfolded, the body in",
            trigger: `${LINE} ${CARD}[data-sc-open] .o_sc_injury_body .o_sc_injury_sections`,
            run() {
                const card = document.getElementById(window.__sc1798Card);
                assertState(card, true);
                assert(parts(card).body.dataset.pkLoaded === "1", "the body is not marked loaded");
                card.querySelector(CHEVRON).click();
            },
        },
        {
            content: "Folded again",
            trigger: `${LINE} ${CARD}:not([data-sc-open]) > .o_sc_injury_head button[data-sc-injury-toggle][aria-expanded="false"]`,
            async run() {
                const card = document.getElementById(window.__sc1798Card);
                await waitFor(() => !card.hasAttribute("data-sc-open"), "the card folds");
                assertState(card, false);
                assert(card.querySelector(".o_sc_injury_sections"), "the loaded body was dropped");
            },
        },
    ],
});
