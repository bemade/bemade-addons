import {reactive} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {session} from "@web/session";

/**
 * The ids of the top-level menus the current user hid from their home screen.
 * Seeded from the session, then kept current by the bus, so a change made in
 * the preferences or by an administrator reaches open tabs without a reload.
 */
export const homeMenuHideService = {
  dependencies: ["bus_service"],
  start(env, {bus_service}) {
    const state = reactive({
      hiddenMenuIds: [...(session.home_menu_hidden_menu_ids || [])],
    });
    bus_service.subscribe(
      "web_enterprise_home_menu_hide/hidden",
      ({hidden_menu_ids}) => {
        state.hiddenMenuIds = [...hidden_menu_ids];
      }
    );
    return state;
  },
};

registry.category("services").add("home_menu_hide", homeMenuHideService);
