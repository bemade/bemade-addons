# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5734: translatable state names, French names of Canada's provinces.

* UC-ST1 ``res.country.state.name`` is a translated field.
* UC-ST2 With French loaded (``fr_CA`` and ``fr_FR``), Canada's provinces and
  territories read their official French names; in ``en_US`` Odoo's English
  names.
* UC-ST3 A US state reads its English name in ``fr_CA``.
* UC-ST4 ``name_search('Nouveau')`` in ``fr_CA`` finds New Brunswick;
  ``name_search('New Bruns')`` still works in ``en_US``.
* UC-ST5 Writing ``name`` in ``en_US`` keeps the French term; creating a
  state still works (``name`` required).
Synthetic states only.
"""
from psycopg2 import IntegrityError

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

FRENCH = {
    'base.state_ca_ab': ('Alberta', 'Alberta'),
    'base.state_ca_bc': ('British Columbia', 'Colombie-Britannique'),
    'base.state_ca_mb': ('Manitoba', 'Manitoba'),
    'base.state_ca_nb': ('New Brunswick', 'Nouveau-Brunswick'),
    'base.state_ca_nl': ('Newfoundland and Labrador', 'Terre-Neuve-et-Labrador'),
    'base.state_ca_ns': ('Nova Scotia', 'Nouvelle-Écosse'),
    'base.state_ca_nt': ('Northwest Territories', 'Territoires du Nord-Ouest'),
    'base.state_ca_nu': ('Nunavut', 'Nunavut'),
    'base.state_ca_on': ('Ontario', 'Ontario'),
    'base.state_ca_pe': ('Prince Edward Island', 'Île-du-Prince-Édouard'),
    'base.state_ca_qc': ('Quebec', 'Québec'),
    'base.state_ca_sk': ('Saskatchewan', 'Saskatchewan'),
    'base.state_ca_yt': ('Yukon', 'Yukon'),
}


@tagged('post_install', '-at_install')
class TestStateTranslate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ('fr_CA', 'fr_FR'):
            cls.env['res.lang']._activate_lang(code)
        # The terms of this module for the languages just activated (a
        # language already active when the module was installed has them).
        cls.env['ir.module.module'].search(
            [('name', '=', 'bemade_country_state_translate')],
        )._update_translations(['fr_CA', 'fr_FR'])
        cls.nb = cls.env.ref('base.state_ca_nb')

    # ------------------------------------------------------------- UC-ST1
    def test_name_is_translated(self):
        self.assertTrue(self.env['res.country.state']._fields['name'].translate)
        field = self.env['res.country.state']._fields['name']
        self.assertTrue(field.required)
        self.assertEqual(field.string, 'State Name')

    # ------------------------------------------------------------- UC-ST2
    def test_canadian_names_in_french(self):
        for xmlid, (english, french) in FRENCH.items():
            state = self.env.ref(xmlid)
            for lang in ('fr_CA', 'fr_FR'):
                with self.subTest(xmlid=xmlid, lang=lang):
                    self.assertEqual(state.with_context(lang=lang).name, french)
            with self.subTest(xmlid=xmlid, lang='en_US'):
                self.assertEqual(state.with_context(lang='en_US').name, english)

    def test_display_name_in_french(self):
        nb = self.nb.with_context(lang='fr_CA')
        self.assertIn('Nouveau-Brunswick', nb.display_name)

    # ------------------------------------------------------------- UC-ST3
    def test_other_country_stays_english(self):
        state = self.env.ref('base.state_us_5')  # California
        self.assertEqual(state.with_context(lang='fr_CA').name, 'California')

    # ------------------------------------------------------------- UC-ST4
    def test_name_search(self):
        States = self.env['res.country.state']
        canada = self.env.ref('base.ca')
        found = States.with_context(lang='fr_CA').name_search('Nouveau', [('country_id', '=', canada.id)])
        self.assertIn(self.nb.id, [state_id for state_id, _name in found])
        found = States.with_context(lang='en_US').name_search('New Bruns', [('country_id', '=', canada.id)])
        self.assertIn(self.nb.id, [state_id for state_id, _name in found])
        found = States.with_context(lang='fr_CA').search([('name', '=', 'Île-du-Prince-Édouard')])
        self.assertEqual(found, self.env.ref('base.state_ca_pe'))

    # ------------------------------------------------------------- UC-ST5
    def test_english_write_keeps_french(self):
        self.nb.with_context(lang='en_US').name = 'New Brunswick (test)'
        self.assertEqual(self.nb.with_context(lang='en_US').name, 'New Brunswick (test)')
        self.assertEqual(self.nb.with_context(lang='fr_CA').name, 'Nouveau-Brunswick')

    def test_create_state(self):
        country = self.env['res.country'].create({'name': 'Pk Testland', 'code': 'QZ'})
        state = self.env['res.country.state'].create({
            'name': 'North Testshire', 'code': 'NT', 'country_id': country.id,
        })
        self.assertEqual(state.with_context(lang='fr_CA').name, 'North Testshire')
        state.with_context(lang='fr_CA').name = 'Testshire-du-Nord'
        self.assertEqual(state.with_context(lang='en_US').name, 'North Testshire')
        self.assertEqual(state.with_context(lang='fr_CA').name, 'Testshire-du-Nord')
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['res.country.state'].create({'code': 'ZZ', 'country_id': country.id, 'name': False})
