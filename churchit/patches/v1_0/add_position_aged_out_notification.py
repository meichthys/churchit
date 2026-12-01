# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Give existing sites the Position Aged Out Notification. A site's own changes to it stay."""

from churchit.church_people.doctype.position_type.position_type import (
	create_position_aged_out_notification,
)


def execute():
	create_position_aged_out_notification()
