# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691: a to-do's files on its card (kit 1.26's ``pk_attachments``).

Acceptance criteria:

* UC-F1 An actor (``_pk_activity_can_act``) sees « Files » on the card page
  with « Add a file » and a trash per file; uploads a file (listed with its
  size), downloads it, deletes it and the undo brings it back.
* UC-F2 A viewer who may open the card (``_pk_activity_view_domain``) but
  not act downloads the files; the card shows no upload form and no trash;
  the upload and the delete answer 404.
* UC-F3 Someone who cannot open the card gets 404 on every attachment URL
  of the to-do (download, upload, delete); so does everyone while the
  to-dos are off for their app.
* UC-F4 A list row shows « 📎 N » (the paperclip chip, ``data-pk-activity-
  files``) when the to-do has files (its own and its ``attachment_ids``,
  a file in both counted once), none without; the counts are computed once
  for the whole list (one ``pk_attachment_counts`` call, whatever the
  number of rows).
* UC-F5 Undoing a deleted to-do brings its files back on the re-created
  to-do (its own file re-pointed, an m2m-linked file of another record
  linked again); until then the own file is detached (unreadable, purged
  by the cron after the window).
* UC-F6 At a phone width (390 px), in French, as the assignee: pick a file
  → « Fichier joint. », listed with « 20 o », its link downloads it, the
  trash removes it, « Annuler » restores it; as a viewer: no upload, no
  trash (tours).
* UC-F7 (review round 1) The list's quick edit (the pencil on a row) shows
  the same files block to an actor (« Add a file », a trash per file), its
  files fetched once for the whole list (one ``pk_attachments_by_record``
  call); a viewer (no act) has no quick edit, so no files block. Its forms
  come back to the list with ``pk_activity_open=<id>``: that row's quick
  edit opens on load (``data-pk-edit-open-on-load``) and its 📎 chip shows
  the new count. At a phone width (360 px), in French: pencil → add a file
  → listed, 📎 1, the quick edit open → trash → « Annuler » → back (tour).
Synthetic users and files only.
"""
import re
from unittest.mock import patch
from urllib.parse import urlsplit

from odoo.tests import HttpCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_frontend_langs
from odoo.addons.bemade_portal_kit.tools import PK_DETACHED_MODEL

from .common import enter, make_todo, pk_activity_people, pk_activity_shell, post

URL = '/my/app/attachment/mail.activity/%s'


def _blake_sees_avery(kit, user):
    """The view domain of a consumer whose Blake may open Avery's to-dos."""
    if user.login == 'pka_blake':
        return ['|', ('user_id', '=', user.id), ('user_id.login', '=', 'pka_avery')]
    return [('user_id', '=', user.id)]


@tagged('post_install', '-at_install')
class TestPkActivityAttachments(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_CA'], overwrite=True)
        pk_activity_people(cls)
        cls.household = cls.env['res.partner'].create({'name': 'Synthetic Household Files'})

    def setUp(self):
        super().setUp()
        self.todo = make_todo(self.env, self.avery, 2, 'Synthetic files to-do', record=self.household,
                              creator=self.dana)

    def _shell(self, **kw):
        enter(self, pk_activity_shell(self.env, view_domain=_blake_sees_avery, **kw))

    def _att(self, name, raw, record):
        return self.env['ir.attachment'].sudo().create({
            'name': name, 'raw': raw, 'res_model': record._name, 'res_id': record.id})

    def _files(self, activity=None):
        return self.env['portal.kit'].pk_attachments_of(activity or self.todo)

    def _page(self, url, login):
        self.authenticate(login, login)
        res = self.url_open(url)
        self.assertEqual(res.status_code, 200, res.text[:300])
        return res.text

    # UC-F1
    def test_actor_full_cycle(self):
        self._shell()
        card = self._page('/my/app/activities/%s' % self.todo.id, 'pka_avery')
        self.assertIn('data-pk-attachments="mail.activity:%s"' % self.todo.id, card)
        self.assertIn('data-pk-attachment-upload="1"', card)
        self.assertIn('No files.', card)
        res = self._upload('pka_avery', 'synthetic-note.txt', b'synthetic note')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/activities/%s' % self.todo.id)
        note = self._files()
        self.assertEqual(note.mapped('name'), ['synthetic-note.txt'])
        card = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="File attached."', card)
        self.assertIn('data-pk-attachment-download="%s"' % note.id, card)
        self.assertIn('data-pk-attachment-delete="%s"' % note.id, card)
        self.assertIn('<span data-pk-attachment-size="1">14 B</span>', card)
        self.assertEqual(self.url_open(URL % self.todo.id + '/%s' % note.id).content, b'synthetic note')
        res = post(self, URL % self.todo.id + '/%s/delete' % note.id, 'pka_avery',
                   return_url='/my/app/activities/%s' % self.todo.id)
        self.assertEqual(res.status_code, 303)
        self.assertFalse(self._files())
        card = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="File deleted."', card)
        undo = re.search(r'action="([^"]*/my/app/attachment/restore/\w+)"', card).group(1)
        res = post(self, undo, 'pka_avery')
        self.assertEqual(self._files(), note)

    def _upload(self, login, name, raw):
        self.authenticate(login, login)
        return self.url_open(URL % self.todo.id + '/upload', data={
            'csrf_token': pk_csrf(self, '/my/app/more'),
            'return_url': '/my/app/activities/%s' % self.todo.id,
        }, files={'attachment': (name, raw, 'text/plain')}, allow_redirects=False)

    # UC-F2
    @mute_logger('odoo.http')
    def test_viewer_downloads_only(self):
        self._shell()
        att = self._att('synthetic-viewer.txt', b'viewer bytes', self.todo)
        card = self._page('/my/app/activities/%s' % self.todo.id, 'pka_blake')
        self.assertIn('data-pk-attachment-download="%s"' % att.id, card)
        self.assertNotIn('data-pk-attachment-upload', card)
        self.assertNotIn('data-pk-attachment-delete', card)
        self.assertEqual(self.url_open(URL % self.todo.id + '/%s' % att.id).content, b'viewer bytes')
        self.assertEqual(self._upload('pka_blake', 'x.txt', b'x').status_code, 404)
        res = post(self, URL % self.todo.id + '/%s/delete' % att.id, 'pka_blake')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self._files(), att)

    # UC-F3
    @mute_logger('odoo.http')
    def test_stranger_and_off_404(self):
        att = self._att('synthetic-hidden.txt', b'hidden', self.todo)
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_blake', 'pka_blake')
        self.assertEqual(self.url_open(URL % self.todo.id + '/%s' % att.id).status_code, 404)
        self.assertEqual(self._upload('pka_blake', 'x.txt', b'x').status_code, 404)
        self.assertEqual(post(self, URL % self.todo.id + '/%s/delete' % att.id, 'pka_blake').status_code, 404)
        self.assertEqual(self._files(), att)

    @mute_logger('odoo.http')
    def test_off_404(self):
        att = self._att('synthetic-off.txt', b'off', self.todo)
        enter(self, pk_activity_shell(self.env, enabled=False))
        self.authenticate('pka_avery', 'pka_avery')
        self.assertEqual(self.url_open(URL % self.todo.id + '/%s' % att.id).status_code, 404)
        self.assertEqual(self._upload('pka_avery', 'x.txt', b'x').status_code, 404)

    # UC-F4
    def test_list_chip(self):
        self._shell()
        other = make_todo(self.env, self.avery, 3, 'Synthetic second to-do', record=self.household)
        bare = make_todo(self.env, self.avery, 4, 'Synthetic bare to-do', record=self.household)
        self._att('one.txt', b'1', self.todo)
        both = self._att('two.txt', b'2', self.todo)
        self.todo.sudo().attachment_ids = both
        foreign = self._att('foreign.txt', b'3', self.household)
        other.sudo().attachment_ids = foreign
        kit_cls = type(self.env['portal.kit'])
        calls = []
        original = kit_cls.pk_attachment_counts

        def counting(kit, records):
            calls.append(len(records))
            return original(kit, records)
        with patch.object(kit_cls, 'pk_attachment_counts', counting):
            listing = self._page('/my/app/activities', 'pka_avery')
        self.assertEqual(len(calls), 1, calls)
        self.assertGreaterEqual(calls[0], 3)
        self.assertRegex(listing, r'data-pk-activity="%s"[\s\S]*?data-pk-activity-files="2"' % self.todo.id)
        self.assertRegex(listing, r'data-pk-activity="%s"[\s\S]*?data-pk-activity-files="1"' % other.id)
        row = re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % bare.id, listing).group(0)
        self.assertNotIn('data-pk-activity-files=', row)
        # The card page itself shows the section, not the chip.
        card = self._page('/my/app/activities/%s' % self.todo.id, 'pka_avery')
        self.assertNotIn('data-pk-activity-files=', card)

    # UC-F5
    def test_undo_delete_keeps_files(self):
        self._shell()
        own = self._att('own.txt', b'own', self.todo)
        foreign = self._att('foreign.txt', b'foreign', self.household)
        self.todo.sudo().attachment_ids = foreign
        old_id = self.todo.id
        res = post(self, '/my/app/activities/%s/delete' % old_id, 'pka_avery', return_url='/my/app/activities')
        self.assertEqual(res.status_code, 303)
        self.assertFalse(self.todo.exists())
        self.assertEqual(own.res_model, PK_DETACHED_MODEL)
        self.assertEqual(foreign.res_model, 'res.partner')
        page = self.url_open(res.headers['Location']).text
        undo = re.search(r'action="([^"]*/my/app/activities/restore/\w+)"', page).group(1)
        post(self, undo, 'pka_avery')
        restored = self.env['mail.activity'].sudo().search([('summary', '=', 'Synthetic files to-do')])
        self.assertEqual(len(restored), 1)
        self.assertNotEqual(restored.id, old_id)
        self.assertEqual((own.res_model, own.res_id), ('mail.activity', restored.id))
        self.assertEqual(restored.attachment_ids, foreign)
        self.assertEqual(self._files(restored), own | foreign)

    # UC-F6
    def test_phone_tour_actor_french(self):
        self._shell()
        self.avery.lang = 'fr_CA'
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.start_tour('/my/app/activities/%s' % self.todo.id, 'pk_activity_attachments_actor', login='pka_avery',
                        cookies={'frontend_lang': 'fr_CA'})
        self.assertEqual(self._files().mapped('name'), ['synthetic-tour.txt'])

    def test_phone_tour_viewer(self):
        self._shell()
        self._att('synthetic-viewer.txt', b'viewer', self.todo)
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.start_tour('/my/app/activities/%s' % self.todo.id, 'pk_activity_attachments_viewer', login='pka_blake')

    # UC-F7
    def test_list_quick_edit_files(self):
        self._shell()
        other = make_todo(self.env, self.avery, 3, 'Synthetic second to-do', record=self.household)
        seen = make_todo(self.env, self.blake, 4, 'Synthetic viewer to-do', record=self.household)
        att = self._att('synthetic-quick.txt', b'quick', self.todo)
        kit_cls = type(self.env['portal.kit'])
        calls = []
        original = kit_cls.pk_attachments_by_record

        def counting(kit, records):
            calls.append(len(records))
            return original(kit, records)
        with patch.object(kit_cls, 'pk_attachments_by_record', counting):
            listing = self._page('/my/app/activities?tab=all', 'pka_avery')
        self.assertEqual(len(calls), 1, calls)
        row = re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % self.todo.id, listing).group(0)
        edit = row[row.index('data-pk-edit-view="edit"'):]
        self.assertIn('data-pk-attachments="mail.activity:%s"' % self.todo.id, edit)
        self.assertIn('data-pk-attachment-upload="1"', edit)
        self.assertIn('data-pk-attachment-delete="%s"' % att.id, edit)
        back = '/my/app/activities?tab=all&amp;pk_activity_open=%s' % self.todo.id
        self.assertIn('name="return_url" value="%s"' % back, edit)
        self.assertNotIn('data-pk-edit-open-on-load', row)
        row = re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % other.id, listing).group(0)
        self.assertIn('No files.', row)
        # Blake's list: his own to-do's quick edit has the block too.
        listing = self._page('/my/app/activities', 'pka_blake')
        self.assertIn('data-pk-attachments="mail.activity:%s"' % seen.id,
                      re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % seen.id, listing).group(0))
        # An upload from the quick edit comes back to the list, that row open.
        self.authenticate('pka_avery', 'pka_avery')
        res = self.url_open(URL % self.todo.id + '/upload', data={
            'csrf_token': pk_csrf(self, '/my/app/more'),
            'return_url': '/my/app/activities?tab=all&pk_activity_open=%s' % self.todo.id,
        }, files={'attachment': ('synthetic-quick-2.txt', b'two', 'text/plain')}, allow_redirects=False)
        self.assertEqual(res.status_code, 303, res.text)
        self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/activities')
        listing = self.url_open(res.headers['Location']).text
        row = re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % self.todo.id, listing).group(0)
        self.assertIn('data-pk-edit-open-on-load="1"', row)
        self.assertIn('data-pk-activity-files="2"', row)
        self.assertIn('synthetic-quick-2.txt', row)
        row = re.search(r'data-pk-activity="%s"[\s\S]*?</article>' % other.id, listing).group(0)
        self.assertNotIn('data-pk-edit-open-on-load', row)

    def test_phone_tour_list_quick_edit(self):
        self._shell()
        self.avery.lang = 'fr_CA'
        self.browser_size = '360x780'
        self.touch_enabled = True
        self.start_tour('/my/app/activities', 'pk_activity_attachments_quick_edit', login='pka_avery',
                        cookies={'frontend_lang': 'fr_CA'})
        self.assertEqual(self._files().mapped('name'), ['synthetic-quick-tour.txt'])
