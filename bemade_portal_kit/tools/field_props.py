# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5382 (kit P4c3): the props of the autosave field.

Pure functions, no state. Each builder returns the JSON ``props`` of the
kit's component ``bemade_portal_kit.pk_autosave_field``, for the kit's
template::

    <t t-call="bemade_portal_kit.pk_field_autosave">
        <t t-set="props" t-value="pk_field_props(record, 'name', label)"/>
    </t>

A consumer passes them to its templates (its page values) under these
names:

* ``pk_field_props(record, field, label, input_type='text', **extra)``: a
  SERVER-mode field of ``record.field`` (the value and write date the save
  route ``/my/app/save/<model>/<id>`` compares against); input id
  ``pk_<model>_<id>_<field>``;
* ``pk_draft_props(draft_key, name, label, input_type='text', value='',
  **extra)``: a DRAFT-mode field, a real form field (``name``) whose typing
  is kept on the device under ``draft_key``. The key is the caller's,
  verbatim: a consumer never changes it, or the drafts its users kept on
  their devices are lost. Input id ``pk_draft_<name>``;
* ``pk_form_props(target, label, input_type='tags', value='', **extra)``: a
  FORM-mode field, written to the enclosing form's hidden input ``target``
  (its id); input id ``<target>_field``;
* ``pk_options(pairs)``: ``[(key, label[, group label, group key])]`` ->
  JSON-safe ``[[str, ...]]``;
* ``pk_field_fallback(props)`` (task 5739, kit 1.30): what the kit's
  template ``pk_field_autosave`` draws inside the component before the shell
  scripts mount it (the label and the value, inert). ``props``: the JSON of
  a builder above (or the decoded dict); None when it can't be read (the
  template then draws nothing inside, as before 1.30).

``extra``: any of the component's props (``options``, ``placeholder``,
``hint``, ``clearable``, ``instant``, ``undoMessage``, ``replace`` and its
labels, ``groupSelect`` and its texts, ``picker``, ``pickerKey``, ``pickerNarrow``, ``pickerHint``,
``optionMeta``, ``savedLabel``, ``inputId``…). ``None`` is left out; the
texts become strings (a lazy translation is rendered now).
"""
import json

from odoo import fields

from .save import pk_save_value

# The props that are texts (rendered to str: a lazy translation).
TEXT_PROPS = frozenset((
    'hint', 'placeholder', 'undoMessage', 'historyLabel', 'savedLabel',
    'replaceCurrentLabel', 'replaceNewLabel', 'replaceReuseLabel',
    'groupConfirmMessage', 'groupConfirmLabel', 'groupNotice', 'pickerHint',
))


def pk_options(pairs):
    """``[(key, label, …)]`` -> JSON-safe ``[[str(key), str(label), …]]``."""
    return [[str(part) for part in option] for option in pairs]


def _props(props, extra):
    if extra.get('options') is not None:
        extra = dict(extra, options=pk_options(extra['options']))
    for key, value in extra.items():
        if value is not None:
            props[key] = str(value) if key in TEXT_PROPS else value
    return json.dumps(props, default=str)


def pk_field_props(record, field, label, input_type='text', **extra):
    """The JSON props of a SERVER-mode autosave field of ``record.field``."""
    props = {
        'mode': 'server',
        'model': record._name,
        'recordId': record.id,
        'field': field,
        'writeDate': fields.Datetime.to_string(record.write_date),
        'label': str(label),
        'inputType': input_type,
        'inputId': 'pk_%s_%s_%s' % (record._name.replace('.', '_'), record.id, field),
        'value': pk_save_value(record, field),
    }
    return _props(props, extra)


def pk_draft_props(draft_key, name, label, input_type='text', value='', **extra):
    """The JSON props of a DRAFT-mode autosave field (``draft_key``: the
    caller's device draft key, verbatim)."""
    props = {
        'mode': 'draft',
        'name': name,
        'draftKey': draft_key,
        'label': str(label),
        'inputType': input_type,
        'inputId': 'pk_draft_%s' % name,
        'value': value or '',
    }
    return _props(props, extra)


def pk_form_props(target, label, input_type='tags', value='', **extra):
    """The JSON props of a FORM-mode autosave field: no save, no draft; the
    value goes to the enclosing form's hidden input ``target`` (its id)."""
    props = {
        'mode': 'form',
        'target': target,
        'label': str(label),
        'inputType': input_type,
        'inputId': '%s_field' % target,
        'value': value or '',
    }
    return _props(props, extra)


# Task 5739: the <input> types the fallback draws as such (any other type,
# as the browser does, is a text input).
FALLBACK_INPUT_TYPES = frozenset((
    'text', 'email', 'tel', 'number', 'url', 'search', 'password',
    'date', 'datetime-local', 'time', 'month', 'week',
))
FALLBACK_OWN_TYPES = frozenset(('textarea', 'select', 'segmented', 'tags', 'date_na'))


def _fb_text(value):
    """The mounted field's ``asText``: '' for None / False / blank, else the
    value as a string (``true`` for True, as JavaScript writes it)."""
    if value is None or value is False:
        return ''
    if value is True:
        return 'true'
    text = str(value)
    return text if text.strip() else ''


def _fb_options(options):
    """The ``[key, label, …]`` rows of ``options`` as ``(key, label)``
    strings; odd rows are skipped."""
    if not isinstance(options, (list, tuple)):
        return ()
    return tuple(
        (_fb_text(row[0]), str(row[1]) if row[1] is not None else '')
        for row in options
        if isinstance(row, (list, tuple)) and len(row) >= 2
    )


def pk_field_fallback(props):
    """Task 5739: the server-drawn first view of an autosave field.

    ``props``: the component's JSON props (or their dict). Returns None when
    they can't be read, else a dict: ``type`` (an input type, ``textarea``,
    ``select``, ``segmented``, ``tags`` or ``date_na``; unknown -> ``text``),
    ``label``, ``label_hidden``, ``input_id`` (``<inputId>_fallback``, ''
    without one), ``value`` (the control's value; '' when empty, a
    ``date_na`` set to N/A, a ``replace`` editor or a password),
    ``placeholder``, ``hint``, ``disabled``, ``hidden`` (a ``hideEmpty``
    select left with no choice), ``clear`` (« Clear » shown),
    ``history_label``; per type: ``selected_label`` (select),
    ``segments`` ([(key, label, pressed)]), ``tags`` (the chosen labels),
    ``is_na`` (date_na), and for a « replace » editor ``replace``,
    ``current``, ``current_label`` / ``new_label`` / ``reuse_label`` (''
    = the template's default) and ``reuse``.
    """
    if isinstance(props, (bytes, bytearray)):
        try:
            props = props.decode()
        except UnicodeDecodeError:
            return None
    if isinstance(props, str):
        try:
            props = json.loads(props)
        except ValueError:
            return None
    if not isinstance(props, dict):
        return None

    def text(key):
        return _fb_text(props.get(key))

    input_type = text('inputType') or 'text'
    if input_type not in FALLBACK_INPUT_TYPES and input_type not in FALLBACK_OWN_TYPES:
        input_type = 'text'
    value = '' if input_type == 'password' else text('value')
    options = _fb_options(props.get('options'))
    disabled = bool(props.get('disabled'))
    replace = bool(props.get('replace')) and props.get('mode') == 'server' and input_type == 'textarea'
    current = value if replace else ''
    if replace:
        value = ''
    input_id = text('inputId')
    fallback = {
        'type': input_type,
        'label': text('label'),
        'label_hidden': bool(props.get('labelHidden')),
        'input_id': input_id and '%s_fallback' % input_id,
        'value': value,
        'placeholder': text('placeholder'),
        'hint': text('hint'),
        'disabled': disabled,
        'hidden': False,
        'clear': bool(props.get('clearable')) and not disabled and bool(current if replace else value),
        'history_label': text('historyLabel') if props.get('historySheet') else '',
        'replace': replace,
        'current': current,
        'current_label': text('replaceCurrentLabel'),
        'new_label': text('replaceNewLabel'),
        'reuse_label': text('replaceReuseLabel'),
        'reuse': replace and bool(current) and not disabled,
        'selected_label': '',
        'segments': [],
        'tags': [],
        'is_na': False,
    }
    if input_type == 'select':
        fallback['selected_label'] = next((label for key, label in options if key == value), '')
        fallback['hidden'] = bool(props.get('hideEmpty')) and not any(key.strip() for key, _label in options)
    elif input_type == 'segmented':
        fallback['segments'] = [(key, label, key == value) for key, label in options]
    elif input_type == 'tags':
        keys = [key.strip() for key in value.split(',') if key.strip()]
        fallback['tags'] = [label for key, label in options if key in keys]
    elif input_type == 'date_na':
        fallback['is_na'] = value == 'na'
        if fallback['is_na']:
            fallback['value'] = ''
    return fallback
