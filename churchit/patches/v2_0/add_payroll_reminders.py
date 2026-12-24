# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from churchit.cit_payroll.reminders import create_reminders


def execute():
	"""Remind those who run payroll of what is due."""
	create_reminders()
