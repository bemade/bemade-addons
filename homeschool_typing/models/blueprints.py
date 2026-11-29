# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The seeded builds: our own simple voxel designs, drawn as text.

A design is a list of layers, bottom first; a layer is a list of rows, back to
front (z), each character a block (its colour letter) or « . » (empty). A front
picture (``front``) is a flat design seen from the front, top row first,
extruded ``depth`` blocks deep. ``ordered`` puts the blocks in placing order:
layer by layer, each block resting on one below or against one already placed,
so nothing ever floats while the build grows."""

PALETTE = {
    "g": "#5fb04a",  # grass
    "d": "#8b5a2b",  # dirt
    "w": "#a0703c",  # wood
    "l": "#3e8e41",  # leaves
    "s": "#9aa0a6",  # stone
    "k": "#4a4f55",  # dark stone
    "b": "#3b82c4",  # blue
    "c": "#7fd1e8",  # light blue (glass, water)
    "y": "#f2c94c",  # yellow / gold
    "o": "#f2994a",  # orange
    "p": "#9b6dd6",  # purple
    "m": "#e07aa5",  # pink (flower)
    "v": "#2f9e8f",  # dragon green-blue
    "e": "#f4f1e8",  # white
    "n": "#c8553d",  # brick
    "t": "#d9c27a",  # sand
}


def layers(*layer_rows):
    """Cells of a layered design: ``{(x, y, z): colour}``."""
    cells = {}
    for y, rows in enumerate(layer_rows):
        for z, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch != ".":
                    cells[(x, y, z)] = PALETTE[ch]
    return cells


def front(rows, depth=1, z0=0):
    """Cells of a front picture (top row first), ``depth`` blocks deep."""
    cells = {}
    height = len(rows)
    for r, row in enumerate(rows):
        y = height - 1 - r
        for x, ch in enumerate(row):
            if ch != ".":
                for z in range(z0, z0 + depth):
                    cells[(x, y, z)] = PALETTE[ch]
    return cells


def ordered(cells):
    """``[[x, y, z, colour], ...]`` in placing order (see the module doc)."""
    out, placed = [], set()
    for y in sorted({c[1] for c in cells}):
        todo = sorted((c for c in cells if c[1] == y), key=lambda c: (c[2], c[0]))
        while todo:
            for c in todo:
                x, _y, z = c
                below = y == 0 or (x, y - 1, z) in placed
                beside = any(n in placed for n in ((x - 1, y, z), (x + 1, y, z), (x, y, z - 1), (x, y, z + 1)))
                if below or beside:
                    break
            else:
                raise ValueError("a block would float: %s" % (todo[0],))
            todo.remove(c)
            placed.add(c)
            out.append([c[0], c[1], c[2], cells[c]])
    return out


def all_blueprints():
    """``[(code, name, theme, blocks, after_milestone), ...]``, smallest first."""
    hill = layers(
        ["ggg", "ggg", "ggg"],
        ["gg.", "gg.", "..."],
        ["g..", "...", "..."],
        ["m..", "...", "..."],
    )
    tree = layers(
        ["...", ".w.", "..."],
        ["...", ".w.", "..."],
        ["...", ".w.", "..."],
        ["lll", "lll", "lll"],
        [".l.", "lll", ".l."],
        ["...", ".l.", "..."],
    )
    sword = front([
        "..ss..",
        "..ss..",
        "..ss..",
        "..ss..",
        "..ss..",
        "..ss..",
        ".kkkk.",
        "..ww..",
        "..ww..",
    ])
    brick = layers(
        ["nnnn", "nnnn"],
        ["nnnn", "nnnn"],
        ["nnnn", "nnnn"],
        ["n.n.", "n.n."],
    )
    vase = layers(
        ["ppp", "ppp", "ppp"],
        ["ppp", "p.p", "ppp"],
        ["bbb", "b.b", "bbb"],
        ["ppp", "p.p", "ppp"],
        ["bbb", "b.b", "bbb"],
    )
    rocket = layers(
        ["o..o", ".ee.", ".ee.", "o..o"],
        ["....", ".ee.", ".ee.", "...."],
        ["....", ".ec.", ".ee.", "...."],
        ["....", ".ee.", ".ce.", "...."],
        ["....", ".ee.", ".ee.", "...."],
        ["....", ".bb.", ".bb.", "...."],
        ["....", ".b..", "....", "...."],
    )
    house = layers(
        ["nnnn", "n..n", "n..n", "n.nn"],
        ["ncnn", "n..n", "c..c", "n.nn"],
        ["kkkk", "kkkk", "kkkk", "kkkk"],
        ["..k.", "....", "....", "...."],
    )
    boat = layers(
        [".....", ".www.", "....."],
        ["wwwww", "w.w.w", "wwwww"],
        [".....", "..w..", "....."],
        [".....", "..we.", "....."],
        [".....", "..wee", "....."],
        [".....", "..wee", "....."],
        [".....", "..w..", "....."],
    )
    tower = layers(
        ["ssss", "s..s", "s..s", "ssss"],
        ["ssss", "s..s", "c..s", "ssss"],
        ["ssss", "s..s", "s..s", "ssss"],
        ["ssss", "c..c", "s..s", "ssss"],
        ["ssss", "s..s", "s..s", "ssss"],
        ["kkkk", "kkkk", "kkkk", "kkkk"],
        ["y...", "....", "....", "...."],
    )
    robot = layers(
        [".....", ".k.k.", "....."],
        [".....", ".k.k.", "....."],
        [".sss.", ".sss.", "....."],
        ["sssss", ".sbs.", "....."],
        ["sssss", ".sss.", "....."],
        [".sss.", ".sss.", "....."],
        [".scs.", ".sss.", "....."],
        ["..y..", ".....", "....."],
    )
    dragon = front([
        "...vv.......",
        "..vvvv......",
        ".vvyvv....pp",
        "vvvvvv...ppp",
        "....vvv.ppp.",
        "....vvvvvvv.",
        ".....vvvvvvv",
        "......v...v.",
        "......v...v.",
    ])
    pyramid = layers(
        ["ttttt", "ttttt", "ttttt", "ttttt", "ttttt"],
        [".ttt.", ".ttt.", ".ttt.", ".ttt.", "....."],
        [".ttt.", ".ttt.", ".ttt.", ".....", "....."],
        ["..t..", "..t..", "..t..", ".....", "....."],
        ["..y..", "..y..", ".....", ".....", "....."],
        ["..y..", ".....", ".....", ".....", "....."],
    )
    golden_dragon = front([
        "..yy........",
        ".yyyy.......",
        "yyoyy.....yy",
        "yyyyy....yyy",
        "...yyy..yyy.",
        "...yyyyyyyy.",
        "....yyyyyyyy",
        "....yyyyyyy.",
        ".....y....y.",
        ".....y....y.",
    ])
    designs = [
        ("hill", "Petite colline", "blocks", hill),
        ("tree", "Un arbre", "blocks", tree),
        ("sword", "L'épée en blocs", "blocks", sword),
        ("boat", "Le voilier", "bricks", boat),
        ("brick", "La brique géante", "bricks", brick),
        ("rocket", "La fusée", "printing", rocket),
        ("house", "La petite maison", "bricks", house),
        ("robot", "Le robot", "printing", robot),
        ("vase", "Le vase imprimé", "printing", vase),
        ("dragon", "Le dragon", "dragons", dragon),
        ("pyramid", "La pyramide", "blocks", pyramid),
        ("tower", "La tour du château", "blocks", tower),
    ]
    out = [(code, name, theme, ordered(cells), False) for code, name, theme, cells in designs]
    out.append(("golden_dragon", "Le dragon d'or", "dragons", ordered(golden_dragon), True))
    return out
