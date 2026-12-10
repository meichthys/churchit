# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the automatic sections of a Bulletin print, read from the rest of the app."""

import frappe
from frappe.utils import add_days, format_time, formatdate, getdate

from churchit.church_scope import church_filters
from churchit.cit_foundations.doctype.cit_church.cit_church import (
	ADDRESS_FIELDS,
	address_line,
	church_contact_details,
	get_church,
)
from churchit.cit_ministries.doctype.cit_event.cit_event import TIME_FORMAT, get_schedule_rows
from churchit.cit_people import celebrations
from churchit.cit_people.group_meetings import describe_schedule_time
from churchit.scripture import get_printable_passage
from churchit.utils import link_title

# The most groups the back cover lists by name. The rest are counted on one line, so the list
# stays above the contact details at the foot of the back cover.
MOST_GROUPS = 8


class BulletinSections:
	"""Content of the automatic sections of a Bulletin, for its print format.

	Mixed into the Bulletin document, so each property reads the bulletin's
	event and date and the shared Bulletin Settings.
	"""

	@property
	def settings(self):
		"""Bulletin Settings as this bulletin's church has them."""
		return frappe.get_cached_doc("Cit Bulletin Settings").for_church(self.church)

	@property
	def church_doc(self):
		"""The Church this bulletin is for, falling back to the site's church."""
		return frappe.get_cached_doc("Cit Church", self.church) if self.church else get_church()

	@property
	def contact_information(self):
		"""The church's name, address, phone, email and website."""
		church = self.church_doc
		contact = church_contact_details(church)
		address = None
		if church and church.address:
			address = frappe.db.get_value("Address", church.address, ADDRESS_FIELDS, as_dict=True)
		return frappe._dict(
			name=church.church_name if church else None,
			address=address_line(address),
			phone=contact.phone,
			email=contact.email,
			website=church.printed_website if church else None,
		)

	@property
	def order_of_worship(self):
		"""The event's schedule as (time, title, detail) rows."""
		return get_schedule_rows(self.event_doc)

	@property
	def church_roles(self):
		"""The configured positions with the people holding them on the event date."""
		roles = []
		for row in self.settings.roles:
			people = position_holders(row.position_type, self.event_date, self.church)
			if people:
				roles.append(frappe._dict(role=row.position_type, people=people))
		return roles

	@property
	def upcoming_events(self):
		"""Events in the days after this one, as (day, time, name) rows."""
		start = add_days(self.event_date, 1)
		end = add_days(self.event_date, self.settings.upcoming_events_days)
		events = frappe.get_all(
			"Cit Event",
			filters=church_filters(
				self.church, start_date=("between", [start, end]), name=("!=", self.event)
			),
			fields=["event_name", "start_date", "start_time", "all_day"],
			order_by="start_date asc, start_time asc",
		)
		return [
			frappe._dict(
				day=formatdate(event.start_date, "EEE, MMM d"),
				time=None
				if event.all_day or not event.start_time
				else format_time(event.start_time, TIME_FORMAT),
				name=event.event_name,
			)
			for event in events
		]

	@property
	def ministries(self):
		return frappe.get_all(
			"Cit Ministry",
			filters=church_filters(self.church, status="Active"),
			fields=["ministry_name", "mission_statement"],
			order_by="ministry_name asc",
		)

	@property
	def groups(self):
		"""The groups a visitor may join, as (name, when, more) for the back cover.

		The same groups as the website's Find a Group page: active, Public and Show in Portal. A
		bulletin goes to visitors, so it prints when each one meets and never where, since a group
		can meet in a home. *more* counts the groups past MOST_GROUPS.
		"""
		groups = frappe.get_all(
			"Cit Group",
			filters=church_filters(self.church, public=1, show_in_portal=1, status="Active"),
			fields=["name", "group_name"],
			order_by="group_name asc",
		)
		shown = groups[:MOST_GROUPS]
		meeting_times = get_meeting_times(self.church, [group.name for group in shown], self.event_date)
		return frappe._dict(
			rows=[frappe._dict(name=group.group_name, when=meeting_times.get(group.name)) for group in shown],
			more=len(groups) - len(shown),
		)

	@property
	def featured_missionary(self):
		"""The chosen missionary's title, photo, country and agency line, and mission statement."""
		if not self.missionary:
			return None
		missionary = frappe.get_cached_doc("Cit Missionary", self.missionary)
		agency = link_title("Cit Missionary Agency", missionary.agency) if missionary.agency else None
		return frappe._dict(
			title=missionary.title,
			photo=missionary.photo,
			where=" · ".join(filter(None, [missionary.country, agency])),
			mission_statement=missionary.mission_statement,
		)

	@property
	def verse_of_the_week(self):
		return self.get_passage(self.verse)

	@property
	def church_verse(self):
		"""The Church record's key verse, printed on the back cover."""
		church = self.church_doc
		return self.get_passage(church.church_verse) if church else None

	def get_passage(self, reference):
		"""A reference, with its text in the bulletin church's translation when the reader may see it."""
		return get_printable_passage(reference, self.church_doc.name if self.church_doc else None)

	@property
	def church_image(self):
		"""The Church record's logo or photo, printed on the front cover."""
		church = self.church_doc
		return church.image if church else None

	@property
	def birthdays(self):
		members_only = self.settings.birthday_scope == "Active Members"
		return celebrations.birthdays(*self.celebration_window, members_only=members_only, church=self.church)

	@property
	def anniversaries(self):
		members_only = self.settings.anniversary_scope == "Active Members"
		return celebrations.anniversaries(
			*self.celebration_window, members_only=members_only, church=self.church
		)

	@property
	def celebration_window(self):
		"""First and last day covered by the birthdays and anniversaries sections."""
		start = getdate(self.event_date)
		return start, add_days(start, max(self.settings.celebration_days, 1) - 1)

	@property
	def sermon_handouts(self):
		"""Handouts of the sermons on the event's schedule, each with its sermon."""
		handouts = []
		for item in self.event_doc.schedule:
			if item.item_type != "Cit Sermon" or not item.item:
				continue
			sermon = frappe.get_doc("Cit Sermon", item.item)
			if sermon.handout:
				handouts.append(
					frappe._dict(
						sermon=sermon,
						handout=frappe.get_doc("Cit Sermon Handout", sermon.handout),
						preacher=link_title("Cit Person", sermon.prepared_by) if sermon.prepared_by else None,
					)
				)
		return handouts

	@property
	def event_doc(self):
		return frappe.get_doc("Cit Event", self.event)


def position_holders(position_type, on_date, church=None):
	"""Full names of the people holding *position_type* on *on_date*, alphabetically."""
	# church-scope: scoped by the church the bulletin passes in
	Position = frappe.qb.DocType("Cit Position")
	Person = frappe.qb.DocType("Cit Person")
	query = (
		frappe.qb.from_(Position)
		.join(Person)
		.on(Position.parent == Person.name)
		.select(Person.full_name)
		.where((Position.parenttype == "Cit Person") & (Position.position == position_type))
		.where(Position.start_date.isnull() | (Position.start_date <= on_date))
		.where(Position.end_date.isnull() | (Position.end_date >= on_date))
		.orderby(Person.full_name)
	)
	if church:
		query = query.where(Person.church == church)
	return query.run(pluck=True)


def get_meeting_times(church, groups, on_date):
	"""When each of *groups* meets, such as "Weekly on Tuesday at 7:00 PM", from its first schedule
	that still runs on *on_date*."""
	if not groups:
		return {}
	schedules = frappe.get_all(
		"Cit Event",
		filters=church_filters(church, auto_repeat=1, group=("in", groups)),
		fields=[
			"group",
			"start_date",
			"start_time",
			"all_day",
			"repeat_until",
			"repeat_frequency",
			"repeat_interval",
			"repeat_day_of_week",
			"repeat_monthly_by",
			"repeat_week_of_month",
			"repeat_month_day",
		],
		order_by="creation asc",
	)
	times = {}
	for schedule in schedules:
		if schedule.group in times or (
			schedule.repeat_until and getdate(schedule.repeat_until) < getdate(on_date)
		):
			continue
		times[schedule.group] = describe_schedule_time(schedule)
	return times
