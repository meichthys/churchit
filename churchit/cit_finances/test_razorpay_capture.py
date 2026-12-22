# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe
from frappe.core.doctype.scheduled_job_type.scheduled_job_type import sync_jobs

from churchit.cit_finances.razorpay_capture import (
	CAPTURE_METHOD,
	stop_idle_capture_job,
)
from churchit.tests.helpers import RollbackEachTest


class TestRazorpayCapture(RollbackEachTest):
	"""The payments app's capture job runs only on a site where Razorpay has a key."""

	def setUp(self):
		super().setUp()
		if "payments" not in frappe.get_installed_apps():
			self.skipTest("The payments app is not installed.")
		self.settings = frappe.get_doc("Razorpay Settings")

	def is_stopped(self) -> bool:
		return bool(frappe.db.get_value("Scheduled Job Type", {"method": CAPTURE_METHOD}, "stopped"))

	def save_key(self, key: str | None):
		self.settings.api_key = key
		self.settings.flags.ignore_mandatory = True
		self.settings.flags.ignore_validate = True
		self.settings.save(ignore_permissions=True)

	def test_saving_a_key_starts_the_job_and_clearing_it_stops_it(self):
		self.save_key("rzp_test_key")
		self.assertFalse(self.is_stopped())

		self.save_key(None)
		self.assertTrue(self.is_stopped())

	def test_migrate_stops_the_job_without_a_key_and_leaves_it_with_one(self):
		self.save_key("rzp_test_key")
		stop_idle_capture_job()
		self.assertFalse(self.is_stopped())

		self.save_key(None)
		frappe.db.set_value("Scheduled Job Type", {"method": CAPTURE_METHOD}, "stopped", 0)
		stop_idle_capture_job()
		self.assertTrue(self.is_stopped())

	def test_the_job_sync_keeps_the_job_stopped(self):
		self.save_key(None)

		sync_jobs()

		self.assertTrue(self.is_stopped())
