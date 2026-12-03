# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest import SkipTest
from unittest.mock import patch

import frappe
from frappe.exceptions import ValidationError
from frappe.tests.utils import FrappeTestCase

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_finances.payments import get_payment_url, is_payments_on

# The payments app is optional, so its Payment Gateway may not exist.
IGNORE_TEST_RECORD_DEPENDENCIES = ["Payment Gateway"]


def without_payments():
	"""Act as a site without the payments app."""
	return patch(
		"churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings.is_payments_on",
		return_value=False,
	)


def make_gateway(name, settings="Stripe Settings"):
	"""A Payment Gateway called *name* that runs on the *settings* doctype; skips the test without the payments app."""
	if not is_payments_on():
		raise SkipTest("Needs the payments app.")
	gateway = frappe.new_doc("Payment Gateway")
	if frappe.db.exists("Payment Gateway", name):
		gateway = frappe.get_doc("Payment Gateway", name)
	gateway.update({"gateway": name, "gateway_settings": settings})
	return gateway.save(ignore_permissions=True).name


def make_settings(*gateways):
	"""An unsaved Giving Settings with these gateways: (name, is_default[, church])."""
	settings = frappe.new_doc("Cit Giving Settings")
	for name, is_default, *church in gateways:
		make_gateway(name)
		settings.append(
			"gateways",
			{"payment_gateway": name, "is_default": is_default, "church": church[0] if church else None},
		)
	return settings


class TestGivingSettings(FrappeTestCase):
	"""Gateway normalisation works on the in-memory Single, so nothing is saved."""

	def test_first_gateway_becomes_default_when_none_is_marked(self):
		settings = make_settings(("Stripe", 0), ("PayPal", 0))
		settings.normalize_default_gateway()
		self.assertEqual([g.is_default for g in settings.gateways], [1, 0])
		self.assertEqual(settings.get_default_gateway(), "Stripe")

	def test_multiple_defaults_are_rejected(self):
		with self.assertRaises(ValidationError):
			make_settings(("Stripe", 1), ("PayPal", 1)).normalize_default_gateway()

	def test_no_gateways_is_fine(self):
		settings = make_settings()
		settings.normalize_default_gateway()
		self.assertEqual(settings.get_offered_gateways(), [])
		self.assertIsNone(settings.get_default_gateway())

	def test_a_fee_cover_rate_must_leave_a_fee(self):
		"""The /give fee divides by (1 - fee percent), so 100 would fail and more would charge less than the gift."""
		for fee_percent, fee_fixed in ((100, 0), (150, 0), (-1, 0), (2.9, -0.3)):
			settings = make_settings(("Stripe", 1))
			settings.gateways[0].update(
				{"offer_fee_cover": 1, "fee_percent": fee_percent, "fee_fixed": fee_fixed}
			)
			with (
				self.subTest(fee_percent=fee_percent, fee_fixed=fee_fixed),
				self.assertRaises(ValidationError),
			):
				settings.refuse_bad_fee_rates()

		settings.gateways[0].update({"fee_percent": 2.9, "fee_fixed": 0.3})
		settings.refuse_bad_fee_rates()

	def test_offered_gateways_put_the_default_first_with_label_fallback(self):
		settings = make_settings(("PayPal", 0), ("Stripe", 1))
		settings.gateways[0].label = "Pay with PayPal"
		self.assertEqual(
			settings.get_offered_gateways(),
			[{"name": "Stripe", "label": "Stripe"}, {"name": "PayPal", "label": "Pay with PayPal"}],
		)


class TestCurrency(FrappeTestCase):
	def test_giving_settings_wins_then_the_site_currency_then_usd(self):
		frappe.db.set_single_value("Cit Giving Settings", "currency", "GBP")
		self.assertEqual(get_currency(), "GBP")

		frappe.db.set_single_value("Cit Giving Settings", "currency", "")
		get_default = frappe.db.get_default
		for site_currency, expected in (("EUR", "EUR"), (None, "USD")):
			with patch.object(
				frappe.db,
				"get_default",
				lambda key, *args, value=site_currency: (
					value if key == "currency" else get_default(key, *args)
				),
			):
				self.assertEqual(get_currency(), expected)

	def test_a_new_site_has_no_stored_currency(self):
		self.assertIsNone(frappe.get_meta("Cit Giving Settings").get_field("currency").default)


class TestGivingSettingsPerChurch(FrappeTestCase):
	"""A branch's gifts have to reach its own merchant account, not the main church's."""

	def test_a_church_with_its_own_gateway_uses_only_that(self):
		settings = make_settings(("Shared", 1, None), ("BranchPay", 1, "CHR-BRANCH"))

		self.assertEqual(settings.get_default_gateway("CHR-BRANCH"), "BranchPay")
		self.assertEqual([g["name"] for g in settings.get_offered_gateways("CHR-BRANCH")], ["BranchPay"])

	def test_a_church_without_one_falls_back_to_the_shared_gateways(self):
		settings = make_settings(("Shared", 1, None), ("BranchPay", 1, "CHR-BRANCH"))

		self.assertEqual(settings.get_default_gateway("CHR-OTHER"), "Shared")
		self.assertEqual([g["name"] for g in settings.get_offered_gateways("CHR-OTHER")], ["Shared"])

	def test_asking_for_no_church_offers_only_the_shared_gateways(self):
		"""A single-church site has no church rows, so nothing changes for it."""
		settings = make_settings(("Shared", 1, None))
		self.assertEqual([g["name"] for g in settings.get_offered_gateways()], ["Shared"])

	def test_wording_falls_back_to_the_site_wide_text(self):
		settings = frappe.new_doc("Cit Giving Settings")
		settings.thank_you_message = "Site thanks"
		settings.statement_acknowledgment = "Site wording"
		settings.append("church_wording", {"church": "CHR-BRANCH", "thank_you_message": "Branch thanks"})

		self.assertEqual(settings.get_thank_you_message("CHR-BRANCH"), "Branch thanks")
		self.assertEqual(settings.get_thank_you_message("CHR-OTHER"), "Site thanks")
		# The row fills in only what it sets; the rest still comes from the Single.
		self.assertEqual(settings.get_statement_acknowledgment("CHR-BRANCH"), "Site wording")
		self.assertEqual(settings.get_thank_you_message(), "Site thanks")


class TestWithoutThePaymentsApp(FrappeTestCase):
	"""Online payments are off on a site without the payments app, and say why."""

	def test_no_gateway_serves_any_church(self):
		settings = frappe.new_doc("Cit Giving Settings")
		settings.append("gateways", {"payment_gateway": "Stripe", "is_default": 1})

		with without_payments():
			self.assertEqual(settings.get_offered_gateways(), [])
			self.assertIsNone(settings.get_default_gateway())

	def test_online_giving_cannot_be_turned_on(self):
		settings = frappe.new_doc("Cit Giving Settings")
		settings.enabled = 0

		with without_payments():
			settings.validate()
			settings.enabled = 1
			with self.assertRaisesRegex(ValidationError, "Payments app"):
				settings.validate()

	def test_the_form_learns_that_the_app_is_missing(self):
		settings = frappe.new_doc("Cit Giving Settings")

		with without_payments():
			settings.onload()

		self.assertIs(settings.get_onload().is_payments_on, False)

	def test_a_checkout_is_refused_before_it_needs_the_app(self):
		reference = frappe._dict(doctype="Cit Online Donation", name="_Test Gift")

		with without_payments(), patch.dict("sys.modules", {"payments.utils": None}):
			with self.assertRaisesRegex(ValidationError, "No payment gateway"):
				get_payment_url(reference, 10, "USD", None, "Gift", "Gift")
