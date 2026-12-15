# Overview

Lets each internal user hide the app icons they never use from their Odoo Enterprise
home screen. It is a display preference, not access control.

- **Preferences › Home Screen** lists the top-level apps the user can open, each with
  a show/hide toggle, and a **Show all** button.
- Only the icon grid changes. Typing on the home screen still finds hidden apps, they
  still open from their URL, and access rights, groups and record rules are untouched.
- Apps the user gains access to later are shown by default.
- Users with the **Access Rights** role can view and change any user's hidden apps
  from the user form (**Home Screen** tab), and see them in the **Hidden Apps**
  column of the users list. Changes reach the user's open tabs at once, over the bus.
- Drag-and-drop reordering of the visible icons keeps working; the order still lives
  in Odoo's own `homemenu_config` setting.

## Technical notes

- One `res.users.home.menu.app` line per user and top-level app the user can open.
  Lines are kept in sync on install, on user creation, on group changes and when the
  web client loads (`session_info`, skipped on a read-only cursor).
- The web client gets the hidden menu ids in `session.home_menu_hidden_menu_ids`, and
  updates on the `web_enterprise_home_menu_hide/hidden` bus notification.
- A user's own-record write is limited to the `visible` toggle of their own lines,
  because base `res.users.write` runs self-writeable fields as superuser.

# Change Log

## 18.0.1.0.0

First version.
