import {useState} from "@odoo/owl";
import {patch} from "@web/core/utils/patch";
import {HomeMenu} from "@web_enterprise/webclient/home_menu/home_menu";

// Hidden apps leave the icon grid only. Search reads the menu service, and the
// drag-and-drop order is computed on every app (props.apps), so both ignore
// the hidden set.
patch(HomeMenu.prototype, {
  setup() {
    super.setup();
    const service = this.env.services.home_menu_hide;
    this.homeMenuHide = service ? useState(service) : {hiddenMenuIds: []};
  },

  get displayedApps() {
    const hidden = this.homeMenuHide.hiddenMenuIds;
    return super.displayedApps.filter((app) => !hidden.includes(app.id));
  },
});
