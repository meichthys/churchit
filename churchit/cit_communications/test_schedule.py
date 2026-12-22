# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from unittest import mock

import frappe
from frappe.utils import add_to_date, now_datetime

from churchit.cit_communications.schedule import (
	has_email_to_send,
	has_expired_hold,
	run_due_jobs,
	run_isolated,
)
from churchit.tests.helpers import RollbackEachTest

SEND = "churchit.cit_communications.doctype.cit_email.cit_email.send_scheduled"
RELEASE = "churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up.release_expired_holds"


class TestSchedule(RollbackEachTest):
	"""The five-minute entry loads a job only when its cheap query finds work, and a failed job spares the other."""

	def run_with(self, has_email: bool, has_hold: bool):
		path = "churchit.cit_communications.schedule"
		with (
			mock.patch(f"{path}.has_email_to_send", return_value=has_email),
			mock.patch(f"{path}.has_expired_hold", return_value=has_hold),
			mock.patch(SEND) as send,
			mock.patch(RELEASE) as release,
		):
			run_due_jobs()
		return send, release

	def test_nothing_due_runs_nothing(self):
		send, release = self.run_with(False, False)

		send.assert_not_called()
		release.assert_not_called()

	def test_each_job_runs_only_when_it_is_due(self):
		send, release = self.run_with(True, False)
		send.assert_called_once()
		release.assert_not_called()

		send, release = self.run_with(False, True)
		send.assert_not_called()
		release.assert_called_once()

	def test_a_failed_job_does_not_stop_the_other(self):
		def send_scheduled():
			raise RuntimeError("down")

		path = "churchit.cit_communications.schedule"
		with (
			mock.patch(f"{path}.has_email_to_send", return_value=True),
			mock.patch(f"{path}.has_expired_hold", return_value=True),
			mock.patch(SEND, new=send_scheduled),
			mock.patch(RELEASE) as release,
			mock.patch(f"{path}.frappe.db.rollback") as rollback,
			mock.patch(f"{path}.frappe.log_error") as log_error,
		):
			with self.assertRaises(RuntimeError):
				run_due_jobs()

		release.assert_called_once()
		rollback.assert_called_once()
		log_error.assert_called_once()

	def test_run_isolated_logs_and_returns_the_error(self):
		error = ValueError("bad")

		def broken():
			raise error

		with (
			mock.patch("churchit.cit_communications.schedule.frappe.db.rollback"),
			mock.patch("churchit.cit_communications.schedule.frappe.log_error") as log_error,
		):
			result = run_isolated(broken)

		self.assertIs(result, error)
		log_error.assert_called_once()

	def test_run_isolated_returns_nothing_on_success(self):
		self.assertIsNone(run_isolated(lambda: None))

	def test_email_query_sees_scheduled_and_sending_messages(self):
		frappe.db.delete("Cit Email")
		self.assertFalse(has_email_to_send())

		email = frappe.get_doc(
			{"doctype": "Cit Email", "subject": "_Test Due", "message": "<p>Hi</p>"}
		).insert()
		frappe.db.set_value("Cit Email", email.name, "status", "Scheduled")

		self.assertTrue(has_email_to_send())

	def test_hold_query_ignores_a_pending_sign_up_with_no_hold(self):
		frappe.db.delete("Cit Event Sign-Up")
		self.assertFalse(has_expired_hold())

	def test_hold_query_compares_against_now(self):
		with mock.patch("churchit.cit_communications.schedule.now_datetime") as now:
			now.return_value = add_to_date(now_datetime(), days=1)
			self.assertFalse(has_expired_hold())
