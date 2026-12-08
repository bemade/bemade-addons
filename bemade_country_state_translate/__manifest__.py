# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
{
    'name': 'Translatable State Names',
    'version': '19.0.1.0.0',
    'category': 'Hidden/Tools',
    'summary': "Translatable state and province names, with the French names "
               "of Canada's provinces and territories.",
    'description': """
Translatable State Names
========================

In Odoo, the name of a country is translated but the name of a state or
province is not: ``res.country.state.name`` is a plain text field. A French
reader of an address therefore sees « New Brunswick » or « Prince Edward
Island » where the official French names are « Nouveau-Brunswick » and
« Île-du-Prince-Édouard ».

This module makes the field translatable and ships the official French names
of Canada's ten provinces and three territories (``i18n/fr.po``, loaded for
every French language: ``fr_CA``, ``fr_FR``…).

Once installed, a state's name follows the reader's language everywhere Odoo
shows it: addresses on portal pages, the province list of an address form
(also when the core reloads it after a change of country), the backend forms
and lists, reports and searches (« Nouveau » finds New Brunswick for a French
user, « New Bruns » still does in English). A name without a translation
shows in English, as before.

Other countries
---------------

Any other state's name can be translated the same way: in a module's
``i18n/<lang>.po`` (``model:res.country.state,name:<xmlid>``), or in
*Settings > Translations*, or with the translation globe of the state form.

Installation and uninstallation
-------------------------------

On installation Odoo converts the column to a translated (``jsonb``) column,
each existing name becoming its English value; records and the partners that
point to them are unchanged. On uninstallation the column returns to plain
text with the English names.
""",
    'author': 'Bemade Inc.',
    'maintainers': ['dureposd'],
    'website': 'https://www.bemade.org',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': False,
}
