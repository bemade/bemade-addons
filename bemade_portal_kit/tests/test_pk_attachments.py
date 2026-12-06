# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691 (kit 1.26): a record's files in the app (``pk_attachments``,
``_pk_attachment_specs``, the ``/my/app/attachment/...`` routes).

Acceptance criteria (a synthetic spec on ``res.partner``: Vera views,
Ezra views and edits, Sam is a stranger):

* UC-AT1 A model the hook does not register answers 404 on every route
  (upload, download, delete), whoever asks.
* UC-AT2 A stranger (``can_view`` False) gets 404 on the download, the
  upload and the delete; nothing is created or detached.
* UC-AT3 A viewer (``can_view``, not ``can_edit``) downloads a file; the
  upload and the delete answer 404; its view says ``can_edit`` False (the
  card page's markup, no upload form and no trash: the to-dos' tests).
* UC-AT4 An actor uploads (multipart, several files at once), each file is
  listed with its size and date, downloads it (its bytes, as an attachment)
  and deletes it: the file leaves the list, the toast offers « Undo », the
  undo puts it back exactly (same id, same record). A file of another
  record is never downloadable through this record's URL.
* UC-AT5 A file over the spec's ``max_bytes`` (default 10 MB) refuses the
  upload: the error toast « The file is too large (10 MB maximum). » (« Le
  fichier est trop volumineux (10 Mo maximum). » in French), nothing
  created.
* UC-AT6 A detached file is unreadable outside the superuser (an internal
  administrator's read fails), absent from the record's attachments and
  from its many2many field; ``pk_attachment_reattach`` restores both the
  owner and the many2many link (an m2m-linked file of another record is only
  unlinked, never parked).
* UC-AT7 The purge cron deletes only the detached files older than the
  keep window; a recent detached file and the attached ones stay.
* UC-AT8 ``pk_attachment_counts`` counts a list's files in a constant
  number of queries (own + many2many, a file in both counted once).
* UC-AT9 ``pk_file_size``: « 512 B », « 2.0 KB », « 3.0 MB »; in French
  « 2,0 Ko ».
* UC-AT10 The undo token is single-use and the user's own.
* UC-AT11 The style guide shows the component (« Files »): two synthetic
  rows with their size, a trash each, « Add a file » and the cap's hint.
Synthetic users and files only.
"""
import re
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools.misc import mute_logger

from ..tools import PK_ATTACHMENT_MAX, PK_DETACHED_MODEL, pk_file_size
from .common import pk_csrf, pk_frontend_langs, pk_hook, pk_kit_shell

BASE = '/my/app/attachment/res.partner/%s'


@tagged('post_install', '-at_install')
class TestPkAttachments(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module']._load_module_terms(['bemade_portal_kit'], ['fr_CA'], overwrite=True)
        groups = 'base.group_portal'
        cls.vera = new_test_user(cls.env, login='pk_at_vera', groups=groups, name='Vera Viewerperson')
        cls.ezra = new_test_user(cls.env, login='pk_at_ezra', groups=groups, name='Ezra Editorperson')
        cls.sam = new_test_user(cls.env, login='pk_at_sam', groups=groups, name='Sam Strangerperson')
        cls.admin_user = new_test_user(cls.env, login='pk_at_admin', groups='base.group_system',
                                       name='Ada Adminperson')
        cls.folder = cls.env['res.partner'].create({'name': 'Synthetic Folder AT'})
        cls.other = cls.env['res.partner'].create({'name': 'Synthetic Other AT'})

    def setUp(self):
        super().setUp()
        self.file = self._att('synthetic-a.txt', b'synthetic bytes A', self.folder)
        self.foreign = self._att('synthetic-other.txt', b'other bytes', self.other)
        self.max_bytes = None
        stack = pk_kit_shell(self.env)
        stack.__enter__()
        self.addCleanup(stack.__exit__, None, None, None)
        specs = pk_hook(self.env, '_pk_attachment_specs', lambda _orig: {'res.partner': self._spec()})
        specs.__enter__()
        self.addCleanup(specs.__exit__, None, None, None)

    def _spec(self):
        case = self
        spec = {
            'can_view': lambda record, user: record == case.folder and user in (case.vera | case.ezra),
            'can_edit': lambda record, user: user == case.ezra,
        }
        if self.max_bytes:
            spec['max_bytes'] = self.max_bytes
        return spec

    def _att(self, name, raw, record):
        return self.env['ir.attachment'].sudo().create({
            'name': name, 'raw': raw, 'res_model': record._name, 'res_id': record.id})

    def _files(self, record=None):
        return self.env['portal.kit'].pk_attachments_of(record or self.folder)

    def _login(self, login):
        self.authenticate(login, login)
        return pk_csrf(self, '/my/app/more')

    def _post(self, url, login, files=None, **data):
        data['csrf_token'] = self._login(login) if login else pk_csrf(self, '/my/app/more')
        return self.url_open(url, data=data, files=files, allow_redirects=False)

    def _view(self, login, record=None):
        """The component's view for ``login`` (as the kit's card builds it)."""
        user = self.env['res.users'].search([('login', '=', login)])
        return self.env['portal.kit'].with_user(user).pk_attachment_view(
            (record or self.folder).with_user(user), return_url='/my/app/more')

    # UC-AT1
    @mute_logger('odoo.http')
    def test_unregistered_model_404(self):
        with pk_hook(self.env, '_pk_attachment_specs', lambda _orig: {}):
            self._login('pk_at_ezra')
            self.assertEqual(self.url_open(BASE % self.folder.id + '/%s' % self.file.id).status_code, 404)
            res = self._post(BASE % self.folder.id + '/upload', None,
                             files={'attachment': ('x.txt', b'x', 'text/plain')})
            self.assertEqual(res.status_code, 404)
            res = self._post(BASE % self.folder.id + '/%s/delete' % self.file.id, None)
            self.assertEqual(res.status_code, 404)
        self._login('pk_at_ezra')
        self.assertEqual(self.url_open('/my/app/attachment/res.users/%s/%s' % (
            self.ezra.id, self.file.id)).status_code, 404)
        self.assertEqual(self._files(), self.file)

    # UC-AT2
    @mute_logger('odoo.http')
    def test_stranger_404(self):
        self._login('pk_at_sam')
        self.assertEqual(self.url_open(BASE % self.folder.id + '/%s' % self.file.id).status_code, 404)
        res = self._post(BASE % self.folder.id + '/upload', None, files={'attachment': ('x.txt', b'x', 'text/plain')})
        self.assertEqual(res.status_code, 404)
        res = self._post(BASE % self.folder.id + '/%s/delete' % self.file.id, None)
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self._files(), self.file)

    # UC-AT3
    @mute_logger('odoo.http')
    def test_viewer_downloads_only(self):
        self._login('pk_at_vera')
        res = self.url_open(BASE % self.folder.id + '/%s' % self.file.id)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.content, b'synthetic bytes A')
        self.assertIn('attachment', res.headers.get('Content-Disposition', ''))
        res = self._post(BASE % self.folder.id + '/upload', None, files={'attachment': ('x.txt', b'x', 'text/plain')})
        self.assertEqual(res.status_code, 404)
        res = self._post(BASE % self.folder.id + '/%s/delete' % self.file.id, None)
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self._files(), self.file)
        view = self._view('pk_at_vera')
        self.assertFalse(view['can_edit'])
        self.assertEqual([item['id'] for item in view['items']], self.file.ids)

    # UC-AT4
    def test_actor_upload_download_delete_undo(self):
        res = self._post(BASE % self.folder.id + '/upload', 'pk_at_ezra', return_url='/my/app/more',
                         files=[('attachment', ('one.txt', b'synthetic one', 'text/plain')),
                                ('attachment', ('two.txt', b'synthetic two!', 'text/plain'))])
        self.assertEqual(res.status_code, 303, res.text)
        self.assertTrue(res.headers['Location'].endswith('/my/app/more'))
        page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="2 files attached."', page)
        files = self._files()
        self.assertEqual(sorted(files.mapped('name')), ['one.txt', 'synthetic-a.txt', 'two.txt'])
        one = files.filtered(lambda att: att.name == 'one.txt')
        self.assertEqual(one.create_uid, self.ezra)
        view = self._view('pk_at_ezra')
        self.assertTrue(view['can_edit'])
        item = next(item for item in view['items'] if item['id'] == one.id)
        self.assertEqual(item['size'], '13 B')
        self.assertTrue(item['date'])
        self.assertEqual(item['url'], BASE % self.folder.id + '/%s' % one.id)
        self.assertEqual(view['upload_url'], BASE % self.folder.id + '/upload')
        # Download.
        res = self.url_open(item['url'])
        self.assertEqual(res.content, b'synthetic one')
        # Another record's file through this record's URL: 404.
        with mute_logger('odoo.http'):
            self.assertEqual(self.url_open(BASE % self.folder.id + '/%s' % self.foreign.id).status_code, 404)
        # Delete, then undo.
        res = self._post(item['delete_url'], None, return_url='/my/app/more')
        self.assertEqual(res.status_code, 303)
        self.assertNotIn(one, self._files())
        page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="File deleted."', page)
        undo = re.search(r'action="([^"]*/my/app/attachment/restore/\w+)"', page).group(1)
        res = self._post(undo, None)
        self.assertEqual(res.status_code, 303)
        self.assertIn(one, self._files())
        self.assertEqual((one.res_model, one.res_id), ('res.partner', self.folder.id))
        # UC-AT10: single use.
        self.url_open(self._post(item['delete_url'], None).headers['Location'])
        self.assertNotIn(one, self._files())

    # UC-AT10
    def test_undo_is_the_users_own(self):
        """The token lives in the deleter's session: another user posting it
        restores nothing."""
        res = self._post(BASE % self.folder.id + '/%s/delete' % self.file.id, 'pk_at_ezra', return_url='/my/app/more')
        page = self.url_open(res.headers['Location']).text
        undo = re.search(r'action="([^"]*/my/app/attachment/restore/\w+)"', page).group(1)
        self.assertNotIn(self.file, self._files())
        res = self._post(undo, 'pk_at_vera')
        self.assertEqual(res.status_code, 303)
        self.assertNotIn(self.file, self._files())
        self.assertEqual(self.file.res_model, PK_DETACHED_MODEL)

    # UC-AT5
    def test_size_cap(self):
        self.assertEqual(self.env['portal.kit'].pk_attachment_spec('res.partner')['max_bytes'], PK_ATTACHMENT_MAX)
        self.assertEqual(PK_ATTACHMENT_MAX, 10 * 1024 * 1024)
        before = self.env['ir.attachment'].sudo().search_count([])
        res = self._post(BASE % self.folder.id + '/upload', 'pk_at_ezra', return_url='/my/app/more',
                         files={'attachment': ('big.bin', b'0' * (PK_ATTACHMENT_MAX + 1), 'application/octet-stream')})
        self.assertEqual(res.status_code, 303)
        page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="The file is too large (10 MB maximum)."', page)
        self.assertEqual(self.env['ir.attachment'].sudo().search_count([]), before)
        # A smaller cap of the spec: one file over it refuses them all.
        self.max_bytes = 5
        res = self._post(BASE % self.folder.id + '/upload', 'pk_at_ezra', return_url='/my/app/more',
                         files=[('attachment', ('ok.txt', b'1234', 'text/plain')),
                                ('attachment', ('big.txt', b'123456', 'text/plain'))])
        self.assertEqual(res.status_code, 303)
        self.assertEqual(self.env['ir.attachment'].sudo().search_count([]), before)
        self.max_bytes = None
        # French.
        self.assertEqual(self.env['portal.kit'].with_context(lang='fr_CA').pk_attachment_view(
            self.folder)['too_large'], 'Le fichier est trop volumineux (10 Mo maximum).')

    # UC-AT6
    def test_detached_file_hidden_and_reattached(self):
        kit = self.env['portal.kit']
        activity = self.env['mail.activity'].sudo().create({
            'res_model_id': self.env['ir.model']._get_id('res.partner'),
            'res_id': self.folder.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Synthetic AT activity',
            'user_id': self.ezra.id,
        })
        own = self._att('own.txt', b'own', activity)
        activity.attachment_ids = [Command.link(own.id), Command.link(self.foreign.id)]
        spec = {'can_view': lambda record, user: True, 'can_edit': lambda record, user: True,
                'fields': ('attachment_ids',)}
        with pk_hook(self.env, '_pk_attachment_specs', lambda _orig: {'mail.activity': spec}):
            self.assertEqual(kit.pk_attachments_of(activity), own | self.foreign)
            self.assertEqual(kit.pk_attachment_counts(activity), {activity.id: 2})
            payload = kit.pk_attachment_detach(activity, own | self.foreign)
            self.assertFalse(kit.pk_attachments_of(activity))
            self.assertFalse(activity.attachment_ids)
            self.assertEqual(own.res_model, PK_DETACHED_MODEL)
            # Only unlinked: another record's file is never parked.
            self.assertEqual(self.foreign.res_model, 'res.partner')
            with self.assertRaises(AccessError):
                own.with_user(self.admin_user).check_access('read')
            self.assertFalse(self.env['ir.attachment'].with_user(self.admin_user).search(
                [('id', '=', own.id)]))
            back = kit.pk_attachment_reattach(payload, activity)
            self.assertEqual(back, own | self.foreign)
            self.assertEqual((own.res_model, own.res_id), ('mail.activity', activity.id))
            self.assertEqual(activity.attachment_ids, own | self.foreign)

    # UC-AT7
    def test_purge_cron(self):
        kit = self.env['portal.kit']
        old = self._att('old.txt', b'old', self.folder)
        recent = self._att('recent.txt', b'recent', self.folder)
        kit.pk_attachment_detach(self.folder, old | recent)
        self.env.flush_all()
        self.env.cr.execute('UPDATE ir_attachment SET write_date = %s WHERE id = %s',
                            (fields.Datetime.now() - timedelta(hours=2), old.id))
        old.invalidate_recordset()
        cron = self.env.ref('bemade_portal_kit.ir_cron_pk_attachment_purge')
        self.assertTrue(cron.active)
        cron.method_direct_trigger()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
        self.assertTrue(self.file.exists())

    # UC-AT8
    def test_counts_in_constant_queries(self):
        kit = self.env['portal.kit']
        partners = self.env['res.partner'].create([{'name': 'Synthetic Count %s' % i} for i in range(5)])
        for partner in partners[:3]:
            self._att('c.txt', b'c', partner)
        self._att('c2.txt', b'c', partners[0])
        partners.invalidate_recordset()
        with self.assertQueryCount(1):
            counts = kit.pk_attachment_counts(partners)
        self.assertEqual([counts[p.id] for p in partners], [2, 1, 1, 0, 0])

    # UC-AT9
    def test_file_size(self):
        env = self.env(context=dict(self.env.context, lang='en_US'))
        self.assertEqual(pk_file_size(env, 512), '512 B')
        self.assertEqual(pk_file_size(env, 2048), '2.0 KB')
        self.assertEqual(pk_file_size(env, 3 * 1024 * 1024), '3.0 MB')
        env_fr = self.env(context=dict(self.env.context, lang='fr_CA'))
        self.assertEqual(pk_file_size(env_fr, 2048), '2,0 Ko')
        self.assertEqual(pk_file_size(env_fr, 3 * 1024 * 1024), '3,0 Mo')

    # UC-AT11
    def test_styleguide_section(self):
        self._login('pk_at_admin')
        html = self.url_open('/pk/styleguide').text
        section = re.search(r'id="pk_sg_attachments"[\s\S]*?</section>\s*</div>\s*</section>', html).group(0)
        self.assertIn('data-pk-attachments="styleguide:0"', section)
        self.assertEqual(section.count('data-pk-attachment-delete='), 2)
        self.assertIn('data-pk-attachment-upload="1"', section)
        self.assertIn('2.3 MB', section)
        self.assertIn('10 MB maximum per file.', section)
