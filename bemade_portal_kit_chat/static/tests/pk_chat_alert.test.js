/*
 * Task 1839 (fitcrew) — new-message alerts: when the unread count rises
 * while the app is open, a chime and a toast « New message from X » whose
 * button opens the conversation. Nothing for the first count of the page,
 * nor when the newest unread message is the user's own (the server sends
 * no ``latest``); only a soft chime for the conversation on screen; no
 * sound when muted; one alert per message. Synthetic fixtures (a fake API).
 */
import { afterEach, beforeEach, describe, expect, getFixture, test } from "@odoo/hoot";
import { animationFrame } from "@odoo/hoot-dom";
import { patchTranslations, patchWithCleanup } from "@web/../tests/web_test_helpers";

import { PkChatBubble } from "@bemade_portal_kit_chat/js/pk_chat_bubble";
import { pkChatChime } from "@bemade_portal_kit_chat/js/pk_chat_chime";

const LATEST = { channel_id: 44, message_id: 900, author_name: "Blake Synth", title: "Blake Synth", kind: "direct" };

function alertBubble({ sound = "1", answers = [] } = {}) {
    const fixture = getFixture();
    fixture.innerHTML = `
        <div class="o_pk_app">
            <div data-pk-chat-bubble="1" data-pk-chat-sound="${sound}"
                 data-pk-chat-new-from="New message from %s" data-pk-chat-open-label="Open">
                <span data-pk-chat-badge="1" hidden="hidden"></span>
                <div data-pk-chat-menu="1" hidden="hidden">
                    <input type="checkbox" data-pk-chat-sound-switch="1" ${sound === "1" ? "checked" : ""}/>
                </div>
            </div>
        </div>`;
    const calls = [];
    const queue = [...answers];
    const bubble = Object.create(PkChatBubble.prototype);
    Object.assign(bubble, {
        el: fixture.querySelector("[data-pk-chat-bubble]"),
        badge: fixture.querySelector("[data-pk-chat-badge]"),
        menu: fixture.querySelector("[data-pk-chat-menu]"),
        window: null,
        blocks: [],
        calls,
        api: {
            unread: async () => queue.shift(),
            setSound: async (on) => calls.push(`sound:${on ? 1 : 0}`),
        },
        openConversation: async (id) => calls.push(`open:${id}`),
    });
    return bubble;
}

describe("pk_chat_bubble alerts (1839)", () => {
    let chimes;
    let toasts;
    const onToast = (ev) => toasts.push(ev.detail);

    beforeEach(() => {
        patchTranslations();
        chimes = [];
        toasts = [];
        patchWithCleanup(pkChatChime, {
            play(options = {}) {
                chimes.push(options.soft ? "soft" : "chime");
                return true;
            },
        });
        document.addEventListener("pk:toast", onToast);
    });
    afterEach(() => document.removeEventListener("pk:toast", onToast));

    test("a rise in the count chimes and toasts; the toast's button opens the conversation", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        await bubble.refreshCount();
        expect(chimes).toEqual([]);
        expect(toasts).toEqual([]);
        await bubble.refreshCount();
        expect(chimes).toEqual(["chime"]);
        expect(toasts.length).toBe(1);
        expect(toasts[0].message).toBe("New message from Blake Synth");
        expect(toasts[0].actionLabel).toBe("Open");
        toasts[0].action();
        await animationFrame();
        expect(bubble.calls).toEqual(["open:44"]);
    });

    test("a group's toast carries its name as the title", async () => {
        const group = { ...LATEST, kind: "group", title: "Team Synth", author_name: "A member" };
        const bubble = alertBubble({ answers: [{ count: 2, latest: null }, { count: 3, latest: group }] });
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(toasts[0].title).toBe("Team Synth");
        expect(toasts[0].message).toBe("New message from A member");
    });

    test("the page's first count never alerts (messages already there)", async () => {
        const bubble = alertBubble({ answers: [{ count: 3, latest: LATEST }] });
        await bubble.refreshCount();
        expect(chimes).toEqual([]);
        expect(toasts).toEqual([]);
        expect(bubble.badge.hidden).toBe(false);
    });

    test("no ``latest`` (the user's own message): nothing", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: null }] });
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual([]);
        expect(toasts).toEqual([]);
    });

    test("the conversation open on screen: a soft chime, no toast", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        const host = document.createElement("section");
        bubble.window = { channelId: 44, host, minimised: false };
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual(["soft"]);
        expect(toasts).toEqual([]);
    });

    test("an inline block of that conversation counts as on screen", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        bubble.blocks = [{ channelId: 44 }];
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(toasts).toEqual([]);
    });

    test("a minimised window is not on screen: the toast shows", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        bubble.window = { channelId: 44, host: document.createElement("section"), minimised: true };
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual(["chime"]);
        expect(toasts.length).toBe(1);
    });

    test("muted: the toast without the sound", async () => {
        const bubble = alertBubble({ sound: "0", answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual([]);
        expect(toasts.length).toBe(1);
    });

    test("one alert per message (the count read lower, then up again)", async () => {
        const bubble = alertBubble({
            answers: [
                { count: 0, latest: null },
                { count: 1, latest: LATEST },
                { count: 2, latest: LATEST },
            ],
        });
        await bubble.refreshCount();
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual(["chime"]);
        expect(toasts.length).toBe(1);
    });

    test("the switch saves the choice and mutes at once", async () => {
        const bubble = alertBubble({ answers: [{ count: 0, latest: null }, { count: 1, latest: LATEST }] });
        bubble.bindSoundSwitch();
        const sw = bubble.el.querySelector("[data-pk-chat-sound-switch]");
        sw.checked = false;
        sw.dispatchEvent(new Event("change"));
        await animationFrame();
        expect(bubble.calls).toEqual(["sound:0"]);
        expect(bubble.el.dataset.pkChatSound).toBe("0");
        await bubble.refreshCount();
        await bubble.refreshCount();
        expect(chimes).toEqual([]);
    });
});
