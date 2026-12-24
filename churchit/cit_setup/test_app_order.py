# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe

from churchit.cit_setup.app_order import put_payments_first
from churchit.tests.helpers import RollbackEachTest

FRAPPES_SAVE = "frappe.website.doctype.web_form.web_form.accept"
PAYMENTS_SAVE = "payments.overrides.payment_webform.accept"


class TestAppOrder(RollbackEachTest):
	def setUp(self):
		super().setUp()
		self.addCleanup(frappe.clear_cache)
		known = ("frappe", "payments", "churchit")
		self.others = [app for app in frappe.get_installed_apps() if app not in known]

	def order_apps(self, *apps):
		frappe.db.set_global("installed_apps", json.dumps(apps))
		frappe.clear_cache()

	def test_payments_moves_before_churchit(self):
		self.order_apps("frappe", "churchit", *self.others, "payments")
		for app in self.others:
			put_payments_first(app)
		self.assertEqual(frappe.get_installed_apps()[-1], "payments")

		put_payments_first("payments")
		self.assertEqual(frappe.get_installed_apps(), ["frappe", "payments", "churchit", *self.others])

	def test_the_order_stays_without_need(self):
		for apps in (["frappe", "churchit", *self.others], ["frappe", "payments", *self.others, "churchit"]):
			with self.subTest(apps=apps):
				self.order_apps(*apps)
				put_payments_first()
				self.assertEqual(frappe.get_installed_apps(), apps)

	def test_a_web_form_is_saved_by_frappes_own_code(self):
		"""The save of the Payments app takes the doctype from the visitor's browser."""
		self.order_apps("frappe", "churchit", *self.others, "payments")
		put_payments_first("payments")
		for name in (FRAPPES_SAVE, PAYMENTS_SAVE):
			with self.subTest(name=name):
				self.assertEqual(frappe.override_whitelisted_method(name), FRAPPES_SAVE)

	def test_the_install_of_another_app_keeps_the_order(self):
		self.assertIn(
			"churchit.cit_setup.app_order.put_payments_first", frappe.get_hooks("after_app_install")
		)
