/*
 * Task 5516 — browser tours of the portal chat (run by
 * tests/test_pk_chat_tours.py). Language-independent triggers only.
 */
import { registry } from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("pk_chat_start_and_send", {
    steps: () => [
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        { content: "The dropdown is open", trigger: "[data-pk-chat-menu]:not([hidden])" },
        { content: "New conversation", trigger: "[data-pk-chat-new]", run: "click" },
        {
            content: "Type the contact's name",
            trigger: "[data-pk-chat-picker] .o_pk_picker_input",
            run: "edit Dana",
        },
        {
            content: "Pick the contact",
            trigger: "[data-pk-chat-picker] .o_pk_picker_option:contains(Dana Staffperson)",
            run: "click",
        },
        { content: "The window opens on the chat", trigger: "[data-pk-chat-window][data-pk-chat-open]:not([hidden])" },
        { content: "Its title is the other person", trigger: "[data-pk-chat-title]:contains(Dana Staffperson)" },
        {
            content: "Write a message",
            trigger: "[data-pk-chat-window] [data-pk-chat-composer]:not([hidden]) textarea",
            run: "edit Hello from the tour",
        },
        { content: "Send", trigger: "[data-pk-chat-window] [data-pk-chat-send]", run: "click" },
        {
            content: "The message is shown as mine",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg_own:contains(Hello from the tour)",
        },
        { content: "The back arrow", trigger: "[data-pk-chat-window] [data-pk-chat-back]", run: "click" },
        {
            content: "closes the window and shows the list (it stays open)",
            trigger: "[data-pk-chat-menu]:not([hidden]) [data-pk-chat-list] [data-pk-chat-kind=direct]",
        },
    ],
});

tours.add("pk_chat_reply_announcement", {
    steps: () => [
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        {
            content: "Open the announcement group",
            trigger: "[data-pk-chat-list] [data-pk-chat-kind=group]",
            run: "click",
        },
        {
            content: "A reader has no composer, a hint instead",
            trigger: "[data-pk-chat-window] [data-pk-chat-reader-hint]:not([hidden])",
        },
        {
            content: "A reader sees no member list",
            trigger: "[data-pk-chat-window] [data-pk-chat-members]:not(:visible)",
        },
        {
            content: "Reply to the announcement",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Practice moved) [data-pk-chat-reply]",
            run: "click",
        },
        {
            content: "Write the reply",
            trigger: "[data-pk-chat-window] [data-pk-chat-composer]:not([hidden]) textarea",
            run: "edit We will be there",
        },
        { content: "Send", trigger: "[data-pk-chat-window] [data-pk-chat-send]", run: "click" },
        {
            // It answers the message just above it, so it carries no quote.
            content: "The reply shows, without repeating the message above",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg_own:contains(We will be there):not(:has(.o_pk_chat_quote))",
        },
        {
            content: "Back to a reader's composer: hidden again",
            trigger: "[data-pk-chat-window] [data-pk-chat-composer]:not(:visible)",
        },
    ],
});

tours.add("pk_chat_window_follows", {
    steps: () => [
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        {
            content: "Open the direct chat",
            trigger: "[data-pk-chat-list] [data-pk-chat-kind=direct]",
            run: "click",
        },
        {
            content: "The window shows it; go to another page",
            trigger: "[data-pk-chat-window][data-pk-chat-open]:not([hidden]) .o_pk_chat_msg:contains(Hello again)",
            run() {
                window.location.assign("/my/app/settings");
            },
            expectUnloadPage: true,
        },
        {
            content: "The next page restores the window",
            trigger: "#pk_done_buttons",
        },
        {
            content: "with the conversation",
            trigger: "[data-pk-chat-window][data-pk-chat-open]:not([hidden]) .o_pk_chat_msg:contains(Hello again)",
        },
    ],
});

// Task 5566: a closed group in the portal (a reader or a poster): listed
// last under its heading with its chip; the history reads; no composer.
tours.add("pk_chat_closed_portal", {
    steps: () => [
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        {
            content: "The closed group comes after the heading, with its chip",
            trigger:
                "[data-pk-chat-list] [data-pk-chat-closed-section] ~ [data-pk-chat-closed] [data-pk-chat-closed-chip]",
        },
        {
            content: "The open group comes before the heading",
            trigger: "[data-pk-chat-list] [data-pk-chat-open]:not([data-pk-chat-closed]) ~ [data-pk-chat-closed-section]",
        },
        { content: "Open the closed group", trigger: "[data-pk-chat-list] [data-pk-chat-closed]", run: "click" },
        {
            content: "The history reads",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Last practice of the season)",
        },
        { content: "The chip in the header", trigger: "[data-pk-chat-window] header [data-pk-chat-closed-chip]:visible" },
        { content: "A closed note", trigger: "[data-pk-chat-window] [data-pk-chat-closed-note]:visible" },
        { content: "No composer", trigger: "[data-pk-chat-window] [data-pk-chat-composer]:not(:visible)" },
        {
            content: "No « Reply »",
            trigger: "[data-pk-chat-window] [data-pk-chat-messages]:not(:has([data-pk-chat-reply]))",
        },
    ],
});

// Task 5566: the same group, closed, in the back end's Discuss.
tours.add("pk_chat_closed_discuss", {
    steps: () => [
        { content: "The history reads", trigger: ".o-mail-Message:contains(Last practice of the season)" },
        { content: "The chip in the header", trigger: ".o-mail-DiscussContent-header [data-pk-chat-closed-chip]" },
        { content: "No composer", trigger: ".o-mail-DiscussContent:not(:has(.o-mail-Composer))" },
    ],
});

// Task 5566: reopened, Discuss has its composer back and no chip.
tours.add("pk_chat_reopened_discuss", {
    steps: () => [
        { content: "The history reads", trigger: ".o-mail-Message:contains(Last practice of the season)" },
        { content: "The composer is back", trigger: ".o-mail-DiscussContent .o-mail-Composer-input" },
        {
            content: "No chip",
            trigger: ".o-mail-DiscussContent-header:not(:has([data-pk-chat-closed-chip]))",
        },
    ],
});

// Task 5520: a reader's open group updates live (pk_chat.ping, then the
// kit routes); another reader's reply shows as the alias.
tours.add("pk_chat_reader_live", {
    steps: () => [
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        { content: "Open the group", trigger: "[data-pk-chat-list] [data-pk-chat-kind=group]", run: "click" },
        {
            content: "The thread shows",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Practice moved)",
        },
        {
            content: "The coach's new announcement arrives live",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Live announcement from the coach)",
        },
        {
            content: "Another reader's reply arrives live, under the alias",
            trigger:
                "[data-pk-chat-window] .o_pk_chat_msg:contains(Live reply from a reader):contains(A member)",
        },
        {
            content: "never the other reader's name",
            trigger: "[data-pk-chat-window] [data-pk-chat-messages]:not(:contains(Blake))",
        },
    ],
});

// Task 5606: B's page is open (the bus connected) when A starts a NEW chat
// with B and writes: B's badge and the conversation arrive without a reload
// (the bus re-subscribes on the new conversation).
tours.add("pk_chat_live_join", {
    steps: () => [
        { content: "The bus is connected", trigger: "[data-pk-chat-bubble][data-pk-chat-live]" },
        { content: "The badge arrives live", trigger: "[data-pk-chat-badge]:not([hidden])" },
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        { content: "The dropdown is open", trigger: "[data-pk-chat-menu]:not([hidden])" },
        {
            content: "The new chat shows in the open list",
            trigger: "[data-pk-chat-list] [data-pk-chat-kind=direct]:contains(Live hello from Blake)",
            run: "click",
        },
        {
            content: "Its message reads",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Live hello from Blake)",
        },
        {
            content: "A second message arrives live in the open window",
            trigger: "[data-pk-chat-window] .o_pk_chat_msg:contains(Second live message)",
        },
    ],
});

// Task 5589: « back » after a save, chat on. The bus's live connection keeps
// the pages out of the back/forward cache, so « back » loads them again (from
// the HTTP cache) and the kit's early check (pk_back_stale.js, in the minimal
// bundle) must reload a page drawn before the save. A page that WAS restored
// from the back/forward cache records it: the tour then fails, it would not
// test the path it is about. A page the early check is reloading carries
// data-pk-stale-reload: the tour waits for the page drawn again.
const DONE_SWITCH = "#pk_done_buttons input[name=pk_show_done_buttons]";
const LEFT = "data-pk-tour-left";

function assert(condition, message) {
    if (!condition) {
        throw new Error(message);
    }
}

function watchRestore() {
    window.addEventListener("pageshow", (ev) => {
        if (ev.persisted) {
            window.sessionStorage.setItem("pk_tour_bfcache", window.location.pathname);
        }
    });
}

function leave() {
    document.body.setAttribute(LEFT, "1");
}

function stackKeys() {
    const stack = JSON.parse(window.sessionStorage.getItem("pk_nav_stack:v1") || "[]");
    return stack.map((entry) => entry.k).join(" > ");
}

function notRestored() {
    const restored = window.sessionStorage.getItem("pk_tour_bfcache");
    assert(!restored, `restored from the back/forward cache: ${restored} (not the path under test)`);
}

tours.add("pk_chat_back_after_save", {
    steps: () => [
        {
            content: "« More », the bus connected; the « Done » buttons are hidden",
            trigger: "[data-pk-chat-bubble][data-pk-chat-live]",
            run() {
                assert(document.querySelector(".o_pk_app[data-pk-hide-done]"), "« Done » buttons already on");
                window.sessionStorage.removeItem("pk_tour_bfcache");
                watchRestore();
                leave();
                document.querySelector(".o_pk_app a[href='/my/app/settings']").click();
            },
            expectUnloadPage: true,
        },
        {
            content: "Settings, the bus connected: turn the « Done » buttons on (a shell POST)",
            trigger: `body:not([${LEFT}]) [data-pk-chat-bubble][data-pk-chat-live]`,
            run() {
                watchRestore();
                const input = document.querySelector(DONE_SWITCH);
                assert(input && !input.checked, "the switch is already on");
                leave();
                input.click();
            },
            expectUnloadPage: true,
        },
        {
            content: "Saved: Settings drawn again shows them on; « back »",
            trigger: `body:not([${LEFT}]) .o_pk_app:not([data-pk-hide-done]) #pk_done_buttons`,
            run() {
                assert(document.querySelector(DONE_SWITCH).checked, "the switch is off");
                leave();
                window.history.back();
            },
            expectUnloadPage: true,
        },
        {
            content: "Settings as first drawn, shown again by « back »: it reloaded and shows the save",
            trigger: `body:not([${LEFT}]) .o_pk_app[data-pk-rendered-at]:not([data-pk-stale-reload]) #pk_done_buttons`,
            run() {
                notRestored();
                assert(
                    document.querySelector(".o_pk_app:not([data-pk-hide-done])") &&
                        document.querySelector(DONE_SWITCH).checked,
                    "the page shown by « back » is the one drawn before the save"
                );
                assert(
                    window.sessionStorage.getItem("pk_nav_bf_reload:v1") === null,
                    "the nav stack did not take its back-step flag"
                );
                assert(
                    stackKeys() === "/my/app/more > /my/app/settings",
                    `the nav stack stepped back (not reset): ${stackKeys()}`
                );
                const back = document.querySelector(".o_pk_app a[data-pk-back]");
                assert(back, "no back arrow");
                leave();
                back.click();
            },
            expectUnloadPage: true,
        },
        {
            content: "« More », shown again by the back arrow: it reloaded and shows the save",
            trigger: `body:not([${LEFT}]) .o_pk_app[data-pk-rendered-at]:not([data-pk-stale-reload])`,
            run() {
                notRestored();
                assert(window.location.pathname === "/my/app/more", `on ${window.location.pathname}`);
                assert(
                    document.querySelector(".o_pk_app:not([data-pk-hide-done])"),
                    "« More » shown by « back » is the one drawn before the save"
                );
                assert(stackKeys() === "/my/app/more", `the nav stack: ${stackKeys()}`);
            },
        },
    ],
});

// Task 1839 (fitcrew): a message from someone else while the app is open:
// the toast « New message from … », whose button opens the conversation;
// then the menu's « New message sound » switch turns the chime off (saved).
tours.add("pk_chat_new_message_alert", {
    steps: () => [
        { content: "The bus is connected", trigger: "[data-pk-chat-bubble][data-pk-chat-live]" },
        {
            content: "The toast names the author",
            trigger: ".o_pk_toast:not([hidden]):contains(New message from Dana Staffperson)",
        },
        {
            content: "Its button opens the conversation",
            trigger: ".o_pk_toast:not([hidden]) [data-pk-toast-action]",
            run: "click",
        },
        {
            content: "The message reads in the window",
            trigger: "[data-pk-chat-window]:not([hidden]) .o_pk_chat_msg:contains(Alert hello from Dana)",
        },
        { content: "Open the bubble", trigger: "[data-pk-chat-toggle]", run: "click" },
        {
            content: "Turn the sound off",
            trigger: "[data-pk-chat-menu]:not([hidden]) .o_pk_chat_sound .o_pk_switch",
            run: "click",
        },
        { content: "Saved", trigger: "[data-pk-chat-bubble][data-pk-chat-sound-saved='0']" },
    ],
});
