/*
 * Task 1611 — read fragments in a browser: what shows follows an in-place
 * save WITHOUT « Done » and without a reload; « back » reloads a page only
 * when something was saved after it was rendered.
 * Run by tests/test_app_shell_fragments_tours_1611.py (phone 390 px and
 * laptop 1366 px). Synthetic data; language-independent triggers.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

/** Poll ``check`` (hidden nodes included) until true, or fail. */
async function waitFor(check, message, timeout = 8000) {
    const start = Date.now();
    while (!check()) {
        if (Date.now() - start > timeout) {
            throw new Error(`timeout: ${message}`);
        }
        await new Promise((resolve) => setTimeout(resolve, 100));
    }
}

function frag(suffix) {
    return document.querySelector(`[data-pk-fragment$=":${suffix}"]`);
}

function markNoReload() {
    window.__sc1611NoReload = "1";
}

function assertNoReload() {
    assert(window.__sc1611NoReload === "1", "the page reloaded");
}

/** Type a value into an input / textarea and leave it (headless CI blur). */
function typeAndLeave(input, value) {
    input.focus();
    input.value = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    input.blur();
    input.dispatchEvent(new FocusEvent("blur")); // headless CI: blur() fires no event without window focus
}

// -------------------------------------------- player page (Info tab)
const IDENTITY = '[data-pk-edit-card="identity"]';
const MED_PILLS = '[data-pk-section="player.medical"]';

tours.add("sc_1611_player_fragments", {
    steps: () => [
        {
            content: "Player page; open the identity card",
            trigger: `${IDENTITY} button[data-pk-edit-toggle]`,
            run(helpers) {
                markNoReload();
                return helpers.click();
            },
        },
        {
            content: "Rename the player and leave the field",
            trigger: `${IDENTITY} [data-pk-edit-view="edit"]:not([hidden]) .o_pk_autosave[data-pk-autosave-field="last_name"] input`,
            run() {
                typeAndLeave(this.anchor, "Zedsynth");
            },
        },
        {
            content: "Confirm the identity correction",
            trigger: '.o_pk_autosave[data-pk-autosave-field="last_name"] .o_pk_confirm_banner .o_pk_confirm_ok',
            run: "click",
        },
        {
            content: "Saved",
            trigger: '.o_pk_autosave[data-pk-autosave-field="last_name"][data-pk-autosave-state="saved"]',
        },
        {
            content: "Title, document title, hero name + initials follow — no « Done », no reload",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => frag("appbar") && frag("appbar").textContent.includes("Zedsynth"), "app bar title");
                await waitFor(() => document.title.includes("Zedsynth"), "document title");
                const hero = frag("hero-head");
                assert(hero.textContent.includes("Zedsynth"), "hero name");
                assert(hero.querySelector(".o_pk_avatar").textContent.trim() === "PZ", "hero initials");
                assert(document.querySelector(`${IDENTITY}[data-pk-edit-open]`), "the card closed");
                assertNoReload();
            },
        },
        {
            content: "Set the date of birth and leave it",
            trigger: `${IDENTITY} .o_pk_autosave[data-pk-autosave-field="date_of_birth"] input`,
            run() {
                // 16 years and ~2 months ago: the birthday has always passed, whatever
                // today's date (a fixed « YYYY-01-02 » read 15 on New Year's Day).
                const d = new Date();
                d.setFullYear(d.getFullYear() - 16);
                d.setDate(d.getDate() - 60);
                const pad = (n) => String(n).padStart(2, "0");
                typeAndLeave(this.anchor, `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`);
            },
        },
        {
            content: "Saved",
            trigger: `${IDENTITY} .o_pk_autosave[data-pk-autosave-field="date_of_birth"][data-pk-autosave-state="saved"]`,
        },
        {
            content: "The identity read view (behind the open card) shows the age",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => {
                    const read = frag("identity");
                    return read && [...read.querySelectorAll("dd")].some((dd) => dd.textContent.trim() === "16");
                }, "age 16");
                assert(frag("identity").hidden, "the read view must stay hidden while editing");
                assertNoReload();
            },
        },
        {
            // Task 1630: the allergies are the header's « Allergies » pill;
            // a therapist edits them in its popup (task 1677: the list).
            content: "Open the Allergies pill's popup",
            trigger: `${MED_PILLS} button[data-sc-med-pill="allergy"]`,
            run: "click",
        },
        {
            content: "« + Ajouter »",
            trigger: `dialog[open] [data-pk-section="medical.allergy"] .o_pk_list_header button[data-pk-list-add-toggle]`,
            run: "click",
        },
        {
            content: "Add an allergy",
            trigger: `dialog[open] [data-pk-section="medical.allergy"] details[open] form[data-sc-med-add] input[name="name"]`,
            run() {
                this.anchor.value = "Synthetic pollen";
                this.anchor.form.requestSubmit();
            },
        },
        {
            content: "The popup's list is refreshed in place",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => {
                    const list = frag("medical-allergy-items");
                    return list && list.textContent.includes("Synthetic pollen");
                }, "item shown");
                assertNoReload();
            },
        },
        {
            content: "Its pencil",
            trigger: `dialog[open] [data-pk-section="medical.allergy"] [data-sc-med-item] button[data-pk-edit-toggle]`,
            run: "click",
        },
        {
            content: "The trash can",
            trigger: `dialog[open] [data-pk-section="medical.allergy"] [data-sc-med-item][data-pk-edit-open] .o_sc_med_card_row button[data-sc-med-item-delete]:visible`,
            run: "click",
        },
        {
            // Task 1736 (deliberate update): a permanent delete asks first.
            content: "Confirm the delete",
            trigger: "dialog[data-pk-confirm][open] [data-pk-confirm-ok]",
            run: "click",
        },
        {
            content: "The item goes",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => !frag("medical-allergy-items").textContent.includes("Synthetic pollen"), "item gone");
                assertNoReload();
            },
        },
    ],
});

// ------------------------------------- injury card (player Injuries tab)
const CARD = ".o_sc_injury_item[data-sc-open]";

const CARD_DETAILS = `${CARD} section[data-pk-edit-card="injury-details"]`;

tours.add("sc_1611_injury_stage", {
    steps: () => [
        {
            content: "Open card: the Details pencil (task 1616: one per group)",
            // Task 1736 (deliberate update): the Details pencil is the card's top-bar pencil.
            trigger: `${CARD} > .o_sc_injury_head button[data-pk-edit-toggle][data-pk-edit-for="injury-details"]`,
            run(helpers) {
                markNoReload();
                return helpers.click();
            },
        },
        // Task 1631: the status is the header pill (« Resolved » = the
        // resolve sheet), no longer in the Details edit view.
        {
            content: "Open the status pill",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-pill-key="stage"]:not([aria-busy]) button.o_pk_pill_select`,
            run: "click",
        },
        {
            content: "« Resolved »",
            trigger: `${CARD} > .o_sc_injury_head [data-pk-pill-key="stage"] [role="menuitemradio"][data-pk-pill-value="resolved"]`,
            run: "click",
        },
        {
            content: "Confirm the date",
            trigger: "#sc_injury_resolve_sheet[open] [data-sc-injury-resolve-confirm]",
            run: "click",
        },
        {
            content: "The summary turns green at once, the card stays open in edit mode",
            trigger: `${CARD} > .o_sc_injury_head .o_pk_dot.o_pk_tone_green`,
            run() {
                assert(document.querySelector(`${CARD_DETAILS}[data-pk-edit-open]`), "the card closed");
                assertNoReload();
                const proposal = document.querySelector("#sc_proposal_sheet[open] [data-sc-proposal-dismiss]");
                if (proposal) {
                    proposal.click();
                }
            },
        },
        {
            content: "Done",
            trigger: `${CARD_DETAILS} [data-pk-edit-done]`,
            run: "click",
        },
        {
            content: "The read view shows the resolution date; resolved card moved last",
            trigger: `${CARD_DETAILS} [data-pk-edit-view="read"]:not([hidden])`,
            async run() {
                const card = document.querySelector(CARD);
                await waitFor(() => {
                    const items = [...document.querySelectorAll('[data-pk-section="player.injuries"] [data-pk-fragment-item]')];
                    return items[items.length - 1] === card;
                }, "resolved card last");
                assert(card.querySelectorAll('[data-pk-edit-card="injury-details"] [data-pk-edit-view="read"] dt').length >= 2, "read rows");
                assertNoReload();
            },
        },
    ],
});

// ------------------------------------------- event page + timesheet
const EVENT = '[data-pk-edit-card="event"]';

tours.add("sc_1611_event_when", {
    steps: () => [
        {
            content: "Event card: pencil",
            trigger: `${EVENT} button[data-pk-edit-toggle]`,
            run(helpers) {
                markNoReload();
                return helpers.click();
            },
        },
        {
            content: "New start time",
            trigger: `${EVENT} .o_pk_autosave[data-pk-autosave-field="date_start"] input`,
            run() {
                typeAndLeave(this.anchor, "2026-02-02T08:15");
            },
        },
        {
            content: "Saved",
            trigger: `${EVENT} .o_pk_autosave[data-pk-autosave-field="date_start"][data-pk-autosave-state="saved"]`,
        },
        {
            content: "« When » follows (read view behind the open card)",
            trigger: ".o_pk_app",
            async run() {
                await waitFor(() => frag("read") && frag("read").textContent.includes("08:15"), "When 08:15");
                assertNoReload();
            },
        },
        {
            content: "Done",
            trigger: `${EVENT} [data-pk-edit-done]`,
            run: "click",
        },
        {
            content: "Timesheet card: pencil",
            trigger: '[data-pk-edit-card^="timesheet-"] button[data-pk-edit-toggle]',
            run: "click",
        },
        {
            content: "Coverage end two hours after the start",
            trigger: '[data-pk-edit-card^="timesheet-"] .o_pk_autosave[data-pk-autosave-field="coverage_end"] input',
            run() {
                typeAndLeave(this.anchor, "2026-02-02T12:00");
            },
        },
        {
            content: "Saved",
            trigger: '[data-pk-edit-card^="timesheet-"] .o_pk_autosave[data-pk-autosave-field="coverage_end"][data-pk-autosave-state="saved"]',
        },
        {
            content: "Done: the read lines show the new total",
            trigger: '[data-pk-edit-card^="timesheet-"] [data-pk-edit-done]',
            run: "click",
        },
        {
            content: "Coverage hours 2:00",
            trigger: '[data-pk-edit-card^="timesheet-"] [data-pk-edit-view="read"]:not([hidden]) dd:contains("2:00")',
            run: assertNoReload,
        },
    ],
});

// -------------------------------------- back after a change: roster row
// history.back() may restore a page from the back/forward cache with this
// tour's old step timers: like the 1579 tours, the team page reloads itself
// when restored (the « back » check would reload it too: a save happened).
function reloadIfRestored() {
    window.addEventListener("pageshow", (ev) => {
        if (ev.persisted) {
            window.location.reload();
        }
    });
}

const ROSTER_ROW = '[data-pk-section="team.roster"] .o_sc_player_row:has(a.o_pk_link_row_main:contains("Zedback"))';

tours.add("sc_1611_back_roster", {
    steps: () => [
        {
            content: "Team roster: the player is available",
            trigger: `${ROSTER_ROW} .o_pk_dot.o_pk_tone_green`,
            run() {
                reloadIfRestored();
                this.anchor.closest(".o_sc_player_row").querySelector("a.o_pk_link_row_main").click();
            },
            expectUnloadPage: true,
        },
        // Task 1627: « No play » from the header's status pills (Match no,
        // then Practice no) — no pencil.
        {
            content: "Player page: open the Match pill",
            trigger: '[data-pk-pill-key="match"]:not([aria-busy]) button.o_pk_pill_select',
            run: "click",
        },
        {
            content: "Match: No",
            trigger: '[data-pk-pill-key="match"] [role="menuitemradio"][data-pk-pill-value="no"]',
            run: "click",
        },
        {
            content: "Saved in place; open the Practice pill",
            trigger: '[data-pk-pill-key="practice"]:not([aria-busy]) button.o_pk_pill_select',
            run() {
                if (!document.querySelector('[data-pk-pill-key="match"]:not([aria-busy]) button.o_pk_chip_red')) {
                    throw new Error("match not saved yet");
                }
                this.anchor.click();
            },
        },
        {
            content: "Practice: No",
            trigger: '[data-pk-pill-key="practice"] [role="menuitemradio"][data-pk-pill-value="no"]:not([aria-disabled])',
            run: "click",
        },
        {
            content: "Saved; back",
            trigger: '[data-pk-pill-key="practice"]:not([aria-busy]) button.o_pk_pill_select.o_pk_chip_red',
            run() {
                window.history.back();
            },
            expectUnloadPage: true,
        },
        {
            content: "The roster row shows the new status",
            trigger: `${ROSTER_ROW} .o_pk_dot.o_pk_tone_red`,
        },
    ],
});

// ----------------------------------- the « back » check, deterministic
function renderedAt() {
    return Number(document.querySelector(".o_pk_app").dataset.pkRenderedAt);
}

tours.add("sc_1611_back_check", {
    steps: () => [
        {
            content: "Shown again from the cache, nothing saved since: no reload",
            trigger: ".o_pk_app[data-pk-rendered-at]",
            async run() {
                markNoReload();
                window.sessionStorage.setItem("pk_dirty_at:v1", String(renderedAt() - 60000));
                window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
                await new Promise((resolve) => setTimeout(resolve, 500));
                assertNoReload();
            },
        },
        {
            content: "Shown again after a save made elsewhere: it reloads",
            trigger: ".o_pk_app[data-pk-rendered-at]",
            run() {
                window.sessionStorage.setItem("pk_dirty_at:v1", String(renderedAt() + 60000));
                window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
            },
            expectUnloadPage: true,
        },
        {
            content: "Reloaded (a fresh render, no loop)",
            trigger: ".o_pk_app[data-pk-rendered-at]",
            run() {
                assert(window.__sc1611NoReload !== "1", "the page did not reload");
                window.sessionStorage.removeItem("pk_dirty_at:v1");
            },
        },
    ],
});
