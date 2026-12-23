/*
 * Task 5516 — the app bar's chat bubble: the unread badge, the dropdown
 * of conversations, « New conversation » (a contact picker: the kit's
 * pk_picker), the floating window, the inline blocks, and the live updates.
 *
 * Live: Odoo's bus_service is only a « something changed in channel X »
 * signal (discuss.channel/new_message, discuss.channel/joined; task 5520:
 * pk_chat.ping for a reader of a managed group); the client
 * then refetches from the kit routes. The bus is started here (a portal
 * page does not start it). While it is not connected, a poll (the
 * pk_live_count style: 20 s, backoff on errors, paused while the tab is
 * hidden) refreshes the badge and the open thread.
 *
 * Markers: [data-pk-chat-bubble], -toggle, -badge, -menu, -list, -new,
 * -picker; [data-pk-chat-window] (pk_chat_window.js); [data-pk-chat-block]
 * (pk_chat_block.js, the same thread inline).
 *
 * Task 5566: the closed conversations come last (the server's order) under
 * a heading [data-pk-chat-closed-section], each with its chip.
 *
 * Task 5583: « New conversation » is rendered hidden; it shows only when the
 * list's ``can_start`` says the user has someone to write to (an open
 * picker closes otherwise).
 *
 * Task 5606: the bus's subscriptions are rebuilt by the server only when the
 * client asks (``bus_service.forceUpdateChannels()``, as Discuss's store
 * does): on joining a conversation (``discuss.channel/joined``, or
 * Discuss's ``mail.record/insert`` of a new chat, which sends no « joined »)
 * and after « New conversation » starts one, the bubble re-subscribes,
 * refreshes the badge and reloads an open list; ``data-pk-chat-live`` marks
 * a connected bus. The picker searches the contacts on the server
 * (debounced, only the latest answer applied) and shows
 * [data-pk-chat-more] when more contacts match than the route returns.
 *
 * Task 1839 (fitcrew): new-message alerts. When the unread count RISES
 * (the bus or the poll; the page's first count is only a baseline) and the
 * route's ``latest`` (the newest unread message from someone else; null
 * when only the user wrote) is a message not yet alerted, the bubble plays
 * the chime (pk_chat_chime.js; not while muted: [data-pk-chat-sound="0"],
 * the menu's [data-pk-chat-sound-switch] saves it through /my/app/pref) and
 * toasts « New message from X » (a group's name as the title) whose
 * button opens the conversation. The conversation on screen (the window,
 * not minimised, or an inline block) gets only a soft chime: its thread
 * refreshes as before. A hidden tab gets neither (the phone's push covers
 * it). Sound only after the user's first interaction (autoplay rules).
 */
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";
import { enhance } from "@bemade_portal_kit/js/pk_picker";

import {
    PK_CHAT_EVENT,
    ChatThread,
    chatApi,
    chatTexts,
    renderConversations,
    subscribeChatBus,
} from "@bemade_portal_kit_chat/js/pk_chat_client";
import { ChatWindow } from "@bemade_portal_kit_chat/js/pk_chat_window";
import { pkChatChime } from "@bemade_portal_kit_chat/js/pk_chat_chime";

const POLL_MS = 20000;
const MAX_BACKOFF = 300000;
const SEARCH_MS = 250;

/** The badge: the count, hidden at 0. */
export function applyBadge(badge, count) {
    const value = Number.isInteger(count) ? count : 0;
    badge.textContent = value > 99 ? "99+" : String(value);
    badge.hidden = value <= 0;
}

export class PkChatBubble extends Interaction {
    static selector = ".o_pk_app [data-pk-chat-bubble]";

    setup() {
        this.api = chatApi;
        this.texts = chatTexts();
        this.texts.noConversations = this.el.dataset.pkChatEmpty || "";
        this.texts.closedSection = this.el.dataset.pkChatClosedSection || "";
        this.toggleEl = this.el.querySelector("[data-pk-chat-toggle]");
        this.badge = this.el.querySelector("[data-pk-chat-badge]");
        this.menu = this.el.querySelector("[data-pk-chat-menu]");
        this.list = this.el.querySelector("[data-pk-chat-list]");
        this.pickerHost = this.el.querySelector("[data-pk-chat-picker]");
        this.newBtn = this.el.querySelector("[data-pk-chat-new]");
        const host = document.querySelector("[data-pk-chat-window]");
        this.window = host
            ? new ChatWindow(host, {
                  api: this.api,
                  texts: this.texts,
                  onBack: () => this.openMenu(),
                  onRead: (count) => this.setCount(count),
              })
            : null;
        this.blocks = [];
        this.interval = POLL_MS;
        this.timer = null;
        this.busConnected = false;
        this.count = null;
        this.alertedId = 0;
    }

    start() {
        this.addListener(this.toggleEl, "click", () => (this.menu.hidden ? this.openMenu() : this.closeMenu()));
        this.addListener(this.list, "click", (ev) => {
            const row = ev.target.closest("[data-pk-chat-open]");
            if (row) {
                this.closeMenu();
                this.openConversation(row.dataset.pkChatOpen).catch(() => {});
            }
        });
        this.addListener(this.newBtn, "click", () =>
            this.showPicker().catch(() => {})
        );
        this.addListener(document, "click", (ev) => {
            // A click in the window (its back arrow opens this menu) is not
            // a click outside.
            if (!this.menu.hidden && !this.el.contains(ev.target) && !ev.target.closest("[data-pk-chat-window]")) {
                this.closeMenu();
            }
        });
        this.addListener(document, "keydown", (ev) => {
            if (ev.key === "Escape" && !this.menu.hidden) {
                this.closeMenu();
            }
        });
        this.addListener(document, PK_CHAT_EVENT, () => this.refreshCount());
        // Task 1839: the browsers allow sound only after an interaction.
        for (const type of ["pointerdown", "keydown", "touchend"]) {
            this.addListener(document, type, () => pkChatChime.unlock(), { capture: true });
        }
        this.bindSoundSwitch();
        this.addListener(window, "pagehide", () => {
            this.leaving = true;
            clearTimeout(this.timer);
        });
        this.addListener(document, "visibilitychange", () => {
            if (document.visibilityState === "visible") {
                this.schedule(0);
            }
        });
        for (const blockEl of document.querySelectorAll(".o_pk_app [data-pk-chat-block]")) {
            const thread = new ChatThread(blockEl, parseInt(blockEl.dataset.pkChatBlock, 10), {
                api: this.api,
                texts: this.texts,
                onRead: (count) => this.setCount(count),
            });
            this.blocks.push(thread);
            thread.load().catch(() => {});
        }
        this.startBus();
        this.refreshCount();
        if (this.window) {
            this.window.restore().catch(() => {});
        }
        this.schedule();
    }

    destroy() {
        clearTimeout(this.timer);
        clearTimeout(this.searchTimer);
        if (this.unsubscribeBus) {
            this.unsubscribeBus();
        }
    }

    // ------------------------------------------------------------------
    // Live updates
    // ------------------------------------------------------------------
    startBus() {
        const bus = this.services && this.services.bus_service;
        if (!bus) {
            return;
        }
        this.bus = bus;
        this.unsubscribeBus = subscribeChatBus(bus, {
            onChanged: (channelId) => this.channelChanged(channelId).catch(() => {}),
            onJoined: () => this.joined().catch(() => {}),
        });
        if (bus.addEventListener) {
            const connected = (value) => {
                this.busConnected = value;
                if (value) {
                    this.el.dataset.pkChatLive = "1";
                } else {
                    delete this.el.dataset.pkChatLive;
                }
            };
            bus.addEventListener("BUS:CONNECT", () => connected(true));
            bus.addEventListener("BUS:RECONNECT", () => connected(true));
            bus.addEventListener("BUS:DISCONNECT", () => connected(false));
        }
        Promise.resolve(bus.start && bus.start()).catch(() => {});
    }

    /** Task 5606: have the server rebuild the bus's subscriptions (a new
     * conversation's channel joins them). The worker debounces. Without a
     * bus (or an older one), nothing: the count refresh still runs. */
    resubscribe() {
        if (this.bus && typeof this.bus.forceUpdateChannels === "function") {
            this.bus.forceUpdateChannels();
        }
    }

    /** Task 5606: the user is in a new conversation. */
    async joined() {
        this.resubscribe();
        await this.refreshCount();
        if (!this.menu.hidden) {
            await this.loadConversations();
        }
    }

    async channelChanged(channelId) {
        await this.refreshCount();
        if (this.window) {
            await this.window.notify(channelId);
        }
        for (const thread of this.blocks) {
            if (!channelId || thread.channelId === parseInt(channelId, 10)) {
                await thread.refresh();
            }
        }
        if (!this.menu.hidden) {
            await this.loadConversations();
        }
    }

    schedule(delay = this.interval) {
        clearTimeout(this.timer);
        this.timer = setTimeout(() => this.poll(), delay);
    }

    async poll() {
        if (this.leaving || document.visibilityState === "hidden") {
            return; // resumed by visibilitychange
        }
        if (!this.busConnected) {
            try {
                await this.channelChanged(null);
                this.interval = POLL_MS;
            } catch {
                this.interval = Math.min(this.interval * 2, MAX_BACKOFF);
            }
        }
        this.schedule();
    }

    // ------------------------------------------------------------------
    // Badge, dropdown, picker
    // ------------------------------------------------------------------
    setCount(count) {
        if (Number.isInteger(count)) {
            this.count = count;
            applyBadge(this.badge, count);
            // Task 5546: the installed app's icon follows (pk_push.js).
            document.dispatchEvent(new CustomEvent("pk:app-badge", { detail: { count } }));
        }
    }

    async refreshCount() {
        let data;
        try {
            data = await this.api.unread();
        } catch {
            return; // Keep the last count.
        }
        const previous = this.count;
        this.setCount(data && data.count);
        // Task 1839: a rise (never the page's first count) alerts.
        if (Number.isInteger(previous) && data && Number.isInteger(data.count) && data.count > previous) {
            this.alertNew(data.latest);
        }
    }

    // ------------------------------------------------------------------
    // Task 1839: new-message alerts
    // ------------------------------------------------------------------
    get soundOn() {
        return this.el.dataset.pkChatSound !== "0";
    }

    /** Conversation ``channelId`` is on screen: the open (not minimised)
     * window, or an inline block. */
    isShowing(channelId) {
        const id = parseInt(channelId, 10);
        const win = this.window;
        if (win && win.channelId === id && !win.host.hidden && !win.minimised) {
            return true;
        }
        return (this.blocks || []).some((thread) => thread.channelId === id);
    }

    alertNew(latest) {
        if (!latest || !latest.message_id || latest.message_id <= (this.alertedId || 0)) {
            return;
        }
        this.alertedId = latest.message_id;
        if (document.visibilityState === "hidden") {
            return;
        }
        const showing = this.isShowing(latest.channel_id);
        if (this.soundOn) {
            pkChatChime.play({ soft: showing });
        }
        if (showing) {
            return;
        }
        const template = this.el.dataset.pkChatNewFrom || "New message from %s";
        document.dispatchEvent(
            new CustomEvent("pk:toast", {
                detail: {
                    message: template.replace("%s", latest.author_name || ""),
                    title: latest.kind === "group" ? latest.title : undefined,
                    actionLabel: this.el.dataset.pkChatOpenLabel || "Open",
                    action: () => this.openConversation(latest.channel_id).catch(() => {}),
                    duration: 8000,
                },
            })
        );
    }

    /** The menu's « New message sound » switch: applied at once, saved on
     * the user (the kit's /my/app/pref). A failed save keeps the switch
     * as chosen for this page (pkFetch toasts the error). */
    bindSoundSwitch() {
        const input = this.el.querySelector("[data-pk-chat-sound-switch]");
        if (!input) {
            return;
        }
        input.addEventListener("change", () => {
            const on = input.checked;
            input.setAttribute("aria-checked", on ? "true" : "false");
            this.el.dataset.pkChatSound = on ? "1" : "0";
            if (on) {
                pkChatChime.unlock();
            }
            Promise.resolve(this.api.setSound(on))
                .then(() => (this.el.dataset.pkChatSoundSaved = on ? "1" : "0"))
                .catch(() => {});
        });
    }

    async openMenu() {
        this.menu.hidden = false;
        this.toggleEl.setAttribute("aria-expanded", "true");
        this.pickerHost.hidden = true;
        await this.loadConversations();
    }

    closeMenu() {
        this.menu.hidden = true;
        this.toggleEl.setAttribute("aria-expanded", "false");
    }

    async loadConversations() {
        try {
            const data = await this.api.conversations();
            renderConversations(this.list, data.conversations || [], this.texts);
            this.applyCanStart(Boolean(data.can_start));
        } catch {
            // The list stays as it was.
        }
    }

    /** Task 5583: « New conversation » only for a user with a contact. */
    applyCanStart(canStart) {
        this.newBtn.hidden = !canStart;
        if (!canStart) {
            this.pickerHost.hidden = true;
            this.pickerHost.innerHTML = "";
        }
    }

    async showPicker() {
        const data = await this.api.contacts("");
        this.pickerHost.innerHTML = "";
        const select = document.createElement("select");
        select.dataset.pkPicker = "1";
        select.dataset.pkChatContacts = "1";
        select.setAttribute("aria-label", this.el.dataset.pkChatPickLabel || "");
        this.pickerHost.append(select);
        this.pickerHost.hidden = false;
        enhance(select);
        const hint = document.createElement("small");
        hint.className = "o_pk_hint o_pk_chat_more";
        hint.dataset.pkChatMore = "1";
        hint.setAttribute("role", "status");
        hint.textContent = this.el.dataset.pkChatMoreHint || "";
        this.pickerHost.append(hint);
        this.applyContacts(select, data);
        const input = this.pickerHost.querySelector(".o_pk_picker_input");
        if (input) {
            input.addEventListener("input", () => {
                if (!this.replayingSearch) {
                    this.searchContacts(select, input.value);
                }
            });
        }
        const clear = this.pickerHost.querySelector(".o_pk_picker_clear");
        if (clear) {
            clear.addEventListener("click", () => this.searchContacts(select, ""));
        }
        select.addEventListener("change", async () => {
            if (!select.value) {
                return;
            }
            const started = await this.api.start(select.value);
            // Task 5606: subscribed to the new chat before the other replies.
            this.resubscribe();
            this.closeMenu();
            await this.openConversation(started.id);
        });
    }

    /** Task 5606: the options are the server's answer (every contact is
     * searched there; the route caps the answer and says ``more``). */
    applyContacts(select, data) {
        const blank = document.createElement("option");
        blank.value = "";
        const options = [blank];
        for (const contact of (data && data.contacts) || []) {
            const option = document.createElement("option");
            option.value = String(contact.id);
            option.textContent = contact.name;
            options.push(option);
        }
        select.replaceChildren(...options);
        const hint = this.pickerHost.querySelector("[data-pk-chat-more]");
        if (hint) {
            hint.hidden = !(data && data.more);
        }
    }

    /** Task 5606: typing asks the server (debounced); a stale answer (an
     * older query's) is dropped. The open list is then re-rendered by the
     * kit's picker (a replayed « input »). */
    searchContacts(select, query) {
        clearTimeout(this.searchTimer);
        const seq = (this.searchSeq = (this.searchSeq || 0) + 1);
        this.searchTimer = setTimeout(async () => {
            let data;
            try {
                data = await this.api.contacts(query);
            } catch {
                return; // The list stays as it was.
            }
            if (seq !== this.searchSeq || !select.isConnected) {
                return;
            }
            this.applyContacts(select, data);
            const input = this.pickerHost.querySelector(".o_pk_picker_input");
            const list = this.pickerHost.querySelector(".o_pk_picker_list");
            if (input && list && !list.hidden) {
                this.replayingSearch = true;
                try {
                    input.dispatchEvent(new Event("input", { bubbles: true }));
                } finally {
                    this.replayingSearch = false;
                }
            }
        }, SEARCH_MS);
    }

    async openConversation(id) {
        if (this.window) {
            await this.window.open(id);
        } else {
            window.location.assign(`/my/app/conversations/${id}`);
        }
    }
}

registry.category("public.interactions").add("bemade_portal_kit_chat.pk_chat_bubble", PkChatBubble);

export { renderConversations };
