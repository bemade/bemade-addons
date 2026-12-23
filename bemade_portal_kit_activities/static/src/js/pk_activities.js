/*
 * Task 5588 — the to-dos' sheets. A page has ONE « Done » sheet and ONE
 * « Delete » sheet (bemade_portal_kit_activities.pk_activity_sheets); the
 * card button that opens one names its to-do:
 *
 *   [data-pk-activity-done="<id>"]    → form[data-pk-activity-form="done"]
 *                                        posts to /my/app/activities/<id>/done,
 *                                        its comment cleared;
 *   [data-pk-activity-delete="<id>"]  → form[data-pk-activity-form="delete"]
 *                                        posts to /my/app/activities/<id>/delete;
 *   [data-pk-activity-postpone="<id>"] → form[data-pk-activity-form="postpone"]
 *                                        posts to /my/app/activities/<id>/postpone,
 *                                        its date cleared (task 5690).
 *
 * The click runs in the capture phase, before the kit's sheet opener
 * (pk_sheets), so the form is ready when the sheet shows. Inert outside
 * .o_pk_app.
 *
 * Task 1874: the list's five tabs scroll sideways on a phone (the kit's
 * .o_pk_page_tabs_scroll); on load the selected one (« Completed », the
 * last) is scrolled into view, so the current tab always shows.
 */

const KINDS = {
    done: { attr: "pkActivityDone", selector: "[data-pk-activity-done]" },
    delete: { attr: "pkActivityDelete", selector: "[data-pk-activity-delete]" },
    postpone: { attr: "pkActivityPostpone", selector: "[data-pk-activity-postpone]" },
};

/** Point the ``kind`` form of ``root`` at to-do ``id``; the form or null. */
export function pointActivityForm(root, kind, id) {
    const form = root.querySelector(`form[data-pk-activity-form="${kind}"]`);
    if (!form || !/^\d+$/.test(String(id))) {
        return null;
    }
    form.setAttribute("action", `/my/app/activities/${id}/${kind}`);
    form.dataset.pkActivityId = String(id);
    for (const field of form.querySelectorAll("textarea, input[type=date]")) {
        field.value = "";
    }
    return form;
}

export function onActivityClick(ev) {
    const root = ev.target.closest && ev.target.closest(".o_pk_app");
    if (!root) {
        return;
    }
    for (const [kind, spec] of Object.entries(KINDS)) {
        const opener = ev.target.closest(spec.selector);
        if (opener && root.contains(opener)) {
            pointActivityForm(root, kind, opener.dataset[spec.attr]);
            return;
        }
    }
}

document.addEventListener("click", onActivityClick, true);

/** Scroll the list's selected tab into view inside its tab bar (task 1874). */
export function revealSelectedTab(root) {
    const nav = root && root.querySelector('[data-pk-section="activities.tabs"]');
    const tab = nav && nav.querySelector('a[aria-selected="true"]');
    if (!tab) {
        return;
    }
    const navBox = nav.getBoundingClientRect();
    const tabBox = tab.getBoundingClientRect();
    if (tabBox.right > navBox.right) {
        nav.scrollLeft += tabBox.right - navBox.right;
    } else if (tabBox.left < navBox.left) {
        nav.scrollLeft -= navBox.left - tabBox.left;
    }
}

function bootActivityTabs() {
    revealSelectedTab(document.querySelector(".o_pk_app"));
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootActivityTabs);
} else {
    bootActivityTabs();
}
