/*
 * Task 1539 (epic #1535) — the advisory « not on this team's staff »
 * warning (task 1402) of an assignee <select data-sc-assignee-select>: shown
 * for the ids listed in its data-sc-no-access attribute. Task 1804: the
 * select is the kit's create form's (bemade_portal_kit_activities); the
 * row-action sheet filler is gone (the kit's cards point their own sheets).
 * Inert outside .o_pk_app.
 */
function inShell(el) {
    return Boolean(el && el.closest && el.closest(".o_pk_app"));
}

function refreshAssigneeWarning(select) {
    const form = select.closest("form") || document;
    const warning = form.querySelector("[data-sc-assignee-warning]");
    if (!warning) {
        return;
    }
    const noAccess = (select.dataset.scNoAccess || "").split(/\s+/).filter(Boolean);
    warning.hidden = !noAccess.includes(select.value);
}

document.addEventListener("change", (ev) => {
    const select = ev.target;
    if (select instanceof HTMLSelectElement && select.dataset.scAssigneeSelect && inShell(select)) {
        refreshAssigneeWarning(select);
    }
});

function init() {
    for (const select of document.querySelectorAll(".o_pk_app select[data-sc-assignee-select]")) {
        refreshAssigneeWarning(select);
    }
}
if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
} else {
    init();
}
