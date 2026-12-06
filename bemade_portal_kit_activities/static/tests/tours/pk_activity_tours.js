/*
 * Task 5588 — browser tours of the to-dos (run by
 * tests/test_pk_activity_tours.py at 390 and 1280 px). Language-independent
 * triggers only; synthetic data.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("pk_activity_done_comment", {
    steps: () => [
        {
            content: "« More » lists « To-dos » with its badge: overdue + today",
            trigger: ".o_pk_list a[data-pk-nav-key=pk_activities] [data-pk-activity-badge]:not([hidden]):contains(2)",
        },
        { content: "Open the to-dos", trigger: ".o_pk_list a[data-pk-nav-key=pk_activities]", run: "click", expectUnloadPage: true },
        { content: "The list opens on « All »", trigger: "[data-pk-tab=all][aria-selected=true]" },
        { content: "Its count", trigger: "[data-pk-activity-tab-count=all]:contains(3)" },
        { content: "Overdue: one", trigger: "[data-pk-activity-tab-count=overdue]:contains(1)" },
        { content: "The « Today » tab", trigger: "a[data-pk-tab=today]", run: "click", expectUnloadPage: true },
        { content: "lists today's to-do only", trigger: ".o_pk_activity_list:not(:has([data-pk-activity-state=overdue]))" },
        {
            content: "Open today's card",
            trigger: ".o_pk_activity[data-pk-activity-state=today] .o_pk_link_row_main",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "The card page shows its details", trigger: ".o_pk_activity_details [data-pk-activity-creator]" },
        { content: "« Done »", trigger: ".o_pk_activity [data-pk-activity-done]", run: "click" },
        {
            content: "Write a comment",
            trigger: "#pk_activity_done_sheet[open] textarea[name=feedback]",
            run: "edit Called them back",
        },
        { content: "Confirm", trigger: "#pk_activity_done_sheet [data-pk-action='activity.done.confirm']", run: "click", expectUnloadPage: true },
        { content: "Back on the list", trigger: "[data-pk-tab=all][aria-selected=true]" },
        { content: "The to-do is gone", trigger: "[data-pk-activity-tab-count=all]:contains(2)" },
        { content: "A toast says so", trigger: ".o_pk_toast:not([hidden]) .o_pk_toast_text" },
    ],
});

tours.add("pk_activity_create", {
    steps: () => [
        { content: "« New to-do »", trigger: "[data-pk-action='activity.new']", run: "click", expectUnloadPage: true },
        { content: "The summary", trigger: "#pk_activity_new_summary", run: "edit Tour new to-do" },
        { content: "A note", trigger: "#pk_activity_new_note", run: "edit Bring the keys" },
        { content: "No assignee choice for a portal user", trigger: "form[data-pk-activity-form=create]:not(:has(select))" },
        { content: "Create", trigger: "[data-pk-action='activity.create']", run: "click", expectUnloadPage: true },
        {
            content: "Its card opens",
            trigger: ".o_pk_activity .o_pk_row_title:contains(Tour new to-do)",
        },
        { content: "with its note", trigger: ".o_pk_activity_note:contains(Bring the keys)" },
    ],
});

tours.add("pk_activity_delete_undo", {
    steps: () => [
        { content: "The pencil", trigger: ".o_pk_activity .o_pk_card_edit", run: "click" },
        { content: "The lazy fields mount", trigger: ".o_pk_activity_edit:not([hidden]) .o_pk_fields_lazy" },
        { content: "The trash", trigger: ".o_pk_activity [data-pk-activity-delete]:not([hidden])", run: "click" },
        {
            content: "Confirm the delete",
            trigger: "#pk_activity_delete_sheet[open] [data-pk-action='activity.delete.confirm']",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "Back on the list, without it", trigger: "[data-pk-activity-tab-count=all]:contains(2)" },
        { content: "« Undo »", trigger: ".o_pk_toast:not([hidden]) [data-pk-toast-action]", run: "click", expectUnloadPage: true },
        { content: "It is back", trigger: "[data-pk-activity-tab-count=all]:contains(3)" },
    ],
});

// Task 5698: « Done » offers « Undo » too; the to-do comes back open.
tours.add("pk_activity_done_undo", {
    steps: () => [
        { content: "« Done »", trigger: ".o_pk_activity [data-pk-activity-done]", run: "click" },
        {
            content: "Confirm",
            trigger: "#pk_activity_done_sheet[open] [data-pk-action='activity.done.confirm']",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "Back on the list, without it", trigger: "[data-pk-activity-tab-count=all]:contains(2)" },
        { content: "« Undo »", trigger: ".o_pk_toast:not([hidden]) [data-pk-toast-action]", run: "click", expectUnloadPage: true },
        { content: "It is back", trigger: "[data-pk-activity-tab-count=all]:contains(3)" },
    ],
});

// Task 5696: the dates in the user's language (run in fr_CA at 390 px):
// the list row, the card's « Créée le », a due date edited in place.
tours.add("pk_activity_locale_dates", {
    steps: () => [
        { content: "The list row's due date", trigger: ".o_pk_activity_list [data-pk-activity-deadline]:contains(4 déc. 2031)" },
        {
            content: "Open the card",
            trigger: ".o_pk_activity:has([data-pk-activity-deadline]:contains(4 déc. 2031)) .o_pk_link_row_main",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "The head's due date", trigger: ".o_pk_activity_head [data-pk-activity-deadline]:contains(4 déc. 2031)" },
        { content: "« Créée le »", trigger: ".o_pk_activity_details [data-pk-activity-created-on]:contains(4 déc. 2026)" },
        { content: "The pencil", trigger: ".o_pk_activity .o_pk_card_edit", run: "click" },
        {
            content: "The due date is a native date input",
            trigger: ".o_pk_activity_edit:not([hidden]) .o_pk_fields_lazy input[type=date]",
            run() {
                // A date picked in the phone's picker: one change event.
                this.anchor.value = "2031-12-05";
                this.anchor.dispatchEvent(new Event("input", { bubbles: true }));
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        {
            content: "Saved",
            trigger: ".o_pk_activity_edit [data-pk-autosave-state=saved]:has(input[type=date])",
        },
        { content: "The pencil's ✓ closes the card", trigger: ".o_pk_activity[data-pk-edit-open] .o_pk_card_edit", run: "click" },
        { content: "The head echoes the new date", trigger: ".o_pk_activity_head [data-pk-activity-deadline]:contains(5 déc. 2031)" },
    ],
});
