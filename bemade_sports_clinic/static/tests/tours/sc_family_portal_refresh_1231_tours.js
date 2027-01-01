/*
 * Task 1231 (owner UAT 2026-12-22) — the player page's « Portal access »
 * card (and the « Send the form » recipients) follow a contact's
 * relationship save at once, without a reload.
 * Run by tests/test_family_portal_refresh_1231.py (phone 390 px). Synthetic
 * data (« Kid Three »: « CN Mother » and « CN Other »); language-independent
 * triggers.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const PORTAL = '[data-pk-section="player.family_portal"]';
const LINKS = '[data-pk-section="player.consent.links"]';

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

/** Poll ``check`` until true, or fail. */
async function waitFor(check, message, timeout = 8000) {
    const start = Date.now();
    while (!check()) {
        if (Date.now() - start > timeout) {
            throw new Error(`timeout: ${message}`);
        }
        await new Promise((resolve) => setTimeout(resolve, 100));
    }
}

function contactId(name) {
    const card = [...document.querySelectorAll("section.o_sc_contact")].find((el) =>
        el.querySelector(".o_pk_edit_card_title").textContent.includes(name)
    );
    assert(card, `no contact card « ${name} »`);
    return card.dataset.scContactId;
}

function listed(id) {
    return Boolean(document.querySelector(`${PORTAL} [data-sc-family-candidate="contact_${id}"]`));
}

function offered(id) {
    return Boolean(document.querySelector(`${LINKS} option[value="contact_${id}"]`));
}

function setRelationship(id, value) {
    const select = document.querySelector(
        `section.o_sc_contact[data-sc-contact-id="${id}"] .o_pk_autosave[data-pk-autosave-field="contact_type"] select`
    );
    assert(select, "no relationship select");
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
}

function markNoReload() {
    window.__sc1231NoReload = "1";
}

function assertNoReload() {
    assert(window.__sc1231NoReload === "1", "the page reloaded");
}

const saved = (name) =>
    `section.o_sc_contact:contains("${name}") .o_pk_autosave[data-pk-autosave-field="contact_type"][data-pk-autosave-state="saved"]`;

tours.add("sc_1231_family_portal_refresh", {
    steps: () => [
        {
            content: "Info tab: the mother is listed and offered the form; « Other » is not",
            trigger: `${PORTAL} [data-sc-family-candidate^="contact_"]`,
            run() {
                markNoReload();
                const mother = contactId("CN Mother");
                const other = contactId("CN Other");
                assert(listed(mother), "the mother is not listed");
                assert(!listed(other), "an « Other » contact is listed");
                assert(offered(mother), "the mother is not offered the form");
                assert(!offered(other), "an « Other » contact is offered the form");
            },
        },
        {
            content: "Open the mother's contact card",
            trigger: 'section.o_sc_contact:contains("CN Mother") button[data-pk-edit-toggle]',
            run: "click",
        },
        {
            content: "Relationship → « Other »",
            trigger: 'section.o_sc_contact[data-pk-edit-open]:contains("CN Mother") .o_pk_autosave[data-pk-autosave-field="contact_type"] select',
            run() {
                setRelationship(contactId("CN Mother"), "other");
            },
        },
        {
            content: "Saved",
            trigger: saved("CN Mother"),
        },
        {
            content: "The row and the form recipient go at once — no reload",
            trigger: PORTAL,
            async run() {
                const mother = contactId("CN Mother");
                await waitFor(() => !listed(mother), "the « Other » row stays in « Portal access »");
                await waitFor(() => !offered(mother), "the « Other » contact stays a form recipient");
                assertNoReload();
            },
        },
        {
            content: "Relationship → « Mother » again",
            trigger: 'section.o_sc_contact[data-pk-edit-open]:contains("CN Mother") .o_pk_autosave[data-pk-autosave-field="contact_type"] select',
            run() {
                setRelationship(contactId("CN Mother"), "mother");
            },
        },
        {
            content: "The row and the recipient come back — no reload",
            trigger: PORTAL,
            async run() {
                const mother = contactId("CN Mother");
                await waitFor(() => listed(mother), "the mother row does not come back");
                await waitFor(() => offered(mother), "the mother is not offered the form again");
                assertNoReload();
            },
        },
        {
            content: "Close the mother's card",
            trigger: 'section.o_sc_contact[data-pk-edit-open]:contains("CN Mother") button[data-pk-edit-toggle-done]',
            run: "click",
        },
        {
            content: "Open the « Other » contact's card",
            trigger: 'section.o_sc_contact:not([data-pk-edit-open]):contains("CN Other") button[data-pk-edit-toggle]',
            run: "click",
        },
        {
            content: "Relationship → « Legal guardian »",
            trigger: 'section.o_sc_contact[data-pk-edit-open]:contains("CN Other") .o_pk_autosave[data-pk-autosave-field="contact_type"] select',
            run() {
                setRelationship(contactId("CN Other"), "guardian");
            },
        },
        {
            content: "Saved",
            trigger: saved("CN Other"),
        },
        {
            content: "The guardian appears in « Portal access » and as a form recipient — no reload",
            trigger: PORTAL,
            async run() {
                const guardian = contactId("CN Other");
                await waitFor(() => listed(guardian), "the guardian row does not appear");
                await waitFor(() => offered(guardian), "the guardian is not offered the form");
                assertNoReload();
            },
        },
    ],
});
