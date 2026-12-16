{
    "name": "Sale & Purchase Late Order Notifications",
    "version": "18.0.1.4.0",
    "category": "Sales/Purchases",
    "summary": "Get notifications for late sale and purchase orders",
    "description": """
        This module adds functionality to notify users about late sale and purchase orders.
        It creates activities (To-Dos) for orders that are past their configured late
        threshold, and re-creates them on a configurable cadence: once a reminder is
        marked Done, a new one is scheduled after a configurable cooldown if the order
        is still late, so a persistently-late order keeps reminding the user instead of
        firing only once.

        A purchase order can be marked as having no arrival date promised by the vendor.
        Its expected arrival is then only an estimate: the order is never late, and a date
        can be requested instead, through an activity or an email to the vendor.

        A sales order, or some of its lines, can be marked as having no delivery date
        promised to the customer. Those lines are never late, and ticking the last late
        line removes the open reminder.

        Optionally, the daily check also removes the open reminders of the orders that are
        no longer late: completed, rescheduled, cancelled or with no date promised.
    """,
    "author": "Bemade",
    "website": "https://www.bemade.org",
    "depends": [
        "purchase",
        "sale",
        "mail",
    ],
    "data": [
        "data/mail_template_data.xml",
        "views/sale_views.xml",
        "views/purchase_views.xml",
        "views/res_config_settings_views.xml",
        "views/res_partner_views.xml",
        "data/ir_cron.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
    "license": "LGPL-3",
}
