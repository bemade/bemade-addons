# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5739 (kit 1.30): the autosave field's server-drawn first view.

The slim shell loads its scripts after the page's « load »: an autosave
field's ``<owl-component>`` used to stay empty until OWL mounted it. The
kit's template ``pk_field_autosave`` now draws, INSIDE the component, the
label and the value as the mounted field shows them, inert; core's
``PublicComponentInteraction`` empties the component (``replaceChildren``)
before mounting it, so the live field replaces it.

* UC-FB1 ``tools.pk_field_fallback(props)`` (pure) decodes the JSON props and
  returns what the template draws: label, type, the control's value per
  type (the chosen option's label for a select, the chosen tags' labels,
  the pressed segment, the date and « N/A » of a date_na, the current text
  of a « replace » editor), the hint, the « Clear » and history links, for
  the server, draft and form modes. An empty value is an empty control,
  never « False » / « None »; an unknown type is plain text; props it can't
  read give None (the template draws nothing, as before).
* UC-FB2 The rendered markup: each ``owl-component`` of the autosave field
  holds ``[data-pk-field-fallback]`` with its label and value, no form
  ``name`` and no id of the live field (``<inputId>_fallback``); a page of
  several fields (the style guide's « Fields » page) has no duplicate id.
  The template works without the render helpers in the values (``ir.qweb``
  provides ``pk_field_fallback``).
Synthetic data only.
"""
import json
from collections import Counter
from unittest.mock import MagicMock

from lxml import html as lxml_html
from markupsafe import Markup

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.controllers.pk_app import pk_render_helpers
from odoo.addons.bemade_portal_kit.tools import (
    pk_draft_props, pk_field_fallback, pk_field_props, pk_form_props,
)

from .common import pk_frontend_langs

KIT = 'bemade_portal_kit'
FIELDS_URL = '/pk/styleguide/fields'


def _props(**props):
    return json.dumps(props)


@tagged('post_install', '-at_install')
class TestPkFieldFallbackHelper(TransactionCase):
    """UC-FB1"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Pk Fallback Person', 'phone': ''})

    def test_server_text(self):
        fb = pk_field_fallback(pk_field_props(self.partner, 'name', 'Name'))
        self.assertEqual(fb['label'], 'Name')
        self.assertEqual(fb['type'], 'text')
        self.assertEqual(fb['value'], 'Pk Fallback Person')
        self.assertEqual(fb['input_id'], 'pk_res_partner_%s_name_fallback' % self.partner.id)
        self.assertFalse(fb['label_hidden'])
        self.assertFalse(fb['disabled'])
        self.assertFalse(fb['hidden'])
        self.assertFalse(fb['clear'])
        self.assertEqual(fb['hint'], '')
        self.assertEqual(fb['history_label'], '')

    def test_empty_values_are_empty(self):
        # A server field read as False, a None value, no value at all.
        fb = pk_field_fallback(pk_field_props(self.partner, 'phone', 'Phone', 'tel'))
        self.assertEqual((fb['type'], fb['value']), ('tel', ''))
        for value in (False, None):
            fb = pk_field_fallback(_props(label='L', inputType='text', value=value))
            self.assertEqual(fb['value'], '', value)
        fb = pk_field_fallback(_props(label='L'))
        self.assertEqual((fb['type'], fb['value']), ('text', ''))
        self.assertEqual(fb['input_id'], '')
        # A number keeps its digits; 0 is a value.
        self.assertEqual(pk_field_fallback(_props(inputType='number', value=0))['value'], '0')

    def test_input_types(self):
        for input_type, value in (('email', 'a@example.com'), ('tel', '555-0100'), ('number', 12),
                                  ('date', '2026-12-08'), ('datetime-local', '2026-12-08T10:30'),
                                  ('time', '10:30'), ('url', 'https://example.com')):
            fb = pk_field_fallback(_props(label='L', inputType=input_type, value=value))
            self.assertEqual(fb['type'], input_type)
            self.assertEqual(fb['value'], str(value))
        # An unknown type is plain text; a password is never echoed.
        fb = pk_field_fallback(_props(label='L', inputType='colour-wheel', value='x'))
        self.assertEqual((fb['type'], fb['value']), ('text', 'x'))
        fb = pk_field_fallback(_props(label='L', inputType='password', value='secret'))
        self.assertEqual(fb['value'], '')

    def test_textarea_and_replace(self):
        fb = pk_field_fallback(pk_draft_props('k:1', 'summary', 'Summary', 'textarea', value='Line 1\nLine 2',
                                              placeholder='Type…', hint='Kept on this device'))
        self.assertEqual(fb['type'], 'textarea')
        self.assertEqual(fb['value'], 'Line 1\nLine 2')
        self.assertEqual(fb['input_id'], 'pk_draft_summary_fallback')
        self.assertEqual(fb['placeholder'], 'Type…')
        self.assertEqual(fb['hint'], 'Kept on this device')
        self.assertFalse(fb['replace'])
        # « replace » (server mode only): the current text above an EMPTY editor.
        fb = pk_field_fallback(_props(mode='server', inputType='textarea', label='Notes', value='Old text',
                                      replace=True, clearable=True, replaceNewLabel='Add a note'))
        self.assertTrue(fb['replace'])
        self.assertEqual(fb['current'], 'Old text')
        self.assertEqual(fb['value'], '')
        self.assertEqual(fb['new_label'], 'Add a note')
        self.assertEqual(fb['current_label'], '')  # the template's default
        self.assertTrue(fb['reuse'])
        self.assertTrue(fb['clear'])
        # Not in draft mode, nor for a text input.
        fb = pk_field_fallback(_props(mode='draft', inputType='textarea', value='T', replace=True))
        self.assertFalse(fb['replace'])
        self.assertEqual(fb['value'], 'T')

    def test_select(self):
        options = [['', '—'], ['1', 'First'], ['2', 'Second']]
        fb = pk_field_fallback(_props(mode='server', inputType='select', label='Pick', value=2, options=options))
        self.assertEqual(fb['type'], 'select')
        self.assertEqual(fb['selected_label'], 'Second')
        self.assertFalse(fb['hidden'])
        # No value: the empty option's label; a value not among the options: blank.
        fb = pk_field_fallback(_props(inputType='select', value=False, options=options))
        self.assertEqual(fb['selected_label'], '—')
        fb = pk_field_fallback(_props(inputType='select', value='9', options=options))
        self.assertEqual(fb['selected_label'], '')
        # hideEmpty with nothing but the blank choice: hidden, as the mounted field.
        fb = pk_field_fallback(_props(inputType='select', value='', options=[['', '—']], hideEmpty=True))
        self.assertTrue(fb['hidden'])

    def test_segmented(self):
        fb = pk_field_fallback(_props(inputType='segmented', label='Side', value='r',
                                      options=[['l', 'Left'], ['r', 'Right']]))
        self.assertEqual(fb['type'], 'segmented')
        self.assertEqual(fb['segments'], [('l', 'Left', False), ('r', 'Right', True)])

    def test_tags_form_mode(self):
        fb = pk_field_fallback(pk_form_props('pk_t_target', 'Groups', value='1, 3',
                                             options=[(1, 'A', 'G', 'g'), (2, 'B'), (3, 'C')],
                                             placeholder='Search…'))
        self.assertEqual(fb['type'], 'tags')
        self.assertEqual(fb['tags'], ['A', 'C'])
        self.assertEqual(fb['input_id'], 'pk_t_target_field_fallback')
        self.assertEqual(fb['placeholder'], 'Search…')
        fb = pk_field_fallback(pk_form_props('pk_t_target', 'Groups', options=[(1, 'A')]))
        self.assertEqual(fb['tags'], [])

    def test_date_na(self):
        fb = pk_field_fallback(_props(inputType='date_na', label='Return', value='na'))
        self.assertEqual(fb['type'], 'date_na')
        self.assertTrue(fb['is_na'])
        self.assertEqual(fb['value'], '')
        fb = pk_field_fallback(_props(inputType='date_na', label='Return', value='2026-12-24'))
        self.assertFalse(fb['is_na'])
        self.assertEqual(fb['value'], '2026-12-24')

    def test_label_links_and_flags(self):
        fb = pk_field_fallback(_props(label=Markup('Ward'), labelHidden=True, value='x', clearable=True,
                                      historySheet='pk_hist', historyLabel='History', disabled=False))
        self.assertTrue(fb['label_hidden'])
        self.assertTrue(fb['clear'])
        self.assertEqual(fb['history_label'], 'History')
        # Nothing to clear, or a locked field: no « Clear ».
        self.assertFalse(pk_field_fallback(_props(value='', clearable=True))['clear'])
        fb = pk_field_fallback(_props(value='x', clearable=True, disabled=True))
        self.assertFalse(fb['clear'])
        self.assertTrue(fb['disabled'])
        # A history link needs its sheet.
        self.assertEqual(pk_field_fallback(_props(historyLabel='History'))['history_label'], '')

    def test_unreadable_props(self):
        for props in (None, False, '', 'not json', '[1, 2]', '"text"', b'\xff', 42):
            self.assertIsNone(pk_field_fallback(props), props)
        # Odd option rows are skipped, never a crash.
        fb = pk_field_fallback(_props(inputType='select', value='1', options=[None, ['1'], 'x', ['1', 'One']]))
        self.assertEqual(fb['selected_label'], 'One')
        fb = pk_field_fallback(_props(inputType='tags', value='1', options='nope'))
        self.assertEqual(fb['tags'], [])
        # A dict (already decoded) is read too.
        self.assertEqual(pk_field_fallback({'label': 'L', 'value': 'v'})['value'], 'v')

    def test_render_helper(self):
        self.assertIs(pk_render_helpers()['pk_field_fallback'], pk_field_fallback)


@tagged('post_install', '-at_install')
class TestPkFieldFallbackTemplate(TransactionCase):
    """UC-FB2 (the template alone)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Pk Fallback Template'})

    def _render(self, props, minimal=True):
        fake = MagicMock()
        fake.csrf_token.return_value = 'pk-t-token'
        qweb = self.env['ir.qweb'].with_context(minimal_qcontext=minimal)
        # No render helpers in the values: ir.qweb gives pk_field_fallback.
        out = qweb._render('%s.pk_field_autosave' % KIT, {'props': props, 'request': fake})
        return lxml_html.fragment_fromstring(str(out), create_parent='div')

    def _fallback(self, root):
        component = root.xpath('.//owl-component')
        self.assertEqual(len(component), 1)
        found = component[0].xpath('./*[@data-pk-field-fallback]')
        self.assertEqual(len(found), 1)
        return found[0]

    def test_text_field(self):
        for minimal in (True, False):
            root = self._render(pk_field_props(self.partner, 'name', 'Display name'), minimal=minimal)
            fb = self._fallback(root)
            self.assertIn('Display name', fb.text_content())
            control = fb.xpath('.//input')
            self.assertEqual(len(control), 1)
            self.assertEqual(control[0].get('value'), 'Pk Fallback Template')
            self.assertEqual(control[0].get('id'), 'pk_res_partner_%s_name_fallback' % self.partner.id)
            self.assertIsNone(control[0].get('name'))
            self.assertIsNone(control[0].get('required'))
            # Inert: never focused, typed into nor read twice by a screen reader.
            self.assertIsNotNone(fb.get('inert'))
            self.assertIn('o_pk_field', fb.get('class'))
            self.assertNotIn('o_pk_autosave', fb.get('class'))
            self.assertIsNone(fb.get('data-pk-autosave-field'))

    def test_each_type_draws_its_value(self):
        cases = (
            (_props(inputType='textarea', label='Notes', value='Some notes', name='notes', inputId='n'),
             './/textarea', 'Some notes'),
            (_props(inputType='select', label='Pick', value='2', options=[['1', 'One'], ['2', 'Two']], name='p'),
             './/select/option', 'Two'),
            (_props(inputType='tags', label='Tags', value='1,2', options=[['1', 'Red'], ['2', 'Blue']]),
             './/li[contains(@class, "o_pk_tag")]/span', 'Red'),
            (_props(inputType='segmented', label='Side', value='r', options=[['l', 'Left'], ['r', 'Right']]),
             './/button[@aria-pressed="true"]', 'Right'),
            (_props(inputType='date_na', label='Return', value='2026-12-24', name='ret', naName='ret_na'),
             './/input[@type="date"]', None),
            (_props(mode='server', inputType='textarea', label='Notes', value='Old', replace=True),
             './/*[contains(@class, "o_pk_replace_current_text")]', 'Old'),
        )
        for props, xpath, text in cases:
            fb = self._fallback(self._render(props))
            self.assertIn(json.loads(props)['label'], fb.text_content())
            nodes = fb.xpath(xpath)
            self.assertTrue(nodes, xpath)
            if text is not None:
                self.assertEqual(nodes[0].text_content().strip(), text, xpath)
            self.assertFalse(fb.xpath('.//*[@name]'), props)
        fb = self._fallback(self._render(_props(inputType='date_na', label='R', value='2026-12-24')))
        self.assertEqual(fb.xpath('.//input[@type="date"]')[0].get('value'), '2026-12-24')

    def test_hidden_select(self):
        fb = self._fallback(self._render(_props(inputType='select', value='', options=[['', '—']], hideEmpty=True)))
        self.assertIsNotNone(fb.get('hidden'))

    def test_unreadable_props_draw_nothing(self):
        root = self._render('{not json')
        component = root.xpath('.//owl-component')
        self.assertEqual(len(component), 1)
        self.assertEqual(len(component[0]), 0)
        self.assertEqual(component[0].get('props'), '{not json')


@tagged('post_install', '-at_install')
class TestPkFieldFallbackPage(HttpCase):
    """UC-FB2 (a page of several fields: the style guide's « Fields »)"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        cls.internal = new_test_user(cls.env, login='pk_fb_internal', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='pk_fb_portal', groups='base.group_portal')

    def test_fields_page(self):
        self.authenticate('pk_fb_internal', 'pk_fb_internal')
        res = self.url_open(FIELDS_URL)
        self.assertEqual(res.status_code, 200)
        doc = lxml_html.fromstring(res.text)
        components = doc.xpath('//owl-component[@name="bemade_portal_kit.pk_autosave_field"]')
        self.assertGreaterEqual(len(components), 7)
        types = set()
        for component in components:
            props = json.loads(component.get('props'))
            types.add(props['inputType'])
            fb = component.xpath('./*[@data-pk-field-fallback]')
            self.assertEqual(len(fb), 1, props['label'])
            self.assertIn(props['label'], fb[0].text_content())
            self.assertFalse(fb[0].xpath('.//*[@name]'), props['label'])
            self.assertFalse(fb[0].xpath('.//*[@id="%s"]' % props['inputId']), props['label'])
        self.assertTrue({'text', 'email', 'tel', 'date', 'select', 'textarea', 'tags'} <= types, types)
        ids = Counter(doc.xpath('//@id'))
        self.assertEqual([key for key, count in ids.items() if count > 1], [])

    def test_fields_page_read_only(self):
        """The same labels and values, read-only (no island): the LCP baseline."""
        self.authenticate('pk_fb_internal', 'pk_fb_internal')
        res = self.url_open(FIELDS_URL + '?read=1')
        self.assertEqual(res.status_code, 200)
        self.assertNotIn('<owl-component', res.text)
        self.assertIn('data-pk-sg-fields="read"', res.text)

    def test_fields_page_portal_user(self):
        self.authenticate('pk_fb_portal', 'pk_fb_portal')
        self.assertEqual(self.url_open(FIELDS_URL).status_code, 404)
