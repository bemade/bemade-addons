# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Practice-card generators (task 135): ``core`` (the registry), ``fr`` (the French
engine) and one module per deck. Importing the package registers every generator."""
from . import core
from .core import REGISTRY, GeneratorError, parse_params, realize, version_key, variety
from . import fr, catalog  # noqa: E402,F401
from . import (  # noqa: E402,F401  (registers every generator)
    math_conversions,
    math_fractions,
    math_geometry,
    en_grammar,
    fr_homophones,
    fr_grammaire,
    fr_classes,
    fr_accords,
    fr_conjugaison,
    fr_syntaxe,
    fr_syntaxe_complexe,
    math_sequences,
)
