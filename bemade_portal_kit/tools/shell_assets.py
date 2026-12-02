# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5585: catch an app file left in ``web.assets_frontend``.

Since kit 1.21 the app pages load the slim shell's bundles
(``bemade_portal_kit.assets_shell*``) and NO ``web.assets_frontend``. A file
an add-on or a consumer still lists only in ``web.assets_frontend`` silently
does not load on the app pages: no error, the page just lacks its style or
script.

``pk_frontend_only_leaks(manifests)`` lists, for every module that depends
(directly or not) on the kit, each ``web.assets_frontend`` /
``web.assets_frontend_minimal`` entry that no shell bundle lists (any
module's) and that the module does not declare website-only on purpose in
its manifest key ``pk_frontend_only_assets`` (a list of paths or globs: the
files meant for the website's / stock portal's pages only, e.g. a public
Knowledge guide's script). A file listed in both bundles passes as is. Pure:
takes ``{module: manifest}``, so a test can feed it a synthetic manifest.
"""
from fnmatch import fnmatchcase

KIT = 'bemade_portal_kit'
SHELL_BUNDLE_PREFIX = 'bemade_portal_kit.assets_shell'
FRONTEND_BUNDLES = ('web.assets_frontend', 'web.assets_frontend_minimal')
FRONTEND_ONLY_KEY = 'pk_frontend_only_assets'
_FILE_EXTENSIONS = ('.js', '.scss', '.sass', '.css', '.less', '.xml')


def _entry_path(entry):
    """The file path (or glob) an asset entry adds; ``None`` for one that adds
    no file (``include``, ``remove``)."""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, (list, tuple)) and entry:
        directive = entry[0]
        if directive in ('prepend', 'append') and len(entry) > 1:
            return entry[1]
        if directive in ('before', 'after', 'replace') and len(entry) > 2:
            return entry[2]
    return None


def _is_frontend_file(path):
    return '*' in path or path.lower().endswith(_FILE_EXTENSIONS)


def _covered(path, patterns):
    return any(path == pattern or fnmatchcase(path, pattern)
               or fnmatchcase(path, pattern.replace('/**/', '/')) for pattern in patterns)


def pk_kit_dependents(manifests, kit=KIT):
    """The modules of ``manifests`` depending on ``kit``, directly or through
    another module of ``manifests``; the kit itself included."""
    found = {kit} if kit in manifests else set()
    changed = True
    while changed:
        changed = False
        for name, manifest in manifests.items():
            if name not in found and (set(manifest.get('depends') or ()) & (found | {kit})):
                found.add(name)
                changed = True
    return found


def pk_frontend_only_leaks(manifests, kit=KIT):
    """``[(module, bundle, path)]``: the app-shell trap, sorted. Empty is good."""
    shell = []
    for manifest in manifests.values():
        for bundle, entries in (manifest.get('assets') or {}).items():
            if bundle.startswith(SHELL_BUNDLE_PREFIX):
                shell += [p for p in map(_entry_path, entries) if p]
    leaks = []
    for name in sorted(pk_kit_dependents(manifests, kit)):
        manifest = manifests[name]
        allowed = list(manifest.get(FRONTEND_ONLY_KEY) or ())
        assets = manifest.get('assets') or {}
        for bundle in FRONTEND_BUNDLES:
            for path in map(_entry_path, assets.get(bundle) or ()):
                if not path or not _is_frontend_file(path):
                    continue
                if _covered(path, shell) or _covered(path, allowed):
                    continue
                leaks.append((name, bundle, path))
    return leaks
