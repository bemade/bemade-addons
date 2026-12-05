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

// Task 5691: an actor's files on the card page, at a phone width (390 px,
// French): a picked file posts at once, is listed with its size, downloads,
// is deleted and « Annuler » brings it back.
tours.add("pk_activity_attachments_actor", {
    steps: () => [
        { content: "No file yet", trigger: ".o_pk_activity .o_pk_attachments_empty:contains(Aucun fichier.)" },
        { content: "« Ajouter un fichier » shows", trigger: ".o_pk_attachments_add:contains(Ajouter un fichier):visible" },
        {
            // The input covers the button, transparent (the native picker).
            content: "Pick a file in « Ajouter un fichier »",
            trigger: ".o_pk_attachments_add input[data-pk-attach-input]:not(:visible)",
            run() {
                const transfer = new DataTransfer();
                transfer.items.add(new File(["synthetic tour bytes"], "synthetic-tour.txt", { type: "text/plain" }));
                this.anchor.files = transfer.files;
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
            expectUnloadPage: true,
        },
        { content: "« Fichier joint. »", trigger: ".o_pk_toast:contains(Fichier joint.)" },
        {
            content: "Listed with its size",
            trigger: ".o_pk_attachment_row:contains(synthetic-tour.txt) [data-pk-attachment-size]:contains(20 o)",
        },
        {
            content: "The row downloads the file",
            trigger: ".o_pk_attachment_row:contains(synthetic-tour.txt) a[data-pk-attachment-download][download]",
            async run() {
                const response = await fetch(this.anchor.getAttribute("href"));
                const text = await response.text();
                if (!response.ok || text !== "synthetic tour bytes") {
                    throw new Error(`download failed: ${response.status} ${text}`);
                }
                document.body.setAttribute("data-pk-tour-downloaded", "1");
            },
        },
        { content: "Downloaded", trigger: "body[data-pk-tour-downloaded]" },
        {
            content: "Delete it",
            trigger: ".o_pk_attachment_row:contains(synthetic-tour.txt) [data-pk-attachment-delete]",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "Gone from the list", trigger: ".o_pk_attachments_empty:contains(Aucun fichier.)" },
        {
            content: "« Fichier supprimé. » · Annuler",
            trigger: ".o_pk_toast:contains(Fichier supprimé.) [data-pk-toast-action]:contains(Annuler)",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "Back in the list", trigger: ".o_pk_attachment_row:contains(synthetic-tour.txt)" },
        { content: "« Fichier rétabli. »", trigger: ".o_pk_toast:contains(Fichier rétabli.)" },
    ],
});

// Task 5691: a viewer (may open the card, not act) downloads only.
tours.add("pk_activity_attachments_viewer", {
    steps: () => [
        { content: "The file is listed", trigger: ".o_pk_attachment_row:contains(synthetic-viewer.txt) a[data-pk-attachment-download]" },
        { content: "No upload", trigger: ".o_pk_attachments:not(:has([data-pk-attachment-upload]))" },
        { content: "No trash", trigger: ".o_pk_attachments:not(:has([data-pk-attachment-delete]))" },
    ],
});

// Task 5691, review round 1: the files in the list's quick edit, at a phone
// width (360 px, French): the row's pencil, a picked file posts and the list
// comes back with that row's quick edit open, the file listed and « 📎 1 »;
// the trash removes it (the chip goes), « Annuler » brings it back.
const QUICK = ".o_pk_activity_list .o_pk_activity";
const OPEN_EDIT = `${QUICK}[data-pk-edit-open] .o_pk_activity_edit:not([hidden])`;
tours.add("pk_activity_attachments_quick_edit", {
    steps: () => [
        { content: "No chip yet", trigger: `${QUICK}:not(:has(.o_pk_chip_files))` },
        { content: "The row's pencil", trigger: `${QUICK} .o_pk_card_edit`, run: "click" },
        { content: "The quick edit: no file yet", trigger: `${OPEN_EDIT} .o_pk_attachments_empty:contains(Aucun fichier.)` },
        { content: "« Ajouter un fichier » shows", trigger: `${OPEN_EDIT} .o_pk_attachments_add:contains(Ajouter un fichier):visible` },
        {
            content: "Pick a file in the quick edit's « Ajouter un fichier »",
            trigger: `${OPEN_EDIT} .o_pk_attachments_add input[data-pk-attach-input]:not(:visible)`,
            run() {
                const transfer = new DataTransfer();
                transfer.items.add(new File(["synthetic quick bytes"], "synthetic-quick-tour.txt", { type: "text/plain" }));
                this.anchor.files = transfer.files;
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
            expectUnloadPage: true,
        },
        { content: "« Fichier joint. »", trigger: ".o_pk_toast:contains(Fichier joint.)" },
        { content: "Still on the list", trigger: ".o_pk_activity_list" },
        { content: "The row's chip says 1", trigger: `${QUICK} .o_pk_chip_files[data-pk-activity-files="1"]` },
        { content: "Its quick edit is open again, the file listed", trigger: `${OPEN_EDIT} .o_pk_attachment_row:contains(synthetic-quick-tour.txt)` },
        { content: "Its fields are mounted", trigger: `${OPEN_EDIT} .o_pk_fields_lazy input[type=date]` },
        {
            content: "Delete the file",
            trigger: `${OPEN_EDIT} .o_pk_attachment_row:contains(synthetic-quick-tour.txt) [data-pk-attachment-delete]`,
            run: "click",
            expectUnloadPage: true,
        },
        { content: "Gone from the quick edit", trigger: `${OPEN_EDIT} .o_pk_attachments_empty:contains(Aucun fichier.)` },
        { content: "The chip is gone", trigger: `${QUICK}:not(:has(.o_pk_chip_files))` },
        {
            content: "« Fichier supprimé. » · Annuler",
            trigger: ".o_pk_toast:contains(Fichier supprimé.) [data-pk-toast-action]:contains(Annuler)",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "« Fichier rétabli. »", trigger: ".o_pk_toast:contains(Fichier rétabli.)" },
        { content: "Back in the quick edit", trigger: `${OPEN_EDIT} .o_pk_attachment_row:contains(synthetic-quick-tour.txt)` },
        { content: "The chip says 1 again", trigger: `${QUICK} .o_pk_chip_files[data-pk-activity-files="1"]` },
    ],
});

// Task 5690: « Reporter » (run in fr_CA at 360 px): from a list row
// « Demain », the toast, « Annuler » restores; on the card « Choisir une
// date » with a past date is refused.
tours.add("pk_activity_postpone", {
    steps: () => [
        {
            content: "A list row: « Reporter » next to « Terminé »",
            trigger: ".o_pk_activity_list .o_pk_activity_actions:has([data-pk-activity-done]) [data-pk-activity-postpone]:contains(Reporter)",
            run: "click",
        },
        {
            content: "« Demain »",
            trigger: "#pk_activity_postpone_sheet[open] [data-pk-action='activity.postpone.tomorrow']:contains(Demain)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "« Tâche reportée au … » · Annuler",
            trigger: ".o_pk_toast:not([hidden]):contains(Tâche reportée au) [data-pk-toast-action]:contains(Annuler)",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "« Échéance rétablie. »", trigger: ".o_pk_toast:not([hidden]):contains(Échéance rétablie.)" },
        {
            content: "Open the card",
            trigger: ".o_pk_activity:has(.o_pk_row_title:contains(Synthetic tour postpone)) .o_pk_link_row_main",
            run: "click",
            expectUnloadPage: true,
        },
        { content: "The card page", trigger: ".o_pk_activity_details [data-pk-activity-creator]" },
        { content: "« Reporter »", trigger: ".o_pk_activity [data-pk-activity-postpone]", run: "click" },
        {
            content: "« Choisir une date »: a past date",
            trigger: "#pk_activity_postpone_sheet[open] input[type=date][name=date]",
            run() {
                this.anchor.value = "2020-01-02";
                this.anchor.dispatchEvent(new Event("input", { bubbles: true }));
                this.anchor.dispatchEvent(new Event("change", { bubbles: true }));
            },
        },
        {
            content: "« Reporter »",
            trigger: "#pk_activity_postpone_sheet[open] [data-pk-action='activity.postpone.date']",
            run: "click",
        },
        {
            content: "Refused: the sheet stays open with the error",
            trigger: "#pk_activity_postpone_sheet[open]:contains(ne peut pas être dans le passé)",
        },
    ],
});
