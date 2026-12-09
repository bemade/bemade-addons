/*
 * Task 1641 — the injury card's « Résoudre » button refreshes the card
 * (tests/test_resolve_refresh_tours_1641.py, phone 390 px and laptop).
 *
 * The focus is where a tap leaves it before the sheet opens — on the
 * button (Chrome desktop / Android), or on the nearest focusable ancestor
 * (WebKit — Safari and Chrome on iPhone — never focuses a tapped button).
 * That ancestor was the card's <summary>; task 1798: the head is a <div>
 * (not focusable), so the « summary » variant now taps with nothing focused
 * (the page body), as WebKit does there. The native dialog
 * gives that focus back when it closes, and a fragment holding the focus is
 * never swapped (the root cause). Then the sheet is confirmed: the card's
 * status pill must read « resolved » and the « Resolve » button must be gone
 * without a reload. Run on a collapsed row and on an open card.
 *
 * A real phone tap-through stays UNVERIFIED until /dev-review.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const SHEET = "dialog#sc_injury_resolve_sheet";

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

function card(diagnosis) {
    return [...document.querySelectorAll("div.o_sc_injury_item")].find((node) =>
        node.querySelector(".o_sc_injury_head").textContent.includes(diagnosis)
    );
}

function pillValue(diagnosis) {
    const node = card(diagnosis);
    const pill = node && node.querySelector(".o_sc_injury_head [data-pk-pill-value]");
    return pill ? pill.dataset.pkPillValue : null;
}

function resolveSteps(diagnosis, { open, focus }) {
    const state = open ? "[data-sc-open]" : ":not([data-sc-open])";
    return [
        {
            content: `Focus the ${focus}, then tap « Resolve » on the ${open ? "open card" : "collapsed row"}`,
            trigger: `div.o_sc_injury_item${state} .o_sc_injury_head button[data-sc-injury-quick=resolve]`,
            run() {
                window.__sc1641NoReload = "1";
                const button = card(diagnosis).querySelector(".o_sc_injury_head button[data-sc-injury-quick=resolve]");
                if (focus === "summary") {
                    // Task 1798: no focusable ancestor in the card any more.
                    if (document.activeElement && document.activeElement !== document.body) {
                        document.activeElement.blur();
                    }
                    assert([document.body, null].includes(document.activeElement), "something holds the focus");
                } else {
                    button.focus();
                    assert(document.activeElement === button, `the ${focus} did not take the focus`);
                }
                button.click();
            },
        },
        {
            content: "Confirm in the sheet",
            trigger: `${SHEET}[open] [data-sc-injury-resolve-confirm]`,
            run() {
                // The confirm button holds the focus when tapped, as on a device.
                this.anchor.focus();
                this.anchor.click();
            },
        },
        {
            content: "The card reads « resolved », its « Resolve » button gone — no reload",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => !document.querySelector(`${SHEET}[open]`), "sheet closed");
                await waitFor(
                    () => pillValue(diagnosis) === "resolved",
                    `the card's pill still reads ${pillValue(diagnosis)}`
                );
                assert(
                    !card(diagnosis).querySelector(".o_sc_injury_head button[data-sc-injury-quick]"),
                    "the « Resolve » button is still shown"
                );
                assert(card(diagnosis).hasAttribute("data-sc-open") === open, "the card opened / closed");
                assert(window.__sc1641NoReload === "1", "the page reloaded");
            },
        },
    ];
}

for (const focus of ["button", "summary"]) {
    tours.add(`sc_1641_resolve_row_${focus}`, {
        steps: () => resolveSteps("Synthetic ankle", { open: false, focus }),
    });
    tours.add(`sc_1641_resolve_open_card_${focus}`, {
        steps: () => resolveSteps("Synthetic ankle", { open: true, focus }),
    });
}
