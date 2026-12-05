/*
 * Task 5691 (kit 1.26): the « Add a file » of bemade_portal_kit.pk_attachments.
 *
 * A pick posts the form at once (no second tap). A file over the form's
 * data-pk-attach-max is refused before anything is sent: the error toast
 * (data-pk-attach-too-large) and the picker cleared. While the upload
 * posts, the « Add a file » button gives way to « Uploading… »
 * (data-pk-attach-busy). Without scripts, the <noscript> « Attach » posts.
 */
(function () {
    "use strict";

    function toast(message) {
        document.dispatchEvent(
            new CustomEvent("pk:toast", { detail: { message, tone: "error" } })
        );
    }

    document.addEventListener(
        "change",
        (ev) => {
            const input = ev.target;
            if (!input || !input.matches || !input.matches("input[data-pk-attach-input]")) {
                return;
            }
            const form = input.form;
            const files = Array.from(input.files || []);
            if (!form || !files.length) {
                return;
            }
            const max = parseInt(form.dataset.pkAttachMax || "0", 10);
            if (max && files.some((file) => file.size > max)) {
                toast(form.dataset.pkAttachTooLarge || "");
                input.value = "";
                return;
            }
            const label = form.querySelector("[data-pk-attach-label]");
            const busy = form.querySelector("[data-pk-attach-busy]");
            if (label && busy) {
                label.hidden = true;
                busy.hidden = false;
            }
            form.setAttribute("data-pk-attach-posting", "1");
            form.submit();
        },
        true
    );
})();
