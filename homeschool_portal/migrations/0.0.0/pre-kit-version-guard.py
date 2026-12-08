# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Stop an upgrade of homeschool_portal over a kit older than its code needs.

The homeschool app declares its entries per app (``app=``, ``_pk_apps()``),
which needs ``bemade_portal_kit`` 19.0.1.15.0 or later (``PK_MIN_VERSION``).
``-u homeschool_portal`` alone never upgrades the kit; a ``0.0.0`` script runs on
every upgrade of this module, first among its pre-migrations, and stops the run
before anything is written, naming the command that does it right (upgrade the
kit in the same run). Not run on a fresh install; a database without the kit
(it is installed in the same run) is never blocked.

Kit task 5585 made the minimum the slim shell's, 19.0.1.21.0
(``PK_SHELL_MIN_VERSION``): ``portal.scss`` is listed in
``bemade_portal_kit.assets_shell``, which older kits do not load.

Task 139 (dates, kit tasks 5696 / 5703): the minimum is 19.0.1.27.0. The pages show
their dates with the kit's render helper ``pk_date`` (``pk_render_helpers``), which
older kits do not have: a template would fail on it.
"""
from odoo.addons.bemade_portal_kit.tools.version_guard import require_kit

# Task 139: pk_date / pk_format_date (kit 1.25), pk_datetime in the helpers (kit 1.27).
HS_KIT_MIN_VERSION = '19.0.1.27.0'


def migrate(cr, version):
    require_kit(cr, HS_KIT_MIN_VERSION, caller='homeschool_portal')
