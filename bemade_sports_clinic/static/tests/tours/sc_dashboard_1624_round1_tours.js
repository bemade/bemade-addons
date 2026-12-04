/*
 * Task 1624, owner UAT round 1 (2026-10-29) — the dashboard in a browser
 * (tests/test_dashboard_tours_1624.py, phone 390 px and laptop 1366 px).
 * Synthetic data; language-independent triggers.
 *
 * « Suivre » a player from its card's « Details » (fetch, no reload), open
 * an « À faire » line into its activity cards, fold out an event's
 * « Details », then « Add my timesheet » on « Feuilles de temps
 * manquantes » lands on the event with its add-timesheet sheet open.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function noHorizontalScroll() {
    const doc = document.documentElement;
    assert(doc.scrollWidth <= doc.clientWidth + 1, `horizontal scroll (${doc.scrollWidth} > ${doc.clientWidth})`);
}

const WATCH = 'section[data-pk-dash-instance="watch"]';
const TODO = 'section[data-pk-dash-instance="todo"]';

tours.add("sc_1624_dashboard_round1", {
    steps: () => [
        {
            content: "The dashboard, in the default order (round 2: zone by zone)",
            trigger: 'section[data-pk-dash-instance="indicators"]',
            run() {
                const ids = [...document.querySelectorAll("section[data-pk-dash-instance]")].map((el) => el.dataset.pkDashInstance);
                assert(ids[0] === "today" && ids[1] === "todo" && ids[2] === "coverage", `order: ${ids}`);
                window.__sc1624NoReload = true;
                noHorizontalScroll();
            },
        },
        {
            content: "Open a player card's « Details »",
            trigger: `${WATCH} .o_sc_player_row button[data-pk-row-expand]`,
            run: "click",
        },
        {
            content: "« Follow » in the details",
            trigger: `${WATCH} .o_pk_row_detail:not([hidden]) button[data-sc-follow][data-sc-followed="0"]`,
            run: "click",
        },
        {
            content: "Followed in place (no reload)",
            trigger: `${WATCH} .o_pk_row_detail:not([hidden]) button[data-sc-follow][data-sc-followed="1"]`,
            run() {
                assert(window.__sc1624NoReload, "the page reloaded");
                const on = this.anchor.querySelector('[data-sc-follow-label="on"]');
                assert(on && !on.hidden, "the « Unfollow » label shows");
            },
        },
        {
            content: "Open « Overdue activities »",
            trigger: `${TODO} details[data-sc-todo="activities_overdue"] > summary`,
            run: "click",
        },
        {
            // Task 1736 r1 (deliberate update): « Reschedule » is the card's
            // pencil — the due date is edited in place, on the dashboard.
            content: "Its activity cards, with their actions",
            trigger: `${TODO} details[data-sc-todo="activities_overdue"][open] article[data-pk-activity] button[data-pk-action="activity.edit"]`,
            run: "click",
        },
        {
            content: "The card is edited in place on the dashboard (its due date)",
            trigger: `${TODO} details[data-sc-todo="activities_overdue"][open] article[data-pk-activity][data-pk-edit-open] [data-pk-edit-view="edit"]:not([hidden]) input[type="date"]`,
            run() {
                const card = this.anchor.closest("article[data-pk-activity]");
                assert(card.querySelector('[data-pk-action="activity.done"]'), "« Done » stays");
                card.querySelector("button[data-pk-edit-toggle]").click();
            },
        },
        {
            content: "Closed again",
            trigger: `${TODO} details[data-sc-todo="activities_overdue"][open] article[data-pk-activity]:not([data-pk-edit-open]) button[data-pk-action="activity.edit"]`,
        },
        {
            content: "Fold out an upcoming event's « Details »",
            trigger: 'section[data-pk-dash-instance="coverage"] [data-sc-event-row] button[data-pk-row-expand]',
            run: "click",
        },
        {
            content: "The event's details",
            trigger: 'section[data-pk-dash-instance="coverage"] [data-sc-event-details]:not([hidden]) [data-sc-ev-field="staff"]',
            run() {
                assert(this.anchor.textContent.trim() && this.anchor.textContent.trim() !== "—", "assigned staff");
                noHorizontalScroll();
            },
        },
        {
            content: "« Add my timesheet » on a missing one",
            trigger: 'section[data-pk-dash-instance="missing_timesheets"] a[data-sc-action="dashboard.timesheet.add"]',
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The event page, its add-timesheet sheet open",
            trigger: "dialog#sc_ts_add_sheet[open] form[data-sc-form='timesheet.add']",
        },
    ],
});
