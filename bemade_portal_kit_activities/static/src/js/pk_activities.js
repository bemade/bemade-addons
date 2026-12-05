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
