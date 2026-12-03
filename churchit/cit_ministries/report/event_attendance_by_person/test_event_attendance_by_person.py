# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from churchit.cit_ministries.report.church_attendance.test_church_attendance import GroupMeetings
from churchit.cit_ministries.report.event_attendance_by_person.event_attendance_by_person import (
	execute,
)
from churchit.tests.helpers import RollbackEachTest


class TestEventAttendanceByPerson(GroupMeetings, RollbackEachTest):
	event_field = "event"

	def rows(self, **filters):
		return execute(filters)[1]
