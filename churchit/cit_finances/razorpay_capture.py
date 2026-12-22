# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Razorpay's capture job from the payments app runs on every scheduler tick, so it stays stopped until a key exists."""

import frappe

CAPTURE_METHOD = "payments.payment_gateways.doctype.razorpay_settings.razorpay_settings.capture_payment"


def has_razorpay_key() -> bool:
	"""True when Razorpay Settings has an API key, or the site has a sandbox key for test payments."""
	return bool(frappe.db.get_single_value("Razorpay Settings", "api_key") or frappe.conf.sandbox_api_key)


def set_capture_job_stopped(is_stopped: bool) -> None:
	"""Stop or start the capture job. Frappe's job sync keeps this choice on migrate."""
	job = frappe.db.get_value(
		"Scheduled Job Type", {"method": CAPTURE_METHOD}, ["name", "stopped"], as_dict=True
	)
	if job and bool(job.stopped) != is_stopped:
		frappe.db.set_value("Scheduled Job Type", job.name, "stopped", int(is_stopped), update_modified=False)


def sync_capture_job(doc=None, method=None) -> None:
	"""on_update of Razorpay Settings: run the capture job while a key is saved."""
	set_capture_job_stopped(not has_razorpay_key())


def stop_idle_capture_job() -> None:
	"""after_migrate: stop the job on a site with no key. It starts again when a key is saved."""
	if "payments" in frappe.get_installed_apps() and not has_razorpay_key():
		set_capture_job_stopped(True)
