# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = 'res.users'

    # Task 1839 (fitcrew): the chime of a new message in the app (the
    # bubble's switch, written through the kit's /my/app/pref). On by
    # default; the toast shows either way.
    pk_chat_sound = fields.Boolean(
        string="New message sound",
        default=True,
        copy=False,
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['pk_chat_sound']

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + ['pk_chat_sound']
