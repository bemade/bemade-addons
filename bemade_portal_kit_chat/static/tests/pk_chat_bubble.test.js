/*
 * Task 5583 — the bubble's « New conversation » shows only when the list
 * says the user has someone to write to (``can_start``); otherwise it stays
 * hidden and an open picker closes. Synthetic fixtures only (a fake API).
 */
import { advanceTime, beforeEach, describe, expect, getFixture, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { patchTranslations } from "@web/../tests/web_test_helpers";

import { PkChatBubble } from "@bemade_portal_kit_chat/js/pk_chat_bubble";

/** The bubble's menu parts, as the template renders them (button hidden). */
function fakeBubble(canStart) {
    const fixture = getFixture();
    fixture.innerHTML = `
        <div data-pk-chat-bubble="1">
            <button type="button" data-pk-chat-new="1" hidden="hidden">New conversation</button>
            <div data-pk-chat-picker="1" hidden="hidden"></div>
            <div data-pk-chat-list="1"></div>
        </div>`;
    const bubble = Object.create(PkChatBubble.prototype);
    Object.assign(bubble, {
        el: fixture.querySelector("[data-pk-chat-bubble]"),
        newBtn: fixture.querySelector("[data-pk-chat-new]"),
        pickerHost: fixture.querySelector("[data-pk-chat-picker]"),
        list: fixture.querySelector("[data-pk-chat-list]"),
        texts: { noConversations: "Nothing", closedSection: "Ended" },
        api: { conversations: async () => ({ conversations: [], can_start: canStart }) },
    });
    return bubble;
}

describe("pk_chat_bubble", () => {
    test("« New conversation » stays hidden without anybody to write to", async () => {
        const bubble = fakeBubble(false);
        await bubble.loadConversations();
        expect(bubble.newBtn.hidden).toBe(true);
    });

    test("« New conversation » shows when the user has a contact", async () => {
        const bubble = fakeBubble(true);
        await bubble.loadConversations();
        expect(bubble.newBtn.hidden).toBe(false);
    });

    test("an open picker closes when the user no longer may start", async () => {
        const bubble = fakeBubble(false);
        bubble.newBtn.hidden = false;
        bubble.pickerHost.hidden = false;
        bubble.pickerHost.innerHTML = "<select></select>";
        await bubble.loadConversations();
        expect(bubble.newBtn.hidden).toBe(true);
        expect(bubble.pickerHost.hidden).toBe(true);
        expect(bubble.pickerHost.innerHTML).toBe("");
    });
});

/*
 * Task 5606 — a new conversation reaches an open page: the bus re-subscribes
 * (``forceUpdateChannels``) when the user joins one (``discuss.channel/joined``,
 * or Discuss's ``mail.record/insert`` of a new chat) and after a start;
 * the picker searches every contact on the server (debounced, only the
 * latest answer applied) and hints when more contacts exist.
 */
function fakeBus() {
    const handlers = {};
    return {
        forced: 0,
        handlers,
        subscribe(type, fn) {
            (handlers[type] ||= []).push(fn);
        },
        unsubscribe(type, fn) {
            handlers[type] = (handlers[type] || []).filter((h) => h !== fn);
        },
        emit(type, payload) {
            for (const fn of handlers[type] || []) {
                fn(payload);
            }
        },
        forceUpdateChannels() {
            this.forced++;
        },
        start() {},
    };
}

function liveBubble({ menuOpen = false, contacts } = {}) {
    const fixture = getFixture();
    fixture.innerHTML = `
        <div class="o_pk_app">
            <div data-pk-chat-bubble="1" data-pk-chat-more-hint="More contacts exist: refine your search.">
                <span data-pk-chat-badge="1" hidden="hidden"></span>
                <div data-pk-chat-menu="1" ${menuOpen ? "" : 'hidden="hidden"'}>
                    <button type="button" data-pk-chat-new="1" hidden="hidden">New conversation</button>
                    <div data-pk-chat-picker="1" hidden="hidden"></div>
                    <div data-pk-chat-list="1"></div>
                </div>
            </div>
        </div>`;
    const calls = [];
    const bubble = Object.create(PkChatBubble.prototype);
    Object.assign(bubble, {
        el: fixture.querySelector("[data-pk-chat-bubble]"),
        badge: fixture.querySelector("[data-pk-chat-badge]"),
        menu: fixture.querySelector("[data-pk-chat-menu]"),
        toggleEl: document.createElement("button"),
        newBtn: fixture.querySelector("[data-pk-chat-new]"),
        pickerHost: fixture.querySelector("[data-pk-chat-picker]"),
        list: fixture.querySelector("[data-pk-chat-list]"),
        texts: { noConversations: "Nothing", closedSection: "Ended" },
        window: null,
        blocks: [],
        calls,
        api: {
            conversations: async () => {
                calls.push("conversations");
                return { conversations: [{ id: 44, kind: "direct", title: "Blake", preview: "Hi", when: "" }], can_start: true };
            },
            unread: async () => {
                calls.push("unread");
                return { count: 1 };
            },
            contacts:
                contacts ||
                (async (q) => {
                    calls.push(`contacts:${q}`);
                    return { contacts: [{ id: 1, name: "Synth Contact 01" }], more: !q };
                }),
            start: async (id) => {
                calls.push(`start:${id}`);
                return { id: 44 };
            },
        },
        openConversation: async (id) => calls.push(`open:${id}`),
    });
    bubble.services = { bus_service: fakeBus() };
    return bubble;
}

describe("pk_chat_bubble live join (5606)", () => {
    beforeEach(() => patchTranslations());

    test("a joined conversation re-subscribes, refreshes the count and the open list", async () => {
        const bubble = liveBubble({ menuOpen: true });
        bubble.startBus();
        const bus = bubble.services.bus_service;
        bus.emit("discuss.channel/joined", { channel_id: 44 });
        await animationFrame();
        expect(bus.forced).toBe(1);
        expect(bubble.calls).toEqual(["unread", "conversations"]);
        expect(bubble.badge.hidden).toBe(false);
        expect(bubble.list.querySelector("[data-pk-chat-open='44']")).not.toBe(null);
    });

    test("a new chat (Discuss's record insert) counts as joined; other inserts do not", async () => {
        const bubble = liveBubble();
        bubble.startBus();
        const bus = bubble.services.bus_service;
        bus.emit("mail.record/insert", { "res.users.settings": [{ id: 3 }] });
        // Each new message's insert (no channel header): not a join.
        bus.emit("mail.record/insert", { "discuss.channel": [{ id: 44, last_interest_dt: "2026-01-01 10:00:00" }] });
        await animationFrame();
        expect(bus.forced).toBe(0);
        bus.emit("mail.record/insert", { "discuss.channel": [{ id: 44, channel_type: "chat", name: "A, B" }] });
        await animationFrame();
        expect(bus.forced).toBe(1);
        // The menu is closed: only the count.
        expect(bubble.calls).toEqual(["unread"]);
    });

    test("a bus without forceUpdateChannels still refreshes the count", async () => {
        const bubble = liveBubble();
        const bus = bubble.services.bus_service;
        delete bus.forceUpdateChannels;
        bubble.startBus();
        bus.emit("discuss.channel/joined", { channel_id: 44 });
        await animationFrame();
        expect(bubble.calls).toEqual(["unread"]);
    });

    test("a successful start re-subscribes before opening the chat", async () => {
        const bubble = liveBubble({ menuOpen: true });
        bubble.startBus();
        await bubble.showPicker();
        const select = bubble.pickerHost.querySelector("select");
        select.value = "1";
        select.dispatchEvent(new Event("change"));
        await animationFrame();
        await animationFrame();
        expect(bubble.services.bus_service.forced).toBe(1);
        expect(bubble.calls.slice(-2)).toEqual(["start:1", "open:44"]);
    });
});

describe("pk_chat_bubble picker search (5606)", () => {
    beforeEach(() => patchTranslations());

    test("an empty search with more contacts shows the hint", async () => {
        const bubble = liveBubble();
        await bubble.showPicker();
        const hint = bubble.pickerHost.querySelector("[data-pk-chat-more]");
        expect(hint).not.toBe(null);
        expect(hint.hidden).toBe(false);
        expect(hint.textContent).toBe("More contacts exist: refine your search.");
    });

    test("typing searches the server, debounced, and only the last answer renders", async () => {
        const pending = [];
        const bubble = liveBubble({
            contacts: (q) =>
                new Promise((resolve) => {
                    bubble.calls.push(`contacts:${q}`);
                    pending.push({ q, resolve });
                }),
        });
        const shown = bubble.showPicker();
        pending.shift().resolve({ contacts: [{ id: 1, name: "Synth Contact 01" }], more: true });
        await shown;
        const input = bubble.pickerHost.querySelector(".o_pk_picker_input");
        input.value = "sy";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.value = "syn";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        await advanceTime(300);
        // Debounced: one call, for the last text.
        expect(bubble.calls.filter((c) => c.startsWith("contacts:"))).toEqual(["contacts:", "contacts:syn"]);
        const slow = pending.shift();
        input.value = "synth contact 33";
        input.dispatchEvent(new Event("input", { bubbles: true }));
        await advanceTime(300);
        const fast = pending.shift();
        fast.resolve({ contacts: [{ id: 33, name: "Synth Contact 33" }], more: false });
        await animationFrame();
        // The stale answer arrives last: ignored.
        slow.resolve({ contacts: [{ id: 2, name: "Synth Contact 02" }], more: true });
        await animationFrame();
        const values = [...bubble.pickerHost.querySelectorAll("select option")].map((o) => o.value);
        expect(values).toEqual(["", "33"]);
        expect(bubble.pickerHost.querySelector("[data-pk-chat-more]").hidden).toBe(true);
    });
});
