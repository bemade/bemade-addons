/*
 * Task 5588 — pk_activities: the « Done » / « Delete » sheets post for the
 * card that opened them. Synthetic fixtures only.
 */
import { describe, expect, getFixture, test } from "@odoo/hoot";
import { click } from "@odoo/hoot-dom";

import { pointActivityForm } from "@bemade_portal_kit_activities/js/pk_activities";

function mount(html) {
    getFixture().innerHTML = `<div class="o_pk_app" data-pk-app-shell="1">${html}</div>`;
    return getFixture().querySelector(".o_pk_app");
}

const SHEETS = `
    <button type="button" data-pk-activity-done="7">Done 7</button>
    <button type="button" data-pk-activity-done="9"><span class="inner">Done 9</span></button>
    <button type="button" data-pk-activity-delete="9">Delete 9</button>
    <button type="button" data-pk-activity-postpone="11">Postpone 11</button>
    <form data-pk-activity-form="done" action="/my/app/activities"><textarea name="feedback"></textarea></form>
    <form data-pk-activity-form="delete" action="/my/app/activities"></form>
    <form data-pk-activity-form="postpone" action="/my/app/activities"><input type="date" name="date"/></form>`;

describe("pk_activities", () => {
    test("« Done » points the done form at its to-do and clears the comment", async () => {
        const root = mount(SHEETS);
        const form = root.querySelector('[data-pk-activity-form="done"]');
        await click(root.querySelector('[data-pk-activity-done="7"]'));
        expect(form.getAttribute("action")).toBe("/my/app/activities/7/done");
        form.querySelector("textarea").value = "A comment";
        await click(root.querySelector(".inner"));
        expect(form.getAttribute("action")).toBe("/my/app/activities/9/done");
        expect(form.querySelector("textarea").value).toBe("");
    });

    test("« Delete » points the delete form, not the done one", async () => {
        const root = mount(SHEETS);
        await click(root.querySelector('[data-pk-activity-delete="9"]'));
        expect(root.querySelector('[data-pk-activity-form="delete"]').getAttribute("action")).toBe(
            "/my/app/activities/9/delete"
        );
        expect(root.querySelector('[data-pk-activity-form="done"]').getAttribute("action")).toBe(
            "/my/app/activities"
        );
    });

    test("« Postpone » points the postpone form at its to-do and clears the date (task 5690)", async () => {
        const root = mount(SHEETS);
        const form = root.querySelector('[data-pk-activity-form="postpone"]');
        form.querySelector("input").value = "2031-12-05";
        await click(root.querySelector('[data-pk-activity-postpone="11"]'));
        expect(form.getAttribute("action")).toBe("/my/app/activities/11/postpone");
        expect(form.querySelector("input").value).toBe("");
        expect(root.querySelector('[data-pk-activity-form="done"]').getAttribute("action")).toBe(
            "/my/app/activities"
        );
    });

    test("a malformed id or a missing form changes nothing", () => {
        const root = mount(SHEETS);
        expect(pointActivityForm(root, "done", "7/../../x")).toBe(null);
        expect(root.querySelector('[data-pk-activity-form="done"]').getAttribute("action")).toBe(
            "/my/app/activities"
        );
        expect(pointActivityForm(root, "other", "3")).toBe(null);
    });

    test("inert outside the app shell", async () => {
        getFixture().innerHTML = `<div class="outside">${SHEETS}</div>`;
        const outside = getFixture().querySelector(".outside");
        await click(outside.querySelector('[data-pk-activity-done="7"]'));
        expect(outside.querySelector('[data-pk-activity-form="done"]').getAttribute("action")).toBe(
            "/my/app/activities"
        );
    });
});
