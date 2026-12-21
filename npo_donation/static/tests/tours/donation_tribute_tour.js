import {registry} from "@web/core/registry";

/**
 * On a donation entered in Odoo, a user records who it honours.
 */
registry.category("web_tour.tours").add("npo_donation_tribute_tour", {
    steps: () => [
        {
            // Odoo 19 renders selections with its SelectMenu, not a native select.
            trigger: ".o_form_view .o_field_widget[name='tribute_type'] .o_select_menu_toggler",
            content: "Open the kinds of tribute",
            run: "click",
        },
        {
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(honour)",
            content: "Choose « In honour of »",
            run: "click",
        },
        {
            trigger: ".o_form_view .o_field_widget[name='tribute_name'] input",
            content: "Name the person honoured, shown once a tribute is chosen",
            run: "edit Sam Roe",
        },
        {
            trigger: ".o_form_button_save",
            content: "Save the donation",
            run: "click",
        },
        {
            // The stored values are asserted in Python.
            trigger: ".o_form_view:not(:has(.o_form_button_save:visible))",
            content: "The tribute is saved",
        },
    ],
});
