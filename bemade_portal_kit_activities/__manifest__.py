# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
{
    'name': 'Bemade Portal Kit: To-dos',
    'version': '19.0.1.9.0',
    'category': 'Website/Portal',
    'summary': "The user's to-dos (mail.activity) in the portal app: a list with tabs, "
               'cards to edit, finish or delete them, a create form, an e-mail and a phone notification '
               'that open the card.',
    'description': """
Bemade Portal Kit: To-dos
=========================

The user's to-dos (``mail.activity``) in the portal app: « To-dos » under
« More » (a consumer may move it to a tab like any ``pk_nav`` entry), a
list with the tabs All / Overdue / Today / Upcoming and their counts, one
card per to-do (edit in place, mark done with an optional comment, delete;
both with « Undo »), « New to-do », a badge with the overdue and today count on
the nav entry and on the installed app's icon, and an e-mail (and, with
the phone switch on, a phone notification) to a portal assignee that
opens the to-do's card in the app.

The to-dos are OFF until a consumer turns them on for its app (and only
while the kit's switch is on, unless the app is registered
``'standalone': True``: kit 1.24, ``portal.kit._pk_app_live``). Who sees
which to-dos, who may act and to whom one may be assigned are the
consumer's policy (hooks); the defaults keep each user to their own.

Dates (the list, the card's due date and « Created on », the e-mail and the
phone notification) are in the user's language, « 4 déc. 2026 » (kit 1.25,
``pk_format_date``).

Files (kit 1.26, task 5691): the card page lists the to-do's files (its
own and its ``attachment_ids``) with the kit's ``pk_attachments``:
whoever may open the card downloads them, whoever may act on it
(``_pk_activity_can_act``) adds and deletes them (with « Undo »). The addon
registers ``mail.activity`` in ``_pk_attachment_specs`` (the kit's routes
``/my/app/attachment/mail.activity/<id>/...``, 404 while the to-dos are
off). A list row shows a paperclip chip with the number of files
(``data-pk-activity-files``), counted once for the whole list. The list's
quick edit (a row's pencil) has the same files block for an actor; its
forms come back to the list with ``pk_activity_open=<id>``, that row's
quick edit open again and its chip up to date.

Completed (task 1874, 1.9): a « Completed » tab after Upcoming (no
count, no « Add »; the five tabs scroll sideways on a phone, the selected
one in view) lists the user's done to-dos, the newest done first, 30 at a time
(« Show more »): the done date, who completed it, the record it was on,
the comment and the files (those Odoo moved to the done message). Read-only;
« Undo » while the « Done » toast's undo lives. Never wider than before: in
the user's ``_pk_activity_view_domain``, done, and assigned to or completed
by them (``portal.kit.pk_activity_done_domain``). « Done » records who
completed it and its message (``mail.activity.pk_done_user_id`` /
``pk_done_message_id``); the 1.9 upgrade backfills them. A deleted to-do
is gone for good and never shows.

Postpone (task 5690): « Postpone » next to « Done » (a list row and the
card page, for whoever may act on it) opens a sheet: « Tomorrow », « In a
week » (both from the user's today, in their time zone) or « Pick a date »
(not in the past). The toast « To-do postponed to <date>. » carries
« Undo », which puts the previous due date back.

Hooks (``portal.kit``, extend with ``super()``)
-----------------------------------------------
* ``_pk_activities_enabled(app)``: the to-dos are on for ``app``.
  Default: the app's registration ``_pk_apps()[app]['activities']``
  (``'activities': True``).
* ``_pk_activities_for_user(user, app)`` (task 5731, kit 1.29): the
  per-user switch, in ``app`` (the user's served app, with the to-dos on).
  Default: True. Return False to keep the to-dos away from some users of
  an app: for them the pages, the card and the new to-do page answer 404,
  the badge counts none, the « To-dos » entry hides itself (its
  ``requires`` reads the viewing user, ``ctx['pk_user']``), no to-do e-mail
  goes to them and they cannot act or assign. E.g. the club's staff only::

      @api.model
      def _pk_activities_for_user(self, user, app):
          if app == 'myapp' and not user._myapp_is_staff():
              return False
          return super()._pk_activities_for_user(user, app)

  Override this hook, not ``_pk_activities_on_for(user)`` (the accessor
  every gate reads: the served app, its to-dos on, then this hook), and
  do not re-declare the « To-dos » entry for a per-user gate.
* ``_pk_activity_domain(user)``: the domain of the to-dos ``user`` sees
  in the list (the tabs, the counts, the badge). Per user, never cached.
  Default: ``[('user_id', '=', user.id)]``, the user's own. A consumer
  widens it (e.g. a team's to-dos).
* ``_pk_activity_view_domain(user)``: the domain of the to-dos ``user``
  may OPEN (the card, « Done », « Delete », the undo, the e-mail's
  link), when wider than the list (e.g. a colleague's to-do on a record
  of the user's team). Acting still goes through ``_pk_activity_can_act``.
  Default: ``_pk_activity_domain(user)``. ``pk_activity_get(id, user)``
  is the accessor that applies it, not an extension point: override this
  hook instead.
* ``_pk_activity_can_act(activity)`` (the kit's hook): who may edit, finish
  or delete it. This addon's default, in an app with the to-dos on: its
  assignee or its creator, else ``super()`` (the kit: the write right).
* ``_pk_activity_assignable_users(activity)`` (the kit's hook): the users a
  to-do may go to (reassign, the create form; ``activity`` is empty on the
  create form). This addon's default, for a SHARE (portal) user in an app
  with the to-dos on: themself only, so a portal user never sees the staff
  list; internal users keep ``super()``. Reassign shows only when the set
  holds someone else.
* ``_pk_activity_record_link(activity)``: ``{'url', 'label', 'icon'}`` or
  ``None``, the card's « linked record » row. Default: the record's
  ``access_url`` when it is a ``portal.mixin`` the user can read, else
  ``None``.
* ``_pk_activity_record_links(activity)``: the card's linked records, a
  list of such links in order (e.g. a player and their injury; ``url``
  False: plain text). The card page shows them all under « Linked to »,
  a list row the first only. Default: ``_pk_activity_record_link``'s one
  link, if any.
* ``_pk_activity_create_on(user, model, res_id)``: the record a new to-do
  attaches to, or ``None`` to refuse. No ``model``: the user's own partner
  (a personal to-do). With a ``model``: ``None`` unless a consumer allows
  it. Every new to-do is the To-Do type (``mail.mail_activity_data_todo``).

Routes (``auth='user'``; 404 while the to-dos are off for the viewer's app)
---------------------------------------------------------------------------
* ``GET /my/app/activities?tab=all|overdue|today|upcoming``: the list;
* ``GET /my/app/activities/<id>``: the card (the e-mail's link); a to-do
  outside the viewer's view domain answers 404;
* ``GET /my/app/activities/new?model=&res_id=&return_url=``: the create
  form; ``POST /my/app/activities/create`` (``summary``, ``date_deadline``,
  ``user_id``, ``note``, ``model``, ``res_id``, ``return_url``): a past
  date, an assignee outside the set or a refused record is refused; a
  to-do for oneself sends no e-mail (``mail_activity_quick_update``). A
  create that carries a safe ``return_url`` lands back there (a record's
  page); without one (the list's « New to-do ») it opens the new card;
* ``POST /my/app/activities/<id>/done`` (``feedback``, optional):
  ``action_feedback``, with « Undo »; 403 for a non-actor;
* ``POST /my/app/activities/<id>/delete``: deleted, with « Undo »
  (``_pk_offer_undo``);
* ``POST /my/app/activities/<id>/postpone`` (``when`` = ``tomorrow`` |
  ``week`` | ``date``, with ``date``; ``return_url``): the new due date,
  with « Undo »; 403 for a non-actor, a past or missing date comes back as
  an error toast;
* ``POST /my/app/activities/restore/<token>``: the undo. After a postpone,
  the previous due date (back on the page the toast was on). After a delete,
  the to-do again with the same fields and its files (detached by the
  delete, purged by the kit's cron if not undone), quietly (no e-mail);
  after a done,
  the same to-do open again with its attachments, and the done message
  (and any to-do it chained) removed; only for someone who may act on it.
  A token is the user's session's, single-use, for 15 minutes;
* ``GET /my/app/activities/count``: ``{count}`` (overdue + today), JSON,
  never cached: the live badge;
* the inline edits use the kit's ``POST /my/app/save/mail.activity/<id>``
  (``pk_activity_save_spec``: summary, due date, note, assignee).

The POST routes take the CSRF token and answer a redirect (the kit's form
guard, fetch mode) with a toast; a refusal comes back as an error toast.

UI
--
« To-dos » (``pk_nav`` key ``pk_activities``, placement ``plus``) with a
live badge (``data-pk-activity-badge``, overdue + today) on the rail, the
tabs and « More ». The list (``pk_page_tabs``: counts per tab) holds one
edit card per to-do: its head (``pk_link_row`` + ``pk_card_icons``: the
state chip, the trash while editing, the pencil) is a read fragment
(``mail.activity:<id>:head``); the lazy edit view holds
``pk_field_autosave`` fields for the summary, the due date (no new date in
the past), the note and, when allowed, the assignee; « Done » opens the
done sheet (an optional comment). The card page adds the note, the linked
records, who created it (« Created automatically » for the system's) and
the creation date, then its files. A non-actor sees a read-only card. The pages are
``pk_activity_page_list``, ``pk_activity_page_card`` and
``pk_activity_page_new`` (a consumer re-declares them to move them).

Script ``pk_activities.js``: the done, delete and postpone sheets post for
the card that opened them (``data-pk-activity-done`` /
``data-pk-activity-delete`` / ``data-pk-activity-postpone``). The postpone
sheet is in ``pk_activity_sheets``: a page that renders the cards with
those sheets gets it (``postpone_return_url``: where a postpone lands,
default ``return_url``).

Notifications (e-mail and phone)
--------------------------------
A notification kind ``activity.assigned`` (« To-dos assigned to me »,
« Each » or « Never »; kit 1.17), with a phone switch (``'push': True``,
kit 1.18). When a to-do goes to a PORTAL user whose
app has the to-dos on (created for them, or reassigned), the kit sends its
own short e-mail instead of Odoo's « assigned to you » one: the same
subject, who assigned it, the due date, the note and one button to
``/my/app/activities/<id>``. « Never »: no e-mail at all. Internal users,
and portal users outside such an app, keep Odoo's e-mail; Odoo still makes
the assignee a follower of the record.

Phone (Web Push, task 5647): in mode « Each », when push is available
(``portal.kit._pk_push_available()``, true with ``bemade_portal_kit_pwa``
and the kit's switch on; no dependency on that addon) and the assignee's
phone switch of the kind is on (« Settings › Notifications »), one
notification goes to each of their registered devices: the to-do's
summary as the title (its type's name when blank), « From <assigner> ·
due <date> » as the text, in their language, the app's icon, one tag per
to-do (a reassignment replaces it); a tap opens
``/my/app/activities/<id>``. The note never shows on the lock screen.
« Never », the switch off, no device or no push: no notification; the
e-mail is unchanged. At install and on upgrade to 1.1, the users who
already get phone notifications (a device and another kind's phone switch
on) get this switch on (``portal.kit._pk_activity_push_backfill()``);
the others turn it on in « Settings » (the first « turn on » switches on
every phone kind of the app).

Access
------
No access right and no record rule is added on ``mail.activity``: every
read goes through ``sudo()`` with ``_pk_activity_domain`` (or
``_pk_activity_view_domain`` for one to-do), every write
through ``sudo()`` after ``_pk_activity_can_act``. Record rules of
different groups add up, so a generic portal rule would widen a
consumer's own rules. Another user's to-do never shows; its card answers
404.
""",
    'author': 'Bemade Inc.',
    'maintainers': ['dureposd'],
    'website': 'https://www.bemade.org',
    'license': 'LGPL-3',
    'depends': ['bemade_portal_kit', 'mail'],
    'data': [
        'data/mail_templates.xml',
        'views/pk_activity_templates.xml',
    ],
    'assets': {
        # Task 5585: the kit's slim shell bundle (app pages only).
        'bemade_portal_kit.assets_shell': [
            'bemade_portal_kit_activities/static/src/scss/pk_activities.scss',
            'bemade_portal_kit_activities/static/src/js/pk_activities.js',
        ],
        'web.assets_unit_tests_setup': [
            'bemade_portal_kit_activities/static/src/js/pk_activities.js',
        ],
        'web.assets_unit_tests': [
            'bemade_portal_kit_activities/static/tests/*.test.js',
        ],
        'web.assets_tests': [
            'bemade_portal_kit_activities/static/tests/tours/*.js',
        ],
    },
    'pre_init_hook': 'pre_init_hook',
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
