"""Use case: preview, then confirm, from the screen.

Acceptance criteria
-------------------
1. The preview writes no vendor price; it fills the increase's lines and
   counts (raised, ended, left out, undated, old).
2. Changing the vendor, percentage, date, categories or options after a
   preview sends the increase back to draft; it must be previewed again.
3. Confirming without a preview is refused; a confirmed increase cannot be
   previewed, confirmed or reset again.
4. Confirmation uses the prices as they are at that moment (a price changed
   since the preview is raised from its new value).
5. The percentage must be above 0.
6. The form works through ``odoo.tests.Form``: vendor, percentage, date,
   categories and options can be set, and the preview shows the lines.
7. A purchase user without the manager group cannot create an increase.
"""

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, new_test_user
from odoo.tools.misc import mute_logger

from .common import IncreaseCase


class TestPreviewFlow(IncreaseCase):
    def test_preview_writes_no_price(self):
        """Criterion 1."""
        tmpl = self._product("P1")
        old = self._price(tmpl, 100.0)
        before = self.Info.search_count([])
        increase = self._increase(5.0)
        increase.action_preview()
        self.assertEqual(increase.state, "previewed")
        self.assertEqual(self.Info.search_count([]), before)
        self.assertFalse(old.date_end)
        self.assertEqual(len(increase.line_ids), 1)
        self.assertEqual(increase.count_raise, 1)
        self.assertEqual(increase.count_skip, 0)

    def test_input_change_resets_to_draft(self):
        """Criterion 2."""
        tmpl = self._product("P2")
        self._price(tmpl, 100.0)
        increase = self._increase(5.0)
        changes = [
            {"percent": 6.0},
            {"date_start": self.before},
            {"partner_id": self.other_vendor.id},
            {"categ_ids": [Command.set(self.categ.ids)]},
            {"skip_undated": True},
            {"skip_old": True},
        ]
        for vals in changes:
            increase.action_preview()
            self.assertEqual(increase.state, "previewed")
            increase.write(vals)
            self.assertEqual(increase.state, "draft", vals)

    def test_state_guards(self):
        """Criterion 3."""
        tmpl = self._product("P3")
        self._price(tmpl, 100.0)
        increase = self._increase(5.0)
        with self.assertRaises(UserError):
            increase.action_confirm()
        increase.action_preview()
        increase.action_confirm()
        self.assertEqual(increase.state, "done")
        for action in ("action_preview", "action_confirm", "action_reset_draft"):
            with self.assertRaises(UserError):
                getattr(increase, action)()

    def test_confirm_replans_on_current_prices(self):
        """Criterion 4."""
        tmpl = self._product("P4")
        old = self._price(tmpl, 100.0)
        increase = self._increase(5.0)
        increase.action_preview()
        old.price = 200.0
        increase.action_confirm()
        self.assertAlmostEqual(self._in_force(tmpl).price, 210.0)
        self.assertAlmostEqual(increase.line_ids.new_price, 210.0)

    def test_percent_must_be_positive(self):
        """Criterion 5."""
        for percent in (0.0, -5.0):
            with self.assertRaises(ValidationError), mute_logger("odoo.sql_db"):
                self._increase(percent)

    def test_form_flow(self):
        """Criterion 6."""
        tmpl = self._product("P5")
        self._price(tmpl, 100.0)
        form = Form(self.Increase)
        form.partner_id = self.vendor
        form.percent = 5.0
        form.date_start = self.start
        form.categ_ids.add(self.categ)
        form.skip_undated = True
        form.skip_old = True
        increase = form.save()
        increase.action_preview()
        self.assertEqual(len(increase.line_ids), 1)
        self.assertIn(self.vendor.name, increase.display_name)

    def test_manager_only(self):
        """Criterion 7."""
        user = new_test_user(
            self.env, login="vpi_buyer", groups="purchase.group_purchase_user"
        )
        with self.assertRaises(AccessError):
            self.Increase.with_user(user).create(
                {
                    "partner_id": self.vendor.id,
                    "percent": 5.0,
                    "date_start": self.start,
                }
            )
