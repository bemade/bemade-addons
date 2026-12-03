/*
 * Task 5370 (P4b) — pk_lazy_edit: an edit view's fields kept in an inert
 * <template data-pk-lazy-edit> are mounted on « pk:edit-view-open », once.
 * Task 5654 — a lazy sheet body's islands mount once it is in, its edit card
 * marked to open on load opens, « pk:lazy-loaded » follows the start; a
 * fresh reopen unmounts the old islands first (no leak, no double mount).
 * Synthetic fixtures only.
 */
import { describe, expect, getFixture, mockFetch, test, tick } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-mock";
import { Component, onWillUnmount, xml } from "@odoo/owl";
import { setupInteractionWhiteList, startInteractions } from "@web/../tests/public/helpers";
import { patchTranslations } from "@web/../tests/web_test_helpers";
import { registry } from "@web/core/registry";

import { PkLazyEdit } from "@bemade_portal_kit/js/pk_lazy_edit";
import { openSheet } from "@bemade_portal_kit/js/pk_sheets";
import "@bemade_portal_kit/js/pk_edit_cards";

const KEY = "bemade_portal_kit.pk_lazy_edit";

const HTML = `<div class="o_pk_app" data-pk-app-shell="1">
    <div class="pk_t_card" data-pk-lazy-edit-host="1">
        <template data-pk-lazy-edit="1"><div class="pk_t_fields"><input name="summary"/></div></template>
        <div class="pk_t_edit">edit</div>
    </div></div>`;

describe("pk_lazy_edit", () => {
    test("registered once, under the kit's key", () => {
        const interactions = registry.category("public.interactions");
        expect(interactions.get(KEY)).toBe(PkLazyEdit);
        expect(interactions.contains("bemade_sports_clinic.sc_lazy_edit")).toBe(false);
    });

    test("pk:edit-view-open mounts the fields once", async () => {
        setupInteractionWhiteList(KEY);
        await startInteractions(HTML);
        const host = getFixture().querySelector("[data-pk-lazy-edit-host]");
        const edit = host.querySelector(".pk_t_edit");
        expect(host.querySelector(".pk_t_fields")).toBe(null);
        edit.dispatchEvent(new CustomEvent("pk:edit-view-open", { bubbles: true }));
        expect(host.querySelectorAll(".pk_t_fields")).toHaveLength(1);
        expect(host.querySelector("template")).toBe(null);
        expect(host.dataset.pkLazyMounted).toBe("1");
        edit.dispatchEvent(new CustomEvent("pk:edit-view-open", { bubbles: true }));
        expect(host.querySelectorAll(".pk_t_fields")).toHaveLength(1);
    });

    test("the old sc:edit-view-open does nothing", async () => {
        setupInteractionWhiteList(KEY);
        await startInteractions(HTML);
        const host = getFixture().querySelector("[data-pk-lazy-edit-host]");
        host.querySelector(".pk_t_edit").dispatchEvent(new CustomEvent("sc:edit-view-open", { bubbles: true }));
        expect(host.querySelector(".pk_t_fields")).toBe(null);
        expect(host.querySelector("template")).not.toBe(null);
    });
    test("task 5654: a lazy body's islands mount; a fresh reopen remounts them once", async () => {
        patchTranslations();
        const steps = [];
        class PkTIsland extends Component {
            static template = xml`<input class="pk_t_island" t-att-value="props.value"/>`;
            static props = ["*"];
            setup() {
                steps.push(`mount ${this.props.value}`);
                onWillUnmount(() => steps.push(`unmount ${this.props.value}`));
            }
        }
        registry.category("public_components").add("pk_t_island", PkTIsland, { force: true });
        setupInteractionWhiteList([KEY, "public_components"]);
        await startInteractions(`<div class="o_pk_app" data-pk-app-shell="1">
            <dialog id="pk_t_lazy" class="o_pk_sheet" data-pk-lazy-url="/pk/t/body" data-pk-lazy-fresh="1">
                <div class="o_pk_sheet_body"><p class="o_pk_empty o_pk_lazy_loading">Loading…</p></div>
            </dialog></div>`);
        // After the mock env (its server mocks fetch too).
        let served = 0;
        mockFetch((input) => {
            if (!String(input).includes("/pk/t/body")) {
                // The mock env's own calls (e.g. a messaging service).
                return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: {} }), {
                    status: 200, headers: { "Content-Type": "application/json" },
                });
            }
            served += 1;
            return new Response(`<div data-pk-edit-card="pk_t_card" data-pk-edit-open-on-load="1">
                <div data-pk-edit-view="read">read</div>
                <div data-pk-edit-view="edit" hidden=""><owl-component name="pk_t_island"
                    props='{"value": "v${served}"}'></owl-component></div></div>`, {
                status: 200, headers: { "Content-Type": "text/html" },
            });
        });
        const dialog = getFixture().querySelector("#pk_t_lazy");
        const loaded = [];
        const listener = (ev) => loaded.push(ev.target.querySelectorAll("owl-component").length);
        document.addEventListener("pk:lazy-loaded", listener);
        const settle = async () => {
            for (let i = 0; i < 6; i++) {
                await tick();
            }
            await animationFrame();
        };
        try {
            openSheet("pk_t_lazy");
            await settle();
            expect(steps.splice(0)).toEqual(["mount v1"]);
            expect(dialog.querySelectorAll(".pk_t_island")).toHaveLength(1);
            const card = dialog.querySelector("[data-pk-edit-card]");
            expect(card.dataset.pkEditOpen).toBe("1");
            expect(card.querySelector('[data-pk-edit-view="edit"]').hidden).toBe(false);
            expect(loaded).toEqual([1]);
            dialog.close();
            openSheet("pk_t_lazy");
            await settle();
            expect(steps.splice(0)).toEqual(["unmount v1", "mount v2"]);
            expect(dialog.querySelectorAll(".pk_t_island")).toHaveLength(1);
            expect(dialog.querySelector(".pk_t_island").value).toBe("v2");
            dialog.close();
        } finally {
            document.removeEventListener("pk:lazy-loaded", listener);
        }
    });
});
