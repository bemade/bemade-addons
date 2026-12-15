// Home-screen icon grid with hidden apps.
//
// Acceptance criteria covered:
// 2.  An app in the user's hidden set is not rendered in the icon grid.
// 4.  Typing on the home screen (command palette) still lists the hidden app.
// 8.  Dragging a visible icon reorders the apps and keeps the hidden set.
// 12. A hidden-set update pushed on the bus is applied to the grid without a
//     reload.
import {defineBusModels} from "@bus/../tests/bus_test_helpers";
import {describe, expect, test} from "@odoo/hoot";
import {drag, keyDown, queryAll, waitFor} from "@odoo/hoot-dom";
import {advanceTime, animationFrame} from "@odoo/hoot-mock";
import {reactive} from "@odoo/owl";
import {
  MockServer,
  defineMenus,
  mountWithCleanup,
  onRpc,
  patchWithCleanup,
  serverState,
} from "@web/../tests/web_test_helpers";
import {session} from "@web/session";
import {reorderApps} from "@web/webclient/menus/menu_helpers";
import {HomeMenu} from "@web_enterprise/webclient/home_menu/home_menu";
import {WebClientEnterprise} from "@web_enterprise/webclient/webclient";

defineBusModels();
defineMenus([
  {id: 0}, // Prevents auto-loading the first action
  {id: 1, name: "App1", appID: 1, actionID: 1001, xmlid: "menu_1"},
  {id: 2, name: "App2", appID: 2, actionID: 1002, xmlid: "menu_2"},
  {id: 3, name: "App3", appID: 3, actionID: 1003, xmlid: "menu_3"},
]);
describe.current.tags("desktop");

function hide(...menuIds) {
  patchWithCleanup(session, {home_menu_hidden_menu_ids: menuIds});
}

async function mountWebClient() {
  await mountWithCleanup(WebClientEnterprise);
  await animationFrame();
}

const appLabels = () => queryAll(".o_app").map((app) => app.textContent.trim());

test("hidden apps are left out of the icon grid", async () => {
  hide(2);
  await mountWebClient();
  expect(appLabels()).toEqual(["App1", "App3"]);
});

test("typing on the home screen still finds a hidden app", async () => {
  hide(2);
  await mountWebClient();
  await keyDown("A");
  await animationFrame();
  await animationFrame();
  expect(".o_command_palette .o_command:contains(App2)").toHaveCount(1);
});

test("a change pushed on the bus updates the grid", async () => {
  hide(2);
  await mountWebClient();
  expect(appLabels()).toEqual(["App1", "App3"]);
  MockServer.env["bus.bus"]._sendone(
    serverState.partnerId,
    "web_enterprise_home_menu_hide/hidden",
    {hidden_menu_ids: [1, 3]}
  );
  await waitFor(".o_app:contains(App2)");
  expect(appLabels()).toEqual(["App2"]);
});

test("reordering visible apps keeps hidden ones hidden and in the order", async () => {
  hide(2);
  const apps = reactive(
    [1, 2, 3, 4].map((id) => ({
      actionID: 120 + id,
      href: `/odoo/action-${120 + id}`,
      appID: id,
      id,
      label: `App${id}`,
      parents: "",
      webIcon: false,
      xmlid: `app.${id}`,
    }))
  );
  onRpc("set_res_users_settings", ({kwargs}) => {
    expect.step(kwargs.new_settings.homemenu_config);
    return {id: 1, homemenu_config: kwargs.new_settings.homemenu_config};
  });
  await mountWithCleanup(HomeMenu, {
    props: {apps, reorderApps: (order) => reorderApps(apps, order)},
  });
  expect(appLabels()).toEqual(["App1", "App3", "App4"]);

  // Drag App1 and drop it after App3. Hidden App2 is not in the grid.
  const {moveTo, drop} = await drag(".o_draggable:first-child");
  await advanceTime(250);
  await advanceTime(250);
  expect(".o_draggable:first-child a").toHaveClass("o_dragged_app");
  await moveTo(".o_draggable:first-child", {position: {x: 70, y: 35}, relative: true});
  await drop(".o_draggable:not(.o_dragged):eq(1)");
  await animationFrame();

  // The saved order still lists App2 (hidden), and it stays hidden.
  expect.verifySteps(['["app.2","app.3","app.1","app.4"]']);
  expect(appLabels()).toEqual(["App3", "App1", "App4"]);
});
