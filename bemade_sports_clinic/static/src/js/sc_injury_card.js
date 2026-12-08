/*
 * Task 1616 — the injury card as the injury's page (inert outside .o_pk_app):
 *
 * - (task 1676: the bottom « Done » is gone — each edit group closes with
 *   its pencil's ✓ or its own « Done »);
 * - task 1736 (owner 2026-11-01): the head is the card's top bar and
 *   ONLY its chevron ([data-sc-injury-toggle]) folds / unfolds the card —
 *   a tap anywhere else on the header does nothing (its buttons, links and
 *   pills keep their own action); the chevron's aria-expanded follows;
 *   task 1798: a <div> card + a button chevron (no <details>/<summary>);
 * - form[data-sc-doc-upload] (the document picker — the injury card's
 *   « Add documents » sheet AND the player Documents tab, one template:
 *   bemade_sports_clinic.sc_document_upload_form): several files at once —
 *   the chosen files are listed with their size and a « × » each; choosing /
 *   dropping again ADDS to the list (review fixes 2026-10-18; duplicates
 *   ignored), a file over the limit (data-sc-max-bytes) is flagged and
 *   blocks the upload (the server refuses it too: all or nothing); on a
 *   laptop the drop zone ([data-sc-dropzone]) takes dropped files. Review
 *   fixes 2026-10-18 b: each file's row has its own name / category /
 *   description (a clone of [data-sc-file-proto]), pre-filled from the
 *   shared « Category » / « Description » when the file is added; the rows
 *   post as parallel lists (doc_file / doc_name / doc_category /
 *   doc_description) in the input's file order. Round 2 (1018c): the
 *   shared fields ([data-sc-doc-shared-group]) show only while no file is
 *   listed; hidden from the first row on, shown again when it is emptied.
 *   Task 1644: in a sheet (the player tab too) the head and the actions
 *   stay pinned, the files scroll between; Upload turns « Uploading… »
 *   (disabled, no second submit) from the submit until the page changes.
 */
import { _t } from "@web/core/l10n/translation";
// Task 1798: the kit's row-expand handler (the chevron) is in place first.
import "@bemade_portal_kit/js/pk_sheets";

function inShell(node) {
    return Boolean(node && node.closest && node.closest(".o_pk_app"));
}

// --------------------------------------- chevron-only fold (task 1736)
// Task 1798 (a11y): the card is a <div class="o_sc_injury_item">, not a
// <details> — its head holds buttons, links and the status pill, which a
// <summary> may not contain (axe « nested-interactive »). The chevron
// ([data-sc-injury-toggle], a <button>) is the only disclosure control: it
// carries the kit's data-pk-row-expand="<body id>", so the kit shows / hides
// the body, keeps its aria-expanded and fetches a lazy body (the home's
// « Injuries to verify », task 1806) — with its finger-down prefetch. The
// open state is data-sc-open on the card (CSS, tours), kept here. Enter /
// Space on the chevron toggle natively (a button); a tap elsewhere on the
// head does nothing but its own control's action.
const CARD = ".o_sc_injury_item";

function cardParts(card) {
    const chevron = card.querySelector(":scope > .o_sc_injury_head [data-sc-injury-toggle]");
    const body = chevron && document.getElementById(chevron.getAttribute("aria-controls"));
    return { chevron, body };
}

export function isCardOpen(card) {
    return card.hasAttribute("data-sc-open");
}

function syncCard(card) {
    const { chevron, body } = cardParts(card);
    if (!body) {
        return;
    }
    card.toggleAttribute("data-sc-open", !body.hidden);
    chevron.setAttribute("aria-expanded", body.hidden ? "false" : "true");
}

/** Unfold (or fold) ``card`` through its chevron — the one path: the kit's
 * row-expand handler shows the body and fetches a lazy one. */
export function setCardOpen(card, open) {
    const { chevron, body } = cardParts(card);
    if (!body || body.hidden === !open) {
        return;
    }
    chevron.click();
}

// Capture phase: the card's marker follows the chevron before the kit's
// (bubbling) handler flips the body — same rule: open = the body was hidden.
document.addEventListener(
    "click",
    (ev) => {
        const chevron = ev.target.closest && ev.target.closest(`${CARD} > .o_sc_injury_head [data-sc-injury-toggle]`);
        if (!chevron || !inShell(chevron)) {
            return;
        }
        const card = chevron.closest(CARD);
        const body = document.getElementById(chevron.getAttribute("aria-controls"));
        if (body) {
            card.toggleAttribute("data-sc-open", body.hidden);
        }
    },
    true
);

// A refreshed page part (fragments) never changes a card's fold; re-sync.
document.addEventListener("pk:fragments", () => {
    for (const card of document.querySelectorAll(`.o_pk_app ${CARD}`)) {
        syncCard(card);
    }
});

// Task 1806: a card whose body comes on first unfold (the home's
// « Injuries to verify », its body [data-pk-lazy-url]): its top-bar pencil
// names a group of the body (data-pk-edit-for) that is not there yet — the
// tap unfolds the card and opens that group once the body is in.
// Any other head control of a folded card that needs the body (the pencil,
// the trash's confirmation sheet, which lives in the body) unfolds it first.
document.addEventListener(
    "click",
    (ev) => {
        const control =
            ev.target.closest &&
            ev.target.closest(`${CARD} > .o_sc_injury_head [data-pk-edit-toggle], ${CARD} > .o_sc_injury_head [data-pk-sheet-open]`);
        const card = control && control.closest(CARD);
        if (!card || !inShell(card)) {
            return;
        }
        const { body } = cardParts(card);
        const lazy = body && body.dataset.pkLazyUrl && body.dataset.pkLoaded !== "1";
        if (lazy && control.matches("[data-pk-edit-toggle][data-pk-edit-for]")) {
            ev.preventDefault();
            ev.stopPropagation();
            const key = control.dataset.pkEditFor;
            body.addEventListener(
                "pk:lazy-loaded",
                () => {
                    const group = body.querySelector(`[data-pk-edit-card="${CSS.escape(key)}"]`);
                    if (group && !group.dataset.pkEditOpen) {
                        group.dispatchEvent(new CustomEvent("pk:edit-open", { bubbles: true }));
                    }
                },
                { once: true }
            );
            setCardOpen(card, true);
            return;
        }
        // A pencil that closes its group (✓) never needs the body unfolded.
        if (!isCardOpen(card) && !control.matches("[data-pk-edit-toggle-done]")) {
            setCardOpen(card, true);
        }
    },
    true
);

// A group of a folded card asked to open (a restored draft, the lazy
// pencil above): unfold the card.
document.addEventListener("pk:edit-open", (ev) => {
    const card = ev.target.closest && ev.target.closest(CARD);
    if (card && inShell(card) && !isCardOpen(card)) {
        setCardOpen(card, true);
    }
});

// Deep link #injury-<id> (#clinic-injury-<id>): unfold that card and bring it
// into view, on load and when the hash changes (the kit's own hash opener
// only knows <details>).
function openHashedCard() {
    const id = (window.location.hash || "").slice(1);
    const card = id && /^[\w-]+$/.test(id) && document.getElementById(id);
    if (!card || !card.matches(CARD) || !inShell(card)) {
        return;
    }
    setCardOpen(card, true);
    card.scrollIntoView({ block: "start" });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", openHashedCard);
} else {
    openHashedCard();
}
window.addEventListener("hashchange", openHashedCard);

// ------------------------------------- status-only fields (review 2026-10-18)
// « Date prévue de résolution » until the injury is resolved, « Date de
// résolution » once it is: a status save (the stage island, its undo, the
// quick « Résoudre ») flips their holders ([data-sc-stage-of]) in place.
document.addEventListener("pk:saved", (ev) => {
    const detail = ev.detail || {};
    if (detail.model !== "sports.patient.injury" || detail.field !== "stage" || !detail.result) {
        return;
    }
    const result = detail.result;
    const stage = result.also && result.also.stage ? result.also.stage.value : result.value;
    if (!stage) {
        return;
    }
    for (const holder of document.querySelectorAll(`.o_pk_app [data-sc-stage-of="${detail.recordId}"]`)) {
        const show = holder.dataset.scStageShow;
        const hide = holder.dataset.scStageHide;
        holder.hidden = show ? stage !== show : hide ? stage === hide : holder.hidden;
    }
});

// ------------------------------------------------------ « Add documents »
function formatSize(bytes) {
    if (bytes >= 1024 * 1024) {
        return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    }
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

// Review fixes 2026-10-18 (#1616): choosing files again (or dropping more)
// ADDS them to the selection instead of replacing it. The form keeps its own
// list (source of truth) and rebuilds the input's FileList from it
// (DataTransfer), so « Upload » posts every chosen file in one request, as
// before. The same file twice (name + size + last modified) is ignored; each
// row has a « × » to drop that file.
const selections = new WeakMap();
// Review fixes 2026-10-18 b: each chosen file's own values (File → values).
const fileValues = new WeakMap();

function fileKey(file) {
    return `${file.name}\u0000${file.size}\u0000${file.lastModified}`;
}

function selection(form) {
    if (!selections.has(form)) {
        selections.set(form, []);
    }
    return selections.get(form);
}

/** Write the form's list back into its file input (when the browser can). */
function syncInput(form) {
    const input = form.querySelector('input[type="file"]');
    if (!input || typeof DataTransfer === "undefined") {
        return;
    }
    try {
        const transfer = new DataTransfer();
        for (const file of selection(form)) {
            transfer.items.add(file);
        }
        input.files = transfer.files;
    } catch {
        // No constructible DataTransfer: the input keeps the last choice.
    }
}

/** The shared « Category » / « Description » values right now. */
function sharedValues(form) {
    const category = form.querySelector('[data-sc-doc-shared="category"]');
    const description = form.querySelector('[data-sc-doc-shared="description"]');
    return {
        category: category ? category.value : "",
        description: description ? description.value : "",
    };
}

/** Add ``files`` to the form's selection (duplicates ignored). */
export function addFiles(form, files) {
    const list = selection(form);
    const known = new Set(list.map(fileKey));
    const shared = sharedValues(form);
    for (const file of files) {
        const key = fileKey(file);
        if (!known.has(key)) {
            known.add(key);
            list.push(file);
            // Pre-filled once, when the file is added: a later change of
            // the shared fields never rewrites a row.
            fileValues.set(file, { name: file.name, ...shared });
        }
    }
    syncInput(form);
    return checkFiles(form);
}

function removeFile(form, index) {
    selection(form).splice(index, 1);
    syncInput(form);
    checkFiles(form);
}

/** List the chosen files; true when every one fits under the limit. */
function checkFiles(form) {
    const input = form.querySelector('input[type="file"]');
    const list = form.querySelector("[data-sc-file-list]");
    const error = form.querySelector("[data-sc-file-error]");
    const max = parseInt(form.dataset.scMaxBytes || "0", 10);
    const files = selections.has(form) ? selection(form) : [...(input?.files || [])];
    let ok = true;
    if (list) {
        list.replaceChildren(
            ...files.map((file, index) => {
                const item = document.createElement("li");
                const tooLarge = max && file.size > max;
                ok = ok && !tooLarge;
                item.className = tooLarge ? "o_pk_file o_pk_file_too_large" : "o_pk_file";
                item.dataset.scFileTooLarge = tooLarge ? "1" : "0";
                item.dataset.scFileIndex = String(index);
                const name = document.createElement("span");
                name.className = "o_pk_file_name";
                name.textContent = file.name;
                const size = document.createElement("span");
                size.className = "o_pk_file_size";
                size.textContent = tooLarge
                    ? _t("%(size)s — over 10 MB", { size: formatSize(file.size) })
                    : formatSize(file.size);
                const remove = document.createElement("button");
                remove.type = "button";
                remove.className = "o_pk_file_remove";
                remove.dataset.scFileRemove = String(index);
                const label = _t("Remove %(file)s", { file: file.name });
                remove.setAttribute("aria-label", label);
                remove.title = label;
                remove.textContent = "×";
                const head = document.createElement("div");
                head.className = "o_pk_file_head";
                head.append(name, size, remove);
                item.append(head);
                const row = fileRow(form, file);
                if (row) {
                    item.append(row);
                }
                return item;
            })
        );
        list.hidden = !files.length;
    } else {
        ok = !files.some((file) => max && file.size > max);
    }
    if (error) {
        error.hidden = ok;
    }
    // Review fixes 2026-10-18 (1018c): the shared « Category » /
    // « Description » only while the list is empty (they pre-fill each file
    // added); once a file is listed each row carries its own values.
    const shared = form.querySelector("[data-sc-doc-shared-group]");
    if (shared) {
        // Owner 2026-10-18: never shown (hidden defaults only).
        shared.hidden = true;
    }
    const text = form.querySelector(".o_pk_dropzone_text");
    if (text) {
        text.dataset.scOriginal = text.dataset.scOriginal || text.textContent;
        text.textContent = files.length
            ? _t("%(count)s file(s) chosen", { count: files.length })
            : text.dataset.scOriginal;
    }
    return ok;
}

/** A file's own fields (a clone of the form's row prototype). */
function fileRow(form, file) {
    const proto = form.querySelector("[data-sc-file-proto]");
    if (!proto) {
        return null;
    }
    if (!fileValues.has(file)) {
        fileValues.set(file, { name: file.name, ...sharedValues(form) });
    }
    const values = fileValues.get(file);
    const row = proto.cloneNode(true);
    row.hidden = false;
    delete row.dataset.scFileProto;
    row.dataset.scFileRow = "1";
    for (const field of row.querySelectorAll("[name]")) {
        field.disabled = false;
    }
    row.querySelector('[name="doc_file"]').value = file.name;
    const bind = (name, key) => {
        const field = row.querySelector(`[name="${name}"]`);
        if (!field) {
            return;
        }
        if (field.tagName === "SELECT" && ![...field.options].some((o) => o.value === values[key])) {
            values[key] = field.value;
        }
        field.value = values[key] || "";
        field.addEventListener("input", () => {
            values[key] = field.value;
        });
        field.addEventListener("change", () => {
            values[key] = field.value;
        });
    };
    bind("doc_name", "name");
    bind("doc_category", "category");
    bind("doc_description", "description");
    return row;
}

function uploadForm(node) {
    const form = node && node.closest && node.closest("form[data-sc-doc-upload]");
    return form && inShell(form) ? form : null;
}

document.addEventListener("change", (ev) => {
    const form = uploadForm(ev.target);
    if (form && ev.target.matches('input[type="file"]')) {
        addFiles(form, [...(ev.target.files || [])]);
    }
});

document.addEventListener("click", (ev) => {
    const remove = ev.target.closest && ev.target.closest("[data-sc-file-remove]");
    const form = remove && uploadForm(remove);
    if (!form) {
        return;
    }
    ev.preventDefault();
    removeFile(form, parseInt(remove.dataset.scFileRemove, 10));
});

// A sheet reopened after « Cancel » / a reset form starts empty again.
document.addEventListener("reset", (ev) => {
    const form = uploadForm(ev.target);
    if (form) {
        selections.delete(form);
        setTimeout(() => checkFiles(form), 0);
    }
});

document.addEventListener(
    "submit",
    (ev) => {
        const form = uploadForm(ev.target);
        if (form && !checkFiles(form)) {
            ev.preventDefault();
            ev.stopPropagation();
        }
    },
    true
);

// Task 1644: « Uploading… » — the files go as a plain form POST (the page
// navigates when they are stored): from the submit on, the button says so,
// Upload and Cancel are disabled and a second submit is refused. A page
// shown again from the back / forward cache starts idle again.
export function setUploadBusy(form, busy) {
    const submit = form.querySelector("[data-sc-doc-submit]");
    const cancel = form.querySelector("[data-pk-sheet-close]");
    if (busy) {
        form.dataset.scBusy = "1";
        form.setAttribute("aria-busy", "true");
    } else {
        delete form.dataset.scBusy;
        form.removeAttribute("aria-busy");
    }
    for (const button of [submit, cancel]) {
        if (button) {
            button.disabled = busy;
        }
    }
    if (submit) {
        const idle = submit.querySelector(".o_pk_btn_idle");
        const label = submit.querySelector(".o_pk_btn_busy");
        if (idle && label) {
            idle.hidden = busy;
            label.hidden = !busy;
        }
    }
}

document.addEventListener("submit", (ev) => {
    const form = uploadForm(ev.target);
    if (!form || ev.defaultPrevented) {
        return;
    }
    if (form.dataset.scBusy) {
        ev.preventDefault(); // already sending
        return;
    }
    // The buttons carry no name: disabling them leaves the POST unchanged.
    setUploadBusy(form, true);
});

window.addEventListener("pageshow", () => {
    for (const form of document.querySelectorAll("form[data-sc-doc-upload][data-sc-busy]")) {
        setUploadBusy(form, false);
    }
});

// Escape does not drop a busy upload's sheet either.
document.addEventListener(
    "cancel",
    (ev) => {
        if (ev.target instanceof HTMLDialogElement && ev.target.querySelector("form[data-sc-doc-upload][data-sc-busy]")) {
            ev.preventDefault();
        }
    },
    true
);

// The sheet's close button (×) of a busy upload is held too.
document.addEventListener(
    "click",
    (ev) => {
        const close = ev.target.closest && ev.target.closest("dialog [data-pk-sheet-close]");
        const form = close && close.closest("dialog").querySelector("form[data-sc-doc-upload][data-sc-busy]");
        if (form) {
            ev.preventDefault();
            ev.stopPropagation();
        }
    },
    true
);

// Drop zone (laptop): dropped files become the input's files.
for (const type of ["dragenter", "dragover"]) {
    document.addEventListener(type, (ev) => {
        const zone = ev.target.closest && ev.target.closest("[data-sc-dropzone]");
        if (zone && inShell(zone)) {
            ev.preventDefault();
            zone.classList.add("o_pk_dropzone_over");
        }
    });
}
document.addEventListener("dragleave", (ev) => {
    const zone = ev.target.closest && ev.target.closest("[data-sc-dropzone]");
    if (zone && !zone.contains(ev.relatedTarget)) {
        zone.classList.remove("o_pk_dropzone_over");
    }
});
document.addEventListener("drop", (ev) => {
    const zone = ev.target.closest && ev.target.closest("[data-sc-dropzone]");
    if (!zone || !inShell(zone)) {
        return;
    }
    ev.preventDefault();
    zone.classList.remove("o_pk_dropzone_over");
    const form = uploadForm(zone);
    if (form && ev.dataTransfer && ev.dataTransfer.files.length) {
        // Review fixes 2026-10-18: dropped files are ADDED to the selection.
        addFiles(form, [...ev.dataTransfer.files]);
    }
});
