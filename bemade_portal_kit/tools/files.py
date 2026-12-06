# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691 (kit 1.26): the attachments' pure helpers.

* ``PK_ATTACHMENT_MAX``: the default size cap of one file (10 MB).
* ``PK_DETACHED_MODEL``: the ``res_model`` a deleted file is parked under
  until its « Undo » expires (not a model: no one but the superuser reads
  an attachment of an unknown model; the purge cron removes them).
* ``pk_file_size(env, size)``: « 512 B », « 2.1 KB », « 3.0 MB » (« 2,1 Ko »
  in French: the language's decimal point and units).
"""

PK_ATTACHMENT_MAX = 10 * 1024 * 1024
PK_DETACHED_MODEL = 'portal.kit.detached'


def pk_file_size(env, size):
    """``size`` (bytes) as a reader sees it, in ``env.lang``."""
    size = int(size or 0)
    if size < 1024:
        return env._("%s B", size)
    if size < 1024 * 1024:
        value, unit = size / 1024, 'kb'
    else:
        value, unit = size / (1024 * 1024), 'mb'
    text = '%.1f' % value
    if env.lang:
        point = env['res.lang']._get_data(code=env.lang).decimal_point or '.'
        text = text.replace('.', point)
    return env._("%s KB", text) if unit == 'kb' else env._("%s MB", text)


def pk_size_mb(size):
    """A cap in whole megabytes, for the « too large » message (« 10 »)."""
    mb = int(size or 0) / (1024 * 1024)
    return ('%d' % mb) if mb == int(mb) else ('%.1f' % mb)
