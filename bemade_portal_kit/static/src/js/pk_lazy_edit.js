/*
 * Lazy edit views of the app shell (moved to the kit by task 5370, P4b).
 *
 * A card edited in place whose list can hold many cards keeps its edit
 * fields (OWL islands) inside an inert <template data-pk-lazy-edit> of the
 * edit view's host ([data-pk-lazy-edit-host]), and mounts them on the
 * card's FIRST edit: the page's script dispatches « pk:edit-view-open »
 * (bubbling) from the edit view it opens; this interaction (one, on the
 * shell root) moves the template's content into the host and starts the
 * public interactions on it — the core PublicComponentInteraction mounts
 * the islands exactly as for a server-rendered card. The host is then
 * marked data-pk-lazy-mounted. Once mounted, the fields stay. A card
 * already open when the interaction starts (opened on load) mounts then.
 *
 * Task 5654: the same interaction lends the public interactions service to
 * the lazy BODIES (pk_sheets.js): fillLazyBody(target, html) stops the
 * interactions of what ``target`` holds (its islands unmount), puts the
 * fetched HTML in and starts the interactions on it (its islands mount, as
 * on a server-rendered page); clearLazyBody(target, ...nodes) stops them and
 * replaces the content. Without the service (a page without the shell's
 * interactions, a unit test) the HTML goes in as plain markup.
 */
import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/** Take the lazy content of ``target``'s host out of its template, or null
 * (no host, or mounted already). */
export function takeLazyEdit(target) {
    const host = target && target.closest && target.closest("[data-pk-lazy-edit-host]");
    if (!host) {
        return null;
    }
    const template = host.querySelector(":scope > template[data-pk-lazy-edit]");
    if (!template) {
        return null; // already mounted
    }
    const content = document.importNode(template.content, true).firstElementChild;
    template.remove();
    return content ? { host, content } : null;
}

// The service of the running shell interaction (null: none running).
let liveService = null;

function stopIn(service, target) {
    for (const child of [...target.children]) {
        service.stopInteractions(child);
    }
}

/** Replace ``target``'s content with ``nodes``, its interactions (islands)
 * stopped first. */
export function clearLazyBody(target, ...nodes) {
    if (liveService) {
        stopIn(liveService, target);
    }
    target.replaceChildren(...nodes);
}

/** Put ``html`` in ``target`` (what it held stopped first) and start the
 * public interactions on it. Resolves once they are started (each island's
 * mount under way). */
export function fillLazyBody(target, html) {
    const service = liveService;
    if (service) {
        stopIn(service, target);
    }
    target.innerHTML = html;
    if (!service || !target.isConnected) {
        return Promise.resolve();
    }
    return service.startInteractions(target);
}

export class PkLazyEdit extends Interaction {
    static selector = ".o_pk_app[data-pk-app-shell]";

    setup() {
        const service = this.services["public.interactions"];
        liveService = service;
        this.registerCleanup(() => {
            if (liveService === service) {
                liveService = null;
            }
        });
    }

    start() {
        this.addListener(this.el, "pk:edit-view-open", (ev) => this.mountLazy(ev.target));
        // A card opened before this interaction started (on load,
        // data-pk-edit-open-on-load) mounts its fields now: its
        // « pk:edit-view-open » went by unheard.
        for (const host of this.el.querySelectorAll("[data-pk-edit-open] [data-pk-lazy-edit-host]:not([hidden])")) {
            this.mountLazy(host);
        }
    }

    mountLazy(target) {
        const lazy = takeLazyEdit(target);
        if (lazy) {
            // Not removed if this interaction is ever stopped: the islands
            // belong to the card from now on.
            this.insert(lazy.content, lazy.host, "afterbegin", false);
            lazy.host.dataset.pkLazyMounted = "1";
        }
    }
}

registry.category("public.interactions").add("bemade_portal_kit.pk_lazy_edit", PkLazyEdit);
