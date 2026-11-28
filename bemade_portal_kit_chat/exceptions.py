# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5587: the chat's user-facing refusal."""
from odoo.exceptions import UserError


class PkChatRefused(UserError):
    """A post the consumer refuses (``portal.kit._pk_chat_check_post``).

    Raise it with an ALREADY-TRANSLATED message meant for the poster: it is
    the only refusal whose text reaches the portal (the kit route's
    ``{error: 'refused', message}``, 422); Discuss shows it in its error
    dialog. Any other exception (an ``AccessError`` included) stays a
    generic « forbidden » with no message."""
