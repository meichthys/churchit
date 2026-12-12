# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The lines churchit wrote into records that the church owns, before and after the rename.

Install inserts these records once and migrate never syncs them again: the starter Web Pages, the
Notifications and Email Templates that churchit inserts, the Unknown attendance type (the other types are
fixtures, which migrate imports again), the General ministry and the portal menu. Each pair is one line as
churchit wrote it before the rename and as the renamed code writes it now, taken from the rename's change to
the template or code constant. Keys are (doctype, name, field); a field written as "table.field" is in the
rows of that child table, and a doctype in TITLE_FIELDS gives the record's title for its name.

NOTIFICATION_TEXT holds the same pairs for the Notifications that churchit ships, keyed by (new name,
field). Migrate syncs those, but production cannot turn one on, so a church duplicates it, and its copy
keeps the old lines.

STARTER_NAMES holds the inserted records whose name changed, and ROUTES the shipped pages whose route
changed, which the portal menu and the page switches of Church Features keep.
"""

# The field of the title of a starter record that a number names, such as the General ministry MIN-001.
TITLE_FIELDS = {"Cit Ministry": "ministry_name"}
STARTER_NAMES = {"Notification": {"Church Task Due": "Task Due"}}
ROUTES = {"function-sign-up": "event-sign-up"}

STARTER_TEXT = {
	("Cit Event Attendance Type", "Unknown", "description"): (
		(
			"Attendance was not tracked for this function.",
			"Attendance was not tracked for this event.",
		),
	),
	("Cit Ministry", "General", "mission_statement"): (
		(
			"The default ministry for general church functions.",
			"The default ministry for general church events.",
		),
	),
	("Email Template", "Ministry Team Decline", "response_html"): (
		(
			"<p>{{ person_name | e }} declined to serve as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ function | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
			"<p>{{ person_name | e }} declined to serve as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ event | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
		),
	),
	("Email Template", "Ministry Team Reminder", "response_html"): (
		(
			"<p>This is a reminder that you serve as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ function | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
			"<p>This is a reminder that you serve as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ event | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
		),
	),
	("Email Template", "Ministry Team Reminder", "subject"): (
		(
			"Reminder: {{ position }} at {{ function }} on {{ date }}",
			"Reminder: {{ position }} at {{ event }} on {{ date }}",
		),
	),
	("Email Template", "Ministry Team Replacement", "response_html"): (
		(
			"<p>{{ replacement_name | e }} accepted your request and serves in your place as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ function | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}. You no longer serve at this function.</p>",
			"<p>{{ replacement_name | e }} accepted your request and serves in your place as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ event | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}. You no longer serve at this event.</p>",
		),
		(
			"<p>{{ replacement_name | e }} cannot serve in your place as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ function | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}. You still serve at this function.</p>",
			"<p>{{ replacement_name | e }} cannot serve in your place as <strong>{{ position | e }}</strong> ({{ ministry | e }}) at {{ event | e }} on {{ date }}{% if time %} at {{ time }}{% endif %}. You still serve at this event.</p>",
		),
	),
	("Email Template", "Ministry Team Request", "response_html"): (
		(
			'  <li><strong>{{ request.position | e }}</strong> ({{ request.ministry | e }}) at {{ request.function | e }}, {{ request.date }}{% if request.time %} at {{ request.time }}{% endif %}: <a href="{{ request.response_link }}">Accept or decline</a></li>',
			'  <li><strong>{{ request.position | e }}</strong> ({{ request.ministry | e }}) at {{ request.event | e }}, {{ request.date }}{% if request.time %} at {{ request.time }}{% endif %}: <a href="{{ request.response_link }}">Accept or decline</a></li>',
		),
	),
	("Email Template", "Sign-Up Confirmation", "response_html"): (
		(
			"<p>You are registered for <strong>{{ function_name | e }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
			"<p>You are registered for <strong>{{ event_name | e }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
		),
	),
	("Email Template", "Sign-Up Confirmation", "subject"): (
		(
			"You are registered for {{ function_name }}",
			"You are registered for {{ event_name }}",
		),
	),
	("Email Template", "Sign-Up Payment Due", "response_html"): (
		(
			"<p>Thank you for registering for <strong>{{ function_name | e }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}. Your place is held for you until {{ pay_by }}. The amount due is {{ amount }}.</p>",
			"<p>Thank you for registering for <strong>{{ event_name | e }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}. Your place is held for you until {{ pay_by }}. The amount due is {{ amount }}.</p>",
		),
	),
	("Email Template", "Sign-Up Payment Due", "subject"): (
		(
			"Payment due for {{ function_name }}",
			"Payment due for {{ event_name }}",
		),
	),
	("Email Template", "Sign-Up Reminder", "response_html"): (
		(
			"<p>This is a reminder that you signed up for <strong>{{ function_name }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
			"<p>This is a reminder that you signed up for <strong>{{ event_name }}</strong> on {{ date }}{% if time %} at {{ time }}{% endif %}.</p>",
		),
	),
	("Email Template", "Sign-Up Reminder", "subject"): (
		(
			"Reminder: {{ function_name }} on {{ date }}",
			"Reminder: {{ event_name }} on {{ date }}",
		),
	),
	("Notification", "Approved Prayer Request for the Prayer Team", "message"): (
		(
			'  {% if doc.requestor %}<li><strong>From:</strong> {{ frappe.db.get_value("Person", doc.requestor, "full_name") | e }}</li>{% elif doc.owner == "Guest" %}<li><strong>From:</strong> A guest on the website</li>{% endif %}',
			'  {% if doc.requestor %}<li><strong>From:</strong> {{ frappe.db.get_value("Cit Person", doc.requestor, "full_name") | e }}</li>{% elif doc.owner == "Guest" %}<li><strong>From:</strong> A guest on the website</li>{% endif %}',
		),
	),
	("Notification", "Care Request Overdue", "message"): (
		(
			'  <li><strong>Caregiver:</strong> {% if doc.caregiver %}{{ frappe.db.get_value("Person", doc.caregiver, "full_name") | e }}{% else %}Nobody yet{% endif %}</li>',
			'  <li><strong>Caregiver:</strong> {% if doc.caregiver %}{{ frappe.db.get_value("Cit Person", doc.caregiver, "full_name") | e }}{% else %}Nobody yet{% endif %}</li>',
		),
	),
	("Notification", "Care Request Overdue", "recipients.cc"): (
		(
			'{{ frappe.db.get_value("Email Address", {"parenttype": "Person", "parent": doc.caregiver, "is_primary": 1}, "email_address") or "" }}',
			'{{ frappe.db.get_value("Cit Email Address", {"parenttype": "Cit Person", "parent": doc.caregiver, "is_primary": 1}, "email_address") or "" }}',
		),
	),
	("Notification", "New Alms Request", "message"): (
		(
			'{% set recipient_field = {"Person": "full_name", "Family": "family_name"}.get(doc.recipient_type) %}',
			'{% set recipient_field = {"Cit Person": "full_name", "Cit Family": "family_name"}.get(doc.recipient_type) %}',
		),
		(
			'  <li><strong>Requested by:</strong> {{ frappe.db.get_value("Person", doc.requestor, "full_name") | e }}</li>',
			'  <li><strong>Requested by:</strong> {{ frappe.db.get_value("Cit Person", doc.requestor, "full_name") | e }}</li>',
		),
	),
	("Notification", "New Care Request", "message"): (
		(
			'  <li><strong>Caregiver:</strong> {% if doc.caregiver %}{{ frappe.db.get_value("Person", doc.caregiver, "full_name") | e }}{% else %}None yet. Choose one on the request.{% endif %}</li>',
			'  <li><strong>Caregiver:</strong> {% if doc.caregiver %}{{ frappe.db.get_value("Cit Person", doc.caregiver, "full_name") | e }}{% else %}None yet. Choose one on the request.{% endif %}</li>',
		),
	),
	("Notification", "New Prayer Request for the Prayer Team", "message"): (
		(
			'  {% if doc.requestor %}<li><strong>From:</strong> {{ frappe.db.get_value("Person", doc.requestor, "full_name") | e }}</li>{% elif doc.owner == "Guest" %}<li><strong>From:</strong> A guest on the website</li>{% endif %}',
			'  {% if doc.requestor %}<li><strong>From:</strong> {{ frappe.db.get_value("Cit Person", doc.requestor, "full_name") | e }}</li>{% elif doc.owner == "Guest" %}<li><strong>From:</strong> A guest on the website</li>{% endif %}',
		),
	),
	("Notification", "Room Booking Decided", "message"): (
		(
			'  {% if doc.room %}<li><strong>Room:</strong> {{ frappe.db.get_value("Room", doc.room, "room_name") }}</li>{% endif %}',
			'  {% if doc.room %}<li><strong>Room:</strong> {{ frappe.db.get_value("Cit Room", doc.room, "room_name") }}</li>{% endif %}',
		),
	),
	("Notification", "Visitation Follow-Up Due", "recipients.cc"): (
		(
			'{{ frappe.db.get_value("Email Address", {"parenttype": "Person", "parent": doc.visited_by, "is_primary": 1}, "email_address") or "" }}',
			'{{ frappe.db.get_value("Cit Email Address", {"parenttype": "Cit Person", "parent": doc.visited_by, "is_primary": 1}, "email_address") or "" }}',
		),
	),
	("Portal Settings", "Portal Settings", "menu.title"): (
		(
			"Function Sign-Ups",
			"Event Sign-Ups",
		),
	),
	("Web Page", "beliefs", "main_section_html"): (
		(
			'{% set belief_docs = frappe.get_list("Belief", fields=["name", "title", "belief_statement", "bible_references"], filters=selected_church_filters(publish=1), ignore_permissions=True) %}',
			'{% set belief_docs = frappe.get_list("Cit Belief", fields=["name", "title", "belief_statement", "bible_references"], filters=selected_church_filters(publish=1), ignore_permissions=True) %}',
		),
	),
	("Web Page", "home", "main_section_html"): (
		(
			'\t"Function",',
			'\t"Cit Event",',
		),
		(
			'\tfields=["name", "function_name", "title", "start_date", "start_time", "all_day", "description"],',
			'\tfields=["name", "event_name", "title", "start_date", "start_time", "all_day", "description"],',
		),
		(
			'\t"Sermon",',
			'\t"Cit Sermon",',
		),
		(
			'\t{"number": frappe.db.count("Ministry", selected_church_filters(publish=1)), "label": _("Ministries")},',
			'\t{"number": frappe.db.count("Cit Ministry", selected_church_filters(publish=1)), "label": _("Ministries")},',
		),
		(
			'\t{"number": frappe.db.count("Missionary", selected_church_filters(publish=1)), "label": _("Missionaries supported")},',
			'\t{"number": frappe.db.count("Cit Missionary", selected_church_filters(publish=1)), "label": _("Missionaries supported")},',
		),
		(
			'\t{"number": frappe.db.count("Sermon", selected_church_filters(publish=1)) if sermons_on else 0, "label": _("Sermons online")},',
			'\t{"number": frappe.db.count("Cit Sermon", selected_church_filters(publish=1)) if sermons_on else 0, "label": _("Sermons online")},',
		),
		(
			'\t\t\t<h2 class="home-aside-title" id="home-next-gathering">{{ next_up.function_name or next_up.title }}</h2>',
			'\t\t\t<h2 class="home-aside-title" id="home-next-gathering">{{ next_up.event_name or next_up.title }}</h2>',
		),
		(
			'\t\t\t<div class="home-panel-meta">{{ frappe.db.get_value("Person", latest.prepared_by, "full_name") }}</div>',
			'\t\t\t<div class="home-panel-meta">{{ frappe.db.get_value("Cit Person", latest.prepared_by, "full_name") }}</div>',
		),
		(
			'\t\t\t\t\t<span class="home-schedule-name">{{ event.function_name or event.title }}</span>',
			'\t\t\t\t\t<span class="home-schedule-name">{{ event.event_name or event.title }}</span>',
		),
	),
	("Web Page", "ministries", "main_section_html"): (
		(
			'{% set ministry_docs = frappe.get_list("Ministry", fields=["name", "ministry_name", "start_date", "description", "mission_statement"], filters=selected_church_filters(publish=1, status="Active"), ignore_permissions=True, order_by="ministry_name asc") %}',
			'{% set ministry_docs = frappe.get_list("Cit Ministry", fields=["name", "ministry_name", "start_date", "description", "mission_statement"], filters=selected_church_filters(publish=1, status="Active"), ignore_permissions=True, order_by="ministry_name asc") %}',
		),
	),
	("Web Page", "missions", "main_section_html"): (
		(
			'{% set missionary_docs = frappe.get_list("Missionary", fields=["name", "title", "agency", "photo", "country", "website", "sensitive"], filters=selected_church_filters(publish=1, status=("!=", "Inactive")), ignore_permissions=True) %}',
			'{% set missionary_docs = frappe.get_list("Cit Missionary", fields=["name", "title", "agency", "photo", "country", "website", "sensitive"], filters=selected_church_filters(publish=1, status=("!=", "Inactive")), ignore_permissions=True) %}',
		),
		(
			'{%- set agency_names = dict(frappe.get_all("Missionary Agency", filters={"name": ("in", agency_ids)}, fields=["name", "agency_name"], as_list=True)) if agency_ids else {} -%}',
			'{%- set agency_names = dict(frappe.get_all("Cit Missionary Agency", filters={"name": ("in", agency_ids)}, fields=["name", "agency_name"], as_list=True)) if agency_ids else {} -%}',
		),
	),
	("Web Page", "sermons", "main_section_html"): (
		(
			'    "Sermon",',
			'    "Cit Sermon",',
		),
		(
			'{%- for series in (frappe.get_all("Sermon Series", fields=["name", "series_name", "description", "image"], filters=selected_church_filters(publish=1, name=("in", page_series_ids)), ignore_permissions=True) if page_series_ids else []) -%}',
			'{%- for series in (frappe.get_all("Cit Sermon Series", fields=["name", "series_name", "description", "image"], filters=selected_church_filters(publish=1, name=("in", page_series_ids)), ignore_permissions=True) if page_series_ids else []) -%}',
		),
		(
			'{%- set preachers = dict(frappe.get_all("Person", filters={"name": ("in", preacher_ids)}, fields=["name", "full_name"], as_list=True)) if preacher_ids else {} -%}',
			'{%- set preachers = dict(frappe.get_all("Cit Person", filters={"name": ("in", preacher_ids)}, fields=["name", "full_name"], as_list=True)) if preacher_ids else {} -%}',
		),
		(
			'<div id="sermon-list" data-live="Sermon,Sermon Series">',
			'<div id="sermon-list" data-live="Cit Sermon,Cit Sermon Series">',
		),
	),
}

NOTIFICATION_TEXT = {
	("Anniversary Greeting", "message"): (
		(
			"<p>Dear {{ doc.first_name }}{% if doc.spouse %} and {{ frappe.db.get_value('Person', doc.spouse, 'first_name') }}{% endif %},</p>",
			"<p>Dear {{ doc.first_name }}{% if doc.spouse %} and {{ frappe.db.get_value('Cit Person', doc.spouse, 'first_name') }}{% endif %},</p>",
		),
	),
	("Consent Renewal", "message"): (
		(
			'<p>Dear {{ frappe.db.get_value("Person", doc.person, "first_name") }},</p>',
			'<p>Dear {{ frappe.db.get_value("Cit Person", doc.person, "first_name") }},</p>',
		),
	),
	("Consent Renewal", "recipients.cc"): (
		(
			'{{ frappe.db.get_value("Email Address", {"parenttype": "Person", "parent": doc.person, "is_primary": 1}, "email_address") or "" }}',
			'{{ frappe.db.get_value("Cit Email Address", {"parenttype": "Cit Person", "parent": doc.person, "is_primary": 1}, "email_address") or "" }}',
		),
	),
	("Event Reminder 24h", "message"): (
		(
			"<p>This is a reminder that <strong>{{ doc.function_name }}</strong> is tomorrow.</p>",
			"<p>This is a reminder that <strong>{{ doc.event_name }}</strong> is tomorrow.</p>",
		),
	),
	("Event Reminder 24h", "subject"): (
		(
			"Tomorrow: {{ doc.function_name }}",
			"Tomorrow: {{ doc.event_name }}",
		),
	),
	("Expense Pending Approval", "message"): (
		(
			"  <li><strong>Fund:</strong> {{ (doc.associated_fund and frappe.db.get_value('Fund', doc.associated_fund, 'fund')) or 'Not set' }}</li>",
			"  <li><strong>Fund:</strong> {{ (doc.associated_fund and frappe.db.get_value('Cit Fund', doc.associated_fund, 'fund')) or 'Not set' }}</li>",
		),
	),
	("Position Term Ending", "message"): (
		(
			'  <li><strong>Person:</strong> {{ frappe.db.get_value("Person", doc.parent, "full_name") or doc.parent }}</li>',
			'  <li><strong>Person:</strong> {{ frappe.db.get_value("Cit Person", doc.parent, "full_name") or doc.parent }}</li>',
		),
		(
			'  <li><strong>Position:</strong> {{ frappe.db.get_value("Position Type", doc.position, "position") or doc.position }}</li>',
			'  <li><strong>Position:</strong> {{ frappe.db.get_value("Cit Position Type", doc.position, "position") or doc.position }}</li>',
		),
	),
	("Position Term Ending", "subject"): (
		(
			"Position term ending in 30 days: {{ doc.position }} ({{ frappe.db.get_value('Person', doc.parent, 'full_name') }})",
			"Position term ending in 30 days: {{ doc.position }} ({{ frappe.db.get_value('Cit Person', doc.parent, 'full_name') }})",
		),
	),
	("Visitor Follow-Up", "message"): (
		(
			'  {% if doc.family %}<li><strong>Family:</strong> {{ frappe.db.get_value("Family", doc.family, "family_name") or doc.family }}</li>{% endif %}',
			'  {% if doc.family %}<li><strong>Family:</strong> {{ frappe.db.get_value("Cit Family", doc.family, "family_name") or doc.family }}</li>{% endif %}',
		),
	),
}
