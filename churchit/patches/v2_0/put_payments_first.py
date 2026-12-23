# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from churchit.cit_setup.app_order import put_payments_first


def execute():
	"""A Payments app that was installed after Churchit saved web forms with its own unsafe copy."""
	put_payments_first()
