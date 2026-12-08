/*
 * Task 5734 — « My account » in French on a phone, in a real browser
 * (tests/test_pk_account_provinces.py): the region line and the province
 * list read the French names; after a change of country away from Canada
 * and back (while the first save is still in flight), the list reloaded
 * from the core /my/address/country_info is French again. Synthetic values
 * only.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

const CARD = 'section[data-pk-edit-card="account-address"]';
const STATES = "select#o_state_id";

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function stateLabels() {
    return [...document.querySelectorAll(`${STATES} option`)]
        .filter((option) => option.value)
        .map((option) => option.textContent.trim());
}

/** Hold the account saves a while: the country goes back to Canada while
 * the United States save is still in flight (no save then, the list must
 * reload all the same). */
function slowSaves() {
    const fetch = window.fetch;
    window.fetch = async function (input, init) {
        if (String(input && input.url ? input.url : input).includes("/my/address/submit")) {
            await new Promise((resolve) => setTimeout(resolve, 1500));
        }
        return fetch.call(this, input, init);
    };
}

function pickCountry(code) {
    const select = document.querySelector("select#o_country_id");
    const option = [...select.options].find((o) => o.getAttribute("code") === code);
    assert(option, `no country ${code}`);
    select.value = option.value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
}

tours.add("pk_account_provinces_5734", {
    steps: () => [
        {
            content: "The region line is in French",
            trigger: `${CARD} .o_pk_account_address_lines span:contains(Nouveau-Brunswick, Canada)`,
        },
        {
            content: "Open the address card",
            trigger: `${CARD} [data-pk-edit-toggle]`,
            run: "click",
        },
        {
            content: "The province list is in French, the user's province selected",
            trigger: `${STATES}:has(option:contains(Île-du-Prince-Édouard))`,
            run() {
                const labels = stateLabels();
                assert(labels.includes("Nouveau-Brunswick"), `labels: ${labels}`);
                assert(labels.includes("Terre-Neuve-et-Labrador"), `labels: ${labels}`);
                assert(!labels.includes("New Brunswick"), `labels: ${labels}`);
                const select = document.querySelector(STATES);
                assert(
                    select.selectedOptions[0].textContent.trim() === "Nouveau-Brunswick",
                    "selected"
                );
                slowSaves();
                pickCountry("US");
            },
        },
        {
            content: "The list is reloaded for the United States",
            trigger: `${STATES}:has(option:contains(California))`,
            run() {
                assert(
                    !stateLabels().includes("Nouveau-Brunswick"),
                    "Canada's list still shown"
                );
                pickCountry("CA");
            },
        },
        {
            content: "Back to Canada: the reloaded list is French",
            trigger: `${STATES}:has(option:contains(Nouveau-Brunswick))`,
            run() {
                const labels = stateLabels();
                assert(labels.includes("Île-du-Prince-Édouard"), `labels: ${labels}`);
                assert(labels.includes("Colombie-Britannique"), `labels: ${labels}`);
                assert(!labels.includes("New Brunswick"), `labels: ${labels}`);
                assert(!labels.includes("California"), `labels: ${labels}`);
            },
        },
    ],
});
