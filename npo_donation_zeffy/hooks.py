# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).


def post_init_hook(env):
    """Payments synchronized before this module was installed become donations."""
    env["zeffy.payment"]._npo_sync_all_donations()
