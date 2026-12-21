import {registry} from "@web/core/registry";
import steps from "./vendor_price_increase_flow.steps";

function toTourStep(step) {
  const out = {id: step.id, content: step.title};
  out.trigger = step.containsText
    ? `${step.selector}:contains("${step.containsText}")`
    : step.selector;
  if (step.action === "click") {
    out.run = "click";
  } else if (step.action === "fill") {
    out.run = `edit ${step.value}`;
  } else if (step.action === "selectByLabel") {
    out.run = `selectByLabel ${step.value}`;
  }
  if (step.navigates) {
    out.expectUnloadPage = true;
  }
  return out;
}

registry.category("web_tour.tours").add("vendor_price_increase_flow", {
  url: "/odoo/action-vendor_price_increase.vendor_price_increase_action",
  steps: () => steps.filter((s) => !s.videoOnly).map(toTourStep),
});
