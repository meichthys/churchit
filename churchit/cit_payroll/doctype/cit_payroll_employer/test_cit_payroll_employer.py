# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest.mock import patch

import frappe
from frappe.tests.classes.context_managers import patch_hooks

from churchit.cit_finances.doctype.cit_giving_settings.cit_giving_settings import get_currency
from churchit.cit_payroll.packs import CALCULATE, PACKS_HOOK, RecordOnly
from churchit.tests.helpers import RollbackEachTest, force_single_church, make_two_churches
from churchit.tests.payroll_helpers import make_employer, make_worker


class NewZealand(RecordOnly):
	"""A pack that works nothing out."""


class TestPayrollEmployer(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()

	def test_a_church_lists_an_employer_once(self):
		make_employer("_Test Twice Church")

		self.assertRaisesRegex(
			frappe.ValidationError, "already an employer", make_employer, "_Test Twice Church"
		)

	def test_calculate_needs_a_pack_for_the_country(self):
		"""The field is not offered without one, but an import or a changed country could still ask for it."""
		self.assertRaisesRegex(
			frappe.ValidationError, "Choose Record Only", make_employer, calculation=CALCULATE
		)

	def test_calculate_needs_a_pack_in_the_currency_of_the_funds(self):
		"""Nothing converts money, so tax in one currency can't be taken from pay in another."""
		with patch_hooks({PACKS_HOOK: {"nz": [f"{__name__}.NewZealand"]}}):
			with patch.object(NewZealand, "currency", "XTS"):
				self.assertRaisesRegex(
					frappe.ValidationError, "your funds are in", make_employer, calculation=CALCULATE
				)
			with patch.object(NewZealand, "currency", get_currency()):
				self.assertEqual(make_employer(calculation=CALCULATE).calculation, CALCULATE)


class TestEmployersOfTwoChurches(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_root, cls.branch_a, cls.branch_b = make_two_churches()

	def test_pay_never_comes_from_another_churchs_fund(self):
		theirs = make_employer("_Test Their Church", self.branch_b)
		mine = make_employer("_Test My Church", self.branch_a)

		for field in ("pay_expense_type", "share_expense_type"):
			mine.reload()
			mine.set(field, theirs.get(field))
			with self.assertRaisesRegex(frappe.PermissionError, "belongs to another church", msg=field):
				mine.save(ignore_permissions=True)

	def test_an_employer_with_workers_stays_with_its_church(self):
		"""The workers and their pay slips took their church from it."""
		employer = make_employer()
		employer.church = self.branch_a
		employer.save(ignore_permissions=True)
		make_worker(employer)

		employer.church = self.branch_b
		with self.assertRaisesRegex(frappe.ValidationError, "has workers"):
			employer.save(ignore_permissions=True)
