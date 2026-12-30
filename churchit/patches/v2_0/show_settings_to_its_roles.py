# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from churchit.cit_setup.doctype.cit_features.user_dock import sync_every_user


def execute():
	"""Hide Settings from the users who can only read its lists, now that it holds every module's settings."""
	sync_every_user()
