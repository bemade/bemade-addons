/*
 * Task 147 — « Open » / « Close » of a unit on the tutor's progress page.
 *
 * Each button is a plain POST form (form[data-hs-unit-action]): without this
 * script it posts at once. With it, the page asks first, in the kit's own
 * confirmation sheet (pkConfirm, never the browser's confirm()): the question
 * (data-hs-confirm-title), a line under it (-message) and the two answers
 * (-yes / -cancel), all written by the server in the user's language. « Yes »
 * posts the form; « Cancel », Escape or a tap outside keeps the page as it is.
 */
import { pkConfirm } from "@bemade_portal_kit/js/pk_confirm";

const ASKED = "hsConfirmed";

document.addEventListener(
    "submit",
    (ev) => {
        const form = ev.target;
        if (!(form instanceof HTMLFormElement) || !form.matches("form[data-hs-unit-action]")) {
            return;
        }
        if (form.dataset[ASKED]) {
            delete form.dataset[ASKED];
            return; // answered « Yes »: the post goes on
        }
        ev.preventDefault();
        ev.stopImmediatePropagation();
        const data = form.dataset;
        pkConfirm({
            title: data.hsConfirmTitle || "",
            message: data.hsConfirmMessage || "",
            confirm: data.hsConfirmYes || "OK",
            cancel: data.hsConfirmCancel || "Cancel",
        }).then((yes) => {
            if (!yes) {
                return;
            }
            form.dataset[ASKED] = "1";
            if (form.requestSubmit) {
                form.requestSubmit();
            } else {
                form.submit();
            }
        });
    },
    true
);
