// Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
// Author: Denis Durepos <denis@bemade.org>
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
/**
 * Task 5585 (slim shell): the boot of a kit app page.
 *
 * The slim layout (``pk_slim_layout``) loads neither ``web.assets_frontend``
 * nor its public root (``public_root_instance.js``: jQuery, the legacy
 * public widgets, website's root). This module does what that root does for
 * the modern pieces, and nothing else: once the page is parsed, it makes the
 * env, starts the services (``public.interactions`` among them: it starts
 * every Interaction of the page, ``public_components`` included), mounts the
 * main components container (dialogs, notifications, popovers) and marks the
 * body ``is-ready``, as the public root does.
 */
import { App, Component, whenReady } from "@odoo/owl";
import { makeEnv, startServices } from "@web/env";
import { browser } from "@web/core/browser/browser";
import { appTranslateFn } from "@web/core/l10n/translation";
import { jsToPyLocale, pyToJsLocale } from "@web/core/l10n/utils";
import { MainComponentsContainer } from "@web/core/main_components_container";
import { getTemplate } from "@web/core/templates";
import lazyloader from "@web/legacy/js/public/lazyloader";

const { Settings } = luxon;

export async function pkStartShell() {
    // As the public root: every lazy script (the shell's, and in test mode
    // the tour service) is in before the services start.
    await lazyloader.allScriptsLoaded;
    await whenReady();
    const env = makeEnv();
    await startServices(env);
    env.services["public.interactions"]?.isReady.then(() => {
        document.body.setAttribute("is-ready", "true");
    });
    Component.env = env;
    const app = new App(MainComponentsContainer, {
        getTemplate,
        env,
        dev: env.debug,
        translateFn: appTranslateFn,
        translatableAttributes: ["data-tooltip"],
    });
    const lang = jsToPyLocale(document.documentElement.getAttribute("lang")) || "en_US";
    Settings.defaultLocale = pyToJsLocale(lang) || browser.navigator.language;
    const root = await app.mount(document.body);
    odoo.__WOWL_DEBUG__ = { root };
    return env;
}

export const pkShellReady = pkStartShell();
