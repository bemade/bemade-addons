from . import models


def post_init_hook(env):
    env["res.users"].with_context(active_test=True).search([])._home_menu_sync_apps()
