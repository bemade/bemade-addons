{
    "name": "EOS — 1-Year Plan and Rocks",
    "version": "19.0.1.0.0",
    "category": "Human Resources",
    "license": "LGPL-3",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "maintainer": "Denis Durepos",
    "summary": "The company's 1-Year Plan goals and its quarterly company and team rocks, "
    "the EOS way: the leadership team sets them, everyone sees them.",
    "description": """
EOS — 1-Year Plan and Rocks
===========================

Brings two pieces of the Entrepreneurial Operating System (EOS®) traction tools into
Odoo, so every employee sees where the company is going this year and this quarter.

**1-Year Plan** — the goals of the year (usually 3 to 7), each with a measurable
(« how we'll know »), an owner, an optional department (empty = a company goal) and a
status: *On track*, *Off track*, *Achieved*, *Missed*. A smart button lists the rocks
that move a goal forward.

**Rocks** — the priorities of a quarter: a year and a quarter (Q1 to Q4) give the
start date and the due date (the quarter's last day), one owner, an optional
department (empty = a company rock, set = a team rock), the 1-Year Plan goal it
supports, a measurable « done when », notes and a chatter. Status: *On track* or
*Off track* during the quarter, then *Done* or *Not done* — those two only once the
quarter has started. The Rocks menu opens on a kanban of the current quarter by
status, groupable by owner or department.

**Access** —

* every employee reads the goals and the rocks;
* the **EOS leadership** group (no member shipped: add your leadership team) creates
  and edits them;
* the owner of a rock updates its status and notes, nothing else.

For other modules: the abstract ``eos.quarter.mixin`` (year + quarter → start and
due dates) and the helpers ``quarter_of``, ``quarter_bounds``, ``next_quarter`` of
``bemade_eos.models.eos_quarter_mixin``.

EOS® is a registered trademark of EOS Worldwide, LLC. This module is not affiliated
with or endorsed by EOS Worldwide.
""",
    "depends": ["hr", "mail"],
    "data": [
        "security/bemade_eos_security.xml",
        "security/ir.model.access.csv",
        "views/eos_goal_views.xml",
        "views/eos_rock_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": True,
}
