# Frappe reads every public name in this module as a hook, so an imported value takes a private name.
from churchit.moved_methods import MOVED_METHODS as _moved_methods

app_name = "churchit"
app_title = "Churchit"
app_publisher = "meichthys"
app_description = "A church management app."
app_email = "church@meichthys.com"
app_license = "mit"
app_logo_url = "/assets/churchit/media/church_logo.png"
develop_version = "develop"

# Frappe's method discovery shows agents the source of churchit's whitelisted methods (A0.3).
expose_discovery_source = True

update_website_context = "churchit.cit_website.context.update_website_context"
before_request = [
	"churchit.cit_website.context.before_request",
	"churchit.client.refuse_filters_as_names",
]

fixtures = [
	{
		"dt": "Custom Field",
		# The module filter keeps out the fields other apps, such as ERPNext, add to the same doctypes.
		"filters": [
			["dt", "in", ["Communication", "Contact Us Settings", "Portal Settings"]],
			["module", "=", "Cit Customizations"],
		],
	},
	{
		"dt": "Property Setter",
		# Address setters have no module and ERPNext adds its own, so they are named.
		"or_filters": [
			["doc_type", "in", ["About Us Settings", "Contact Us Settings", "Website Settings"]],
			[
				"name",
				"in",
				[
					"Address-address_type-default",
					"Address-disabled-depends_on",
					"Address-disabled-description",
					"Address-main-field_order",
					"Address-main-search_fields",
					"Address-main-show_title_field_in_link",
					"Address-main-title_field",
					"Address-state-fieldtype",
					"Web Page-full_width-default",
					"Web Page-show_title-default",
				],
			],
		],
	},
	{"dt": "Role", "filters": [["Name", "like", "Church%"]]},
	{"dt": "Role Profile", "filters": [["Name", "like", "Church%"]]},
	# These attendance types are fixtures since they are referenced in code (attendance total calculation, sign-up, check-in, and the portal Attendance page).
	{
		"dt": "Cit Event Attendance Type",
		"filters": [["type", "in", ["Confirmed", "Assumed", "Signed-Up", "Checked-In", "Absent"]]],
	},
	{"dt": "Notification", "filters": [["module", "like", "Cit%"]]},
	# The map block on the Missions workspace and the preview on Web Site.
	# App-owned: the workspace JSON references each by name and is re-synced on
	# every migrate, so they have to be re-applied alongside it.
	{
		"dt": "Custom HTML Block",
		"filters": [["name", "in", ["MissionaryMap", "ModuleShortcuts", "WebsitePreview", "WeeklyAINote"]]],
	},
]
# Apps
# ------------------

# The Churchit tile on the Apps screen, which opens on Summary. Only desk users get it, because Frappe
# sends a member who signs in to their tile's route instead of the Church User home page, the portal.
# The setup wizard's first screen shows the logo and setup_wizard_text while no other app sets one.
add_to_apps_screen = [
	{
		"name": "churchit",
		"logo": app_logo_url,
		"title": app_title,
		"route": "/desk/summary",
		"has_permission": "frappe.permissions.is_system_user",
		"setup_wizard_text": "Let's get your church set up. It only takes a few minutes.",
	}
]

# Other IBTools apps on the site, such as Evangelizeit, find Churchit through these hooks, never by its name.
ibt_people_provider = "churchit.cit_people.people_provider"
ibt_palette_style = "churchit.cit_website.palette.get_palette_style"

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = ["/assets/churchit/css/desk.css", "/assets/churchit/css/pwa.css"]
app_include_js = [
	"/assets/churchit/js/help_icon_on_form.js",
	"/assets/churchit/js/church_utils.js",
	"/assets/churchit/js/published_fields_indicator.js",
	"/assets/churchit/js/contact_tables.js",
	"/assets/churchit/js/name_tags.js",
	"/assets/churchit/js/people_actions.js",
	"/assets/churchit/js/bible_reference.js",
	"/assets/churchit/js/questions.js",
	"/assets/churchit/js/merge_choices.js",
	"/assets/churchit/js/pwa.js",
	"/assets/churchit/js/ai_drafts.js",
	"/assets/churchit/js/ai_actions.js",
	"/assets/churchit/js/ai_writing.js",
	"/assets/churchit/js/ai_people.js",
	"/assets/churchit/js/desk_search.js",
]

# include js, css files in header of web template
# The website's look for every Website Theme ("Order of Service", the member app's look); the theme's
# palette colors it (cit_website/palette.py).
web_include_css = [
	"/assets/churchit/css/fonts.css",
	"/assets/churchit/css/order_of_service.css",
	"/assets/churchit/css/website.css",
	"/assets/churchit/css/pwa.css",
]
web_include_js = [
	"/assets/churchit/js/site_church.js",
	"/assets/churchit/js/website_live.js",
	"/assets/churchit/js/missions_map.js",
	"/assets/churchit/js/nav_active_state.js",
	"/assets/churchit/js/pwa.js",
	"/assets/churchit/js/questions.js",
	"/assets/churchit/js/login_portal_button.js",
]

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	# Filters the payments app's unfiltered "Gateway Settings" doctype picker.
	"Payment Gateway": "public/js/payment_gateway.js",
	# Suggests the states of the address's country.
	"Address": "public/js/address.js",
	# Offers to un-publish the Web Page behind a removed navbar/footer link.
	"Website Settings": "public/js/website_settings.js",
	# A QR code of a web form's address, to print on a bulletin or a welcome card.
	"Web Form": "public/js/web_form_qr.js",
	# Translate with AI: a draft translation of a public page, for a fluent person to check.
	"Web Page": "public/js/web_page_ai.js",
	# How to use a shipped notification, which cannot be turned on: duplicate it.
	"Notification": "public/js/notification.js",
}
doctype_list_js = {
	# Names each notification as the manuals do, not by its subject template.
	"Notification": "public/js/notification_list.js",
	# Asks for a worker and their US tax answers in one window.
	"Cit Payroll Worker": "cit_payroll_us/add_worker.js",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
app_include_icons = ["/assets/churchit/icons/church.svg"]

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

website_redirects = [
	{"source": "/index", "target": "/home"},
	# Newsletters are member-only, managed via the portal (/preferences)
	# and delivered by email. Keep the public Frappe newsletter web view off the site.
	{"source": r"/newsletters.*", "target": "/home"},
	# The preferences page replaced the newsletter subscription page.
	{"source": "/newsletter-subscription", "target": "/portal/preferences"},
	# The member app's page file; the app runs at /portal.
	{"source": "/member_portal", "target": "/portal", "redirect_http_status": 302},
	# The member app (frontend/) replaced the member pages and web forms. Their links (emails, bookmarks,
	# the installed app's shortcuts) open the same page in the app, /<route>/<rest> as
	# /portal/<route>/<rest> with the query string. 302, because a browser keeps a 301 for good.
	*(
		{
			"source": rf"/{route}(/.*)?",
			"target": rf"/portal/{route}\1",
			"redirect_http_status": 302,
			"forward_query_parameters": True,
		}
		for route in (
			"household",
			"personal-details",
			"preferences",
			"directory",
			"attendance",
			"event-sign-up",
			"ministry-team",
			"room-request",
			"groups",
			"group-files",
			"group-leader",
			"prayer-request",
			"community-prayer-requests",
			"care-request",
			"alms-request",
			"memorize",
			"pledge",
		)
	),
	# The digital bulletin (?name=) stays a page of its own; the list moves into the app, with any other
	# query string (?church=, a mail tool's utm_ tags).
	{
		"source": r"/bulletins(\?(?!(?:.*&)?name=).*)?",
		"target": "/portal/bulletins",
		"redirect_http_status": 302,
		"match_with_query_string": True,
	},
	# A giving statement opens in the app: /statements?name=X at /portal/statements/X.
	{
		"source": r"/statements\?(?:.*&)?name=([^&]+).*",
		"target": r"/portal/statements/\1",
		"redirect_http_status": 302,
		"match_with_query_string": True,
	},
	{
		"source": r"/statements(\?.*)?",
		"target": "/portal/statements",
		"redirect_http_status": 302,
		"match_with_query_string": True,
	},
]

# One page per published sermon. A sermon name can hold a slash. The member app (frontend/) draws
# /portal and every path under it in one page; <path:> needs at least one character, hence two rules.
website_route_rules = [
	{"from_route": "/sermon/<path:name>", "to_route": "sermon"},
	{"from_route": "/portal", "to_route": "member_portal"},
	{"from_route": "/portal/<path:app_path>", "to_route": "member_portal"},
]

# /app-start, where the installed app opens. With the public website off, a guest gets the login
# page. Shipped pages a church switched off answer 404 before Frappe's own renderers or its page
# cache run, and members-only Web Pages send guests to the login page.
page_renderer = [
	"churchit.cit_website.pwa.AppStartPage",
	"churchit.cit_website.pages.ClosedWebsitePage",
	"churchit.cit_website.pages.SwitchedOffPage",
	"churchit.cit_website.pages.MembersOnlyPage",
]

# A members-only Web Page stays out of guest search, a switched-off web form takes no submission, and a
# Notification sends no email while no Email Account can send it.
extend_doctype_class = {
	"Web Page": ["churchit.cit_website.pages.MembersOnlyWebPage"],
	"Web Form": ["churchit.cit_website.pages.SwitchedOffWebForm"],
	"Notification": ["churchit.cit_communications.outgoing_email.EmailOnlyWithAnAccount"],
	"Email Template": ["churchit.cit_communications.sending.ChurchNameInEmailTemplates"],
	"Web Form Request": ["churchit.cit_people.details_link.ClosedToRestrictedChildren"],
	"Auto Email Report": ["churchit.confidential.NeverMailsConfidentialReports"],
}

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

jinja = {
	"methods": [
		"churchit.cit_communications.consent.consent_renewal_link",
		"churchit.cit_finances.doctype.cit_giving_statement.cit_giving_statement.statement_header",
		"churchit.cit_foundations.doctype.cit_church.cit_church.church_name",
		"churchit.cit_foundations.doctype.cit_church.cit_church.get_church",
		"churchit.cit_foundations.doctype.cit_church.cit_church.get_letterhead_church",
		"churchit.cit_people.contact_cards.get_address_holder",
		"churchit.cit_people.household.salutation",
		"churchit.church_scope.church_filters",
		"churchit.church_scope.selected_church_filters",
		# What the church's Web Template blocks show (cit_website/web_template).
		"churchit.cit_website.blocks.get_church_announcements",
		"churchit.cit_website.blocks.get_church_events",
		"churchit.cit_website.blocks.get_church_ministries",
		"churchit.cit_website.blocks.get_church_next_steps",
		"churchit.cit_website.blocks.get_church_sermons",
		"churchit.cit_website.blocks.get_church_visit",
		"churchit.cit_website.blocks.get_church_welcome",
		"churchit.cit_website.pages.get_switched_off_pages",
		"churchit.scripture.get_passage_text",
		"churchit.www.podcast.get_feed_url",
		# The Member QR Card print format draws its code with Frappe's own QR function.
		"frappe.utils.print_format_generator.get_qr_code",
	]
}

# Who works out the pay slips of an employer, by the code of its country (cit_payroll/packs.py).
churchit_payroll_packs = {"us": "churchit.cit_payroll_us.pack.UnitedStates"}

# Installation
# ------------

# Frappe keeps one doctype per name, so refuse a site where another app shares one of ours.
before_install = "churchit.cit_setup.app_clashes.refuse_clashing_installed_apps"
after_install = "churchit.patches.after_install.execute"

# Remove it once Churchit needs Frappe 16.60.0.
before_migrate = "churchit.patches.before_migrate.execute"

# Workspaces ship as standard records, so migrate re-imports them and resets the
# visibility Church Features set. Re-apply it, and add newly shipped dock entries.
after_migrate = [
	"churchit.cit_finances.razorpay_capture.stop_idle_capture_job",
	"churchit.cit_setup.doctype.cit_features.cit_features.apply_on_migrate",
	"churchit.cit_summary.home.add_return_to_framework_dock",
	# A Frappe patch can turn MCP on directly; keep it closed while AI is off.
	"churchit.ai.switch.close_mcp_while_ai_off",
	# On a Frappe with Flow, the privacy label on Flow Model.
	"churchit.ai.flow_models.add_privacy_label_field",
	# A doctype that the migrate deleted leaves Blocked from Flow Knowledge.
	"churchit.ai.flow_switch.forget_missing_blocked_doctypes",
	# With AI on and a Flow embedding model, the manuals become the Church Office agent's knowledge.
	"churchit.ai.manual_knowledge.queue_sync",
	# The published-field scan is cached; a migrate can change web pages, web forms and doctypes.
	"churchit.cit_website.published_fields.clear_published_field_cache",
	# After the fixtures, so a role profile that a patch gave a Position Type exists for its holders.
	"churchit.cit_people.position_profiles.sync_all_role_profiles",
	"churchit.cit_payroll.tax_tables.load_shipped_tables",
]

# `migrate --skip-failing` would go on after a failed rename, and the model sync would then make new,
# empty "Cit " doctypes beside the old ones that hold the data.
never_skip_patches = [
	"churchit.patches.v2_0.rename_to_cit",
	"churchit.patches.v2_0.finish_rename_to_cit",
]

before_login = "churchit.client.read_login_as_text"

# Frappe collects the login notes on `on_login`, which runs before the session
# is the user's, so it stores them for Guest and the desk shows none. Collect
# them again once the session belongs to the user. A Website User's first login
# also links the account to their Person.
on_session_creation = [
	"frappe.desk.doctype.note.note._get_unseen_notes",
	"churchit.cit_people.accounts.link_portal_user",
]

setup_wizard_requires = "/assets/churchit/js/setup_wizard.js"

# The church gets its name first, then the Bible translations, so the sample data reads the default one.
setup_wizard_complete = [
	"churchit.setup.setup_wizard.setup_wizard_complete",
	"churchit.cit_study.bible_catalog.setup_wizard_complete",
	"churchit.setup.sample_data.setup_wizard_complete",
	"churchit.confidential.setup_wizard_complete",
]

# Uninstallation
# ------------

# before_uninstall = "churchit.uninstall.before_uninstall"
# after_uninstall = "churchit.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

before_app_install = [
	"churchit.cit_setup.app_clashes.refuse_clashing_app",
	"churchit.patches.after_install.remember_letter_head",
]
after_app_install = [
	"churchit.patches.after_install.keep_church_letter_head",
	"churchit.cit_setup.app_order.put_payments_first",
]

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "churchit.utils.before_app_uninstall"

# The app's doctypes leave Blocked from Flow Knowledge.
after_app_uninstall = "churchit.ai.flow_switch.forget_missing_blocked_doctypes"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "churchit.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# DocType Class
# ---------------
# Override standard doctype classes

# Role-based notification recipients stay inside the document's church.
override_doctype_class = {
	"Notification": "churchit.cit_communications.scoped_notification.ScopedNotification",
}

# Document Events
# ---------------
# Hook on document methods and events

has_permission = {
	"*": "churchit.client.has_permission",
	"Cit Person": [
		"churchit.church_scope.refuse_changing_another_churches_people",
		"churchit.cit_people.member_access.refuse_other_people_to_members",
	],
	"Cit Family": [
		"churchit.church_scope.refuse_changing_another_churches_people",
		"churchit.cit_people.member_access.refuse_other_families_to_members",
	],
	"Cit Person Note": "churchit.cit_people.notes.has_note_permission",
	"Cit Prayer Request": "churchit.cit_prayers.prayer_access.has_prayer_permission",
	"Cit Follow-up Card": "churchit.cit_people.followup.has_card_permission",
	"Cit Group File": "churchit.cit_people.member_access.has_group_file_permission",
	"Cit Pledge": "churchit.cit_people.member_access.has_own_record_permission",
	"Cit Bible Memory Item": "churchit.cit_study.doctype.cit_bible_memory_item.cit_bible_memory_item.has_own_item_permission",
	"Cit Event Sign-Up": "churchit.cit_people.member_access.has_own_record_permission",
	"Cit Push Subscription": "churchit.cit_communications.push.has_subscription_permission",
	"Cit Connected Site Member": "churchit.cit_people.connected_sites.has_member_permission",
	# While AI is off no Flow chat starts or continues (churchit.ai.flow_switch). Never run without Flow.
	"Flow Agent": "churchit.ai.flow_switch.has_agent_permission",
	"Flow Session": "churchit.ai.flow_switch.has_session_permission",
	"Cit Meeting Minutes": "churchit.cit_operations.doctype.cit_meeting_minutes.cit_meeting_minutes.has_minutes_permission",
	"Number Card": [
		"churchit.cit_summary.card_access.has_card_permission",
		"churchit.confidential.has_subject_permission",
	],
	"Cit Discipline Case": "churchit.cit_people.doctype.cit_discipline_case.cit_discipline_case.has_case_permission",
	# What users save beside a confidential record, such as a list filter with a name in it.
	"Dashboard Chart": "churchit.confidential.has_subject_permission",
	"Kanban Board": "churchit.confidential.has_subject_permission",
	"List Filter": "churchit.confidential.has_subject_permission",
	"Report": "churchit.confidential.has_subject_permission",
	"ToDo": "churchit.confidential.has_subject_permission",
	"Tag Link": "churchit.annotations.has_tag_permission",
}

# A portal member lists only their own Person, a Note Category limits who reads its
# notes, the follow-up role lists only the cards assigned to it, and a portal member
# lists only the files of their own groups and the pledges and sign-ups that name them
# or that they made, and a user lists only their own push subscriptions. Church Staff list only
# Published minutes, a user who reads only their own prayer or care requests gets no card that
# counts every request, a leader lists no discipline case about themselves, nobody lists a comment, a file,
# a message or a tag on a record that they can't read, or what others saved beside a confidential one, and
# only an approver lists the members linked to connected sites. Church scoping never uses this.
permission_query_conditions = {
	"Cit Person": "churchit.cit_people.member_access.person_query_conditions",
	"Cit Family": "churchit.cit_people.member_access.family_query_conditions",
	"Cit Prayer Request": "churchit.cit_prayers.prayer_access.prayer_query_conditions",
	"Cit Person Note": "churchit.cit_people.notes.note_query_conditions",
	"Cit Follow-up Card": "churchit.cit_people.followup.card_query_conditions",
	"Cit Group File": "churchit.cit_people.member_access.group_file_query_conditions",
	"Cit Pledge": "churchit.cit_people.member_access.own_records_query_conditions",
	"Cit Bible Memory Item": "churchit.cit_study.doctype.cit_bible_memory_item.cit_bible_memory_item.own_items_query_conditions",
	"Cit Event Sign-Up": "churchit.cit_people.member_access.own_records_query_conditions",
	"Cit Push Subscription": "churchit.cit_communications.push.subscription_query_conditions",
	"Cit Connected Site Member": "churchit.cit_people.connected_sites.member_query_conditions",
	"Flow Agent": "churchit.ai.flow_switch.agent_query_conditions",
	"Cit Meeting Minutes": "churchit.cit_operations.doctype.cit_meeting_minutes.cit_meeting_minutes.minutes_query_conditions",
	"Number Card": [
		"churchit.cit_summary.card_access.card_query_conditions",
		"churchit.confidential.subject_query_conditions",
	],
	"Cit Discipline Case": [
		"churchit.cit_people.doctype.cit_discipline_case.cit_discipline_case.case_query_conditions",
		"churchit.confidential.reader_query_conditions",
	],
	"Cit Pay Run": "churchit.confidential.reader_query_conditions",
	"Cit Pay Slip": "churchit.confidential.reader_query_conditions",
	"Cit Payroll Due Item": "churchit.confidential.reader_query_conditions",
	"Cit Payroll Employer": "churchit.confidential.reader_query_conditions",
	"Cit Payroll Worker": "churchit.confidential.reader_query_conditions",
	"Cit US Tax Answers": "churchit.confidential.reader_query_conditions",
	"Comment": "churchit.annotations.annotation_query_conditions",
	"Communication": "churchit.annotations.annotation_query_conditions",
	"Dashboard Chart": "churchit.confidential.subject_query_conditions",
	"File": [
		"churchit.annotations.file_query_conditions",
		"churchit.confidential.subject_query_conditions",
	],
	"Kanban Board": "churchit.confidential.subject_query_conditions",
	"List Filter": "churchit.confidential.subject_query_conditions",
	"Report": "churchit.confidential.subject_query_conditions",
	"ToDo": "churchit.confidential.subject_query_conditions",
	"Tag Link": "churchit.annotations.tag_query_conditions",
}

# A person's notes, visits, care requests, life events, transfers and connection cards show on their
# timeline, to the users who may read them.
additional_timeline_content = {
	"Cit Person": [
		"churchit.cit_people.notes.get_timeline_notes",
		"churchit.cit_people.history.get_timeline_content",
	]
}

# Follow-up workflows that start when a person's membership changes or a life event is added.
churchit_people_events = {
	"membership_changed": ["churchit.cit_people.followup.on_membership_changed"],
	"life_event_added": ["churchit.cit_people.followup.on_life_event_added"],
}

# Every doctype with a `church` Link gets it defaulted (or refused) on save, and
# only a user who can see a record's stored church saves, cancels or updates it, a
# new login is scoped to the church it was created in rather than seeing them all,
# a desk user opens Summary after login, publishing, un-publishing or deleting
# a Web Page adds it to or removes it from the menu, a saved or deleted record
# queues a refresh of the person summary fields it changes, a deleted person
# takes their Possible Duplicate pairs along, an approved data deletion request
# anonymizes the member's Person, a church's record is never shared (or assigned,
# which shares it) with a user outside that church, a bounce report that reaches
# the inbox marks the address it names, MCP stays closed while AI is off, a new AI app
# signs in only people with an AI role, System Managers hear when a person first
# connects an AI app, a deleted user's links to connected sites go with them, and open
# website pages hear when a record they show changes.
# Frappe reads every public name in this module as a hook, so the shared path is private.
_live_website_hook = "churchit.cit_website.live.notify_change"
doc_events = {
	"*": {
		# Only someone across every church changes a lookup that every church picks from (church_access.GLOBAL_LOOKUPS).
		"validate": [
			"churchit.table_rows.refuse_changing_a_row_alone",
			"churchit.table_rows.refuse_rows_of_other_records",
			"churchit.church_scope.ensure_church",
			"churchit.cit_foundations.church_access.refuse_changing_global_lookup",
		],
		"before_rename": "churchit.cit_foundations.church_access.refuse_changing_global_lookup",
		"before_cancel": [
			"churchit.table_rows.refuse_changing_a_row_alone",
			"churchit.table_rows.refuse_rows_of_other_records",
			"churchit.church_scope.refuse_changing_another_churches_record",
		],
		"before_update_after_submit": [
			"churchit.table_rows.refuse_changing_a_row_alone",
			"churchit.table_rows.refuse_rows_of_other_records",
			"churchit.church_scope.refuse_changing_another_churches_record",
		],
		"on_update": "churchit.cit_people.summaries.on_change",
		"on_cancel": "churchit.cit_people.summaries.on_change",
		"on_trash": [
			"churchit.table_rows.refuse_changing_a_row_alone",
			"churchit.church_scope.refuse_deleting_another_churches_record",
			"churchit.cit_foundations.church_access.refuse_changing_global_lookup",
			"churchit.cit_people.summaries.on_change",
			"churchit.confidential.keep_no_copy",
		],
	},
	"Address": {
		"validate": "churchit.cit_people.address_states.set_state",
		"on_update": "churchit.cit_people.geocoding.queue_geocode",
	},
	"Auto Email Report": {
		"validate": "churchit.confidential.refuse_mailing_reports",
	},
	"Comment": {
		"validate": "churchit.confidential.refuse_mentions_of_outsiders",
	},
	"Communication": {
		"after_insert": "churchit.cit_communications.bounces.record_bounce",
	},
	"DocShare": {
		"validate": "churchit.cit_foundations.church_access.refuse_sharing_outside_the_church",
	},
	"Email Unsubscribe": {
		"after_insert": "churchit.cit_communications.consent.record_unsubscribe",
	},
	"File": {
		"before_insert": "churchit.cit_people.member_access.refuse_public_files_of_private_records",
	},
	"Cit Event Check-In": {
		"after_insert": "churchit.cit_people.followup.on_check_in",
		"on_trash": "churchit.cit_people.followup.on_check_in_removed",
	},
	"Cit Event Sign-Up": {
		"on_update": "churchit.cit_people.followup.on_sign_up",
	},
	"Cit Group": {
		"on_trash": "churchit.cit_study.doctype.cit_bible_memory_item.cit_bible_memory_item.clear_group",
	},
	"Notification Log": {
		"before_insert": "churchit.confidential.name_only_the_record",
		"after_insert": "churchit.cit_communications.outgoing_email.forget_no_account_message",
	},
	"Cit Person": {
		"on_trash": [
			"churchit.cit_people.duplicates.drop_pairs",
			"churchit.confidential.refuse_deleting_a_named_person",
		],
	},
	"Cit Pickup Restriction": {
		"on_update": "churchit.cit_ministries.member_ministry_team.on_pickup_restriction",
	},
	# The payments app's capture job runs only while Razorpay has a key.
	"Razorpay Settings": {
		"on_update": "churchit.cit_finances.razorpay_capture.sync_capture_job",
	},
	# With AI and suggestions on, a reviewer's AI run suggests next steps on a new request.
	"Cit Prayer Request": {
		"after_insert": "churchit.ai.triage.dispatch",
		"on_update": "churchit.cit_setup.doctype.cit_ai_suggestion.cit_ai_suggestion.follow_request_church",
		"on_trash": "churchit.cit_setup.doctype.cit_ai_suggestion.cit_ai_suggestion.delete_with_request",
	},
	"Cit Care Request": {
		"after_insert": "churchit.ai.triage.dispatch",
		"on_update": "churchit.cit_setup.doctype.cit_ai_suggestion.cit_ai_suggestion.follow_request_church",
		"on_trash": "churchit.cit_setup.doctype.cit_ai_suggestion.cit_ai_suggestion.delete_with_request",
	},
	"Cit Follow-up Card": {
		"after_insert": "churchit.ai.triage.dispatch",
	},
	# With AI on, the photo of a paper connection card is read into a draft for a person to check.
	"Cit Connection Card Photo": {
		"after_insert": "churchit.ai.card_capture.dispatch",
	},
	"ToDo": {
		"after_insert": "churchit.cit_operations.doctype.cit_task.cit_task.on_assignment",
		"validate": "churchit.cit_operations.doctype.cit_task.cit_task.refuse_moved_assignment",
	},
	"Web Form Request": {
		"validate": "churchit.cit_people.details_link.close_details_request",
		"on_update": "churchit.cit_people.contact_cards.mark_answered_online",
	},
	"System Settings": {
		"validate": "churchit.ai.switch.refuse_mcp_while_ai_off",
	},
	# Flow, Frappe's AI agents: the master switch and its rules (churchit.ai.flow_switch,
	# churchit.ai.flow_models). A Frappe without Flow never runs them.
	"Flow Session": {
		"before_insert": "churchit.ai.flow_switch.check_new_session",
	},
	"Flow Trigger": {
		"before_validate": "churchit.ai.flow_switch.check_trigger",
	},
	"Flow Knowledge Source": {
		"validate": "churchit.ai.flow_switch.check_knowledge_source",
	},
	"Flow Model": {
		"validate": "churchit.ai.flow_models.stamp_privacy_label",
		"on_update": "churchit.ai.flow_models.sync_agents_on_model",
	},
	"OAuth Client": {
		"before_insert": "churchit.ai.switch.limit_new_app_to_ai_roles",
		"validate": "churchit.cit_people.connected_site_access.check_oauth_client",
	},
	"OAuth Bearer Token": {
		"before_insert": "churchit.cit_people.connected_site_access.refuse_other_ibt_tokens",
		"after_insert": "churchit.ai.switch.tell_system_managers_of_new_ai_app",
	},
	"Personal Data Deletion Request": {
		"on_change": "churchit.cit_people.privacy.anonymize_on_data_deletion",
	},
	"User": {
		"validate": "churchit.cit_summary.home.land_on_summary",
		"after_insert": "churchit.cit_foundations.church_access.scope_new_user",
		"on_update": [
			"churchit.cit_communications.push.delete_user_subscriptions",
			"churchit.cit_setup.doctype.cit_features.user_dock.sync_user_on_roles_change",
		],
		"on_trash": [
			"churchit.cit_communications.push.delete_user_subscriptions",
			"churchit.cit_people.connected_sites.forget_user",
		],
	},
	"Web Page": {
		"on_update": [
			"churchit.cit_website.menu.sync_web_page",
			"churchit.cit_website.published_fields.clear_published_field_cache",
		],
		"on_trash": [
			"churchit.cit_website.menu.remove_from_menu",
			"churchit.cit_website.published_fields.clear_published_field_cache",
		],
	},
	"Web Form": {
		"validate": "churchit.confidential.refuse_web_forms",
		"on_update": "churchit.cit_website.published_fields.clear_published_field_cache",
		"on_trash": "churchit.cit_website.published_fields.clear_published_field_cache",
	},
	# Open website pages read themselves again when a record they show changes (cit_website/live.py).
	"Cit Event": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	"Cit Sermon": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	"Cit Sermon Series": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	"Cit Bulletin": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	"Cit Ministry": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	"Cit Missionary": {"on_update": _live_website_hook, "on_trash": _live_website_hook},
	# A changed color of the website's theme reaches pages that Frappe keeps in its page cache.
	"Color": {"on_update": "churchit.cit_website.palette.clear_pages_on_color_change"},
	# The cached /manifest.json names the app after the church.
	"Cit Church": {"on_update": "churchit.cit_website.pwa.clear_manifest"},
}

# Desk: whether multi-church is on and whether the user may include branches, and the tags
# that make the desk installable.
extend_bootinfo = [
	"churchit.church_scope.extend_bootinfo",
	"churchit.scripture.extend_bootinfo",
	"churchit.cit_payroll.packs.extend_bootinfo",
	"churchit.cit_communications.staff_chat.extend_bootinfo",
	"churchit.cit_website.pwa.extend_bootinfo",
	"churchit.ai.switch.extend_bootinfo",
	"churchit.ai.writing.extend_bootinfo",
]

# User menu switch for parent-church users; hidden for everyone else. One
# item per state, since a Navbar Item's label is fixed. Install App shows while
# this browser can install the app (public/js/pwa.js). Member Portal shows to a
# desk user with a Person; migrate adds a new item to existing sites.
standard_navbar_items = [
	{
		"item_label": "Member Portal",
		"item_type": "Route",
		"route": "/portal",
		"icon": "users",
		"condition": "frappe.boot.churchit && frappe.boot.churchit.has_person",
		"is_standard": 1,
	},
	{
		"item_label": "Include Branch Churches",
		"item_type": "Action",
		"action": "church.toggle_branch_churches()",
		"condition": "frappe.boot.churchit && frappe.boot.churchit.include_branches === false",
		"is_standard": 1,
	},
	{
		"item_label": "Hide Branch Churches",
		"item_type": "Action",
		"action": "church.toggle_branch_churches()",
		"condition": "frappe.boot.churchit && frappe.boot.churchit.include_branches === true",
		"is_standard": 1,
	},
	{
		"item_label": "Install App",
		"item_type": "Action",
		"icon": "download",
		"action": "church.install_app()",
		"condition": "church.can_install_app && church.can_install_app()",
		"is_standard": 1,
	},
]

# Scheduled Tasks
# ---------------

scheduler_events = {
	"daily": [
		"churchit.cit_ministries.recurrence.create_scheduled_events",
		"churchit.cit_ministries.attendance.refresh_started_totals",
		"churchit.cit_finances.doctype.cit_online_donation.cit_online_donation.alert_unrecorded_gifts",
		"churchit.cit_missions.doctype.cit_missionary.cit_missionary.create_missionary_expenses",
		"churchit.cit_people.doctype.cit_background_check.cit_background_check.expire_background_checks",
		"churchit.cit_people.derived.refresh_daily",
		"churchit.cit_people.doctype.cit_position_type.cit_position_type.end_aged_out_positions",
		"churchit.cit_people.position_profiles.sync_all_role_profiles",
		"churchit.cit_people.summaries.refresh_daily",
		"churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment.send_team_emails",
		"churchit.cit_people.followup.wake_snoozed_cards",
		"churchit.cit_people.followup.start_smart_list_cards",
		"churchit.cit_people.privacy.remove_due_personal_data",
		"churchit.cit_people.privacy.delete_late_additions",
		"churchit.cit_people.group_meetings.send_attendance_reminders",
		"churchit.cit_ministries.doctype.cit_event_sign_up.cit_event_sign_up.send_reminders",
		"churchit.cit_summary.metrics.record_recent_weeks",
		"churchit.cit_people.connected_sites.remove_unused_registrations",
	],
	"daily_long": ["churchit.cit_payroll.tax_tables.get_new_rates_daily"],
	"weekly_long": ["churchit.cit_people.duplicates.scan"],
	"cron": {
		# Scheduled and stalled Church Emails, and expired sign-up holds.
		"*/5 * * * *": ["churchit.cit_communications.schedule.run_due_jobs"],
		# Monday morning: the weekly AI note to each user who asked for one.
		"0 6 * * 1": ["churchit.cit_summary.ai.queue_weekly_notes"],
	},
}


# Testing
# -------

# A new site starts with the public website off; the website tests need it on.
before_tests = "churchit.tests.helpers.open_public_website"

# Overriding Methods
# ------------------------------

# Connection counts on a form, a heatmap chart, the records with a tag and a record found by filters cover only
# what the reader may see, and Data Import's Export Data writes an Access Log entry like Frappe's other
# exports. Frappe looks a method up here by the name that the caller gave, so each other name of a replaced
# one needs a line too (test_hooks_hygiene).
override_whitelisted_methods = {
	# The payments app replaces Frappe's web form save with an older copy that ignores Web Form
	# Request keys, skips the form's own checks and inserts whatever doctype the browser names.
	# These two put Frappe's own back, also under the copy's own name. The last installed app wins, so
	# cit_setup/app_order.py keeps Payments before Churchit. No Churchit web form takes payment.
	# Remove all of it once frappe/payments#276 is fixed; the steps are in #272.
	"frappe.website.doctype.web_form.web_form.accept": "frappe.website.doctype.web_form.web_form.accept",
	"payments.overrides.payment_webform.accept": "frappe.website.doctype.web_form.web_form.accept",
	"frappe.client.get": "churchit.client.get",
	"frappe.desk.notifications.get_open_count": "churchit.connections.get_open_count",
	"frappe.tests.test_dashboard_connections.get_open_count": "churchit.connections.get_open_count",
	"frappe.desk.form.linked_with.get": "churchit.connections.get_linked_records",
	"frappe.desk.doctype.tag.tag.get_tagged_docs": "churchit.annotations.get_tagged_docs",
	"frappe.desk.doctype.dashboard_chart.dashboard_chart.get": "churchit.cit_summary.chart_access.get_chart",
	"frappe.desk.doctype.dashboard_chart.test_dashboard_chart.get": "churchit.cit_summary.chart_access.get_chart",
	"frappe.core.doctype.data_import.data_import.download_template": "churchit.exports.download_template",
	# Frappe's portal list API lists every published Web Page to any signed-in user; this one leaves
	# out members-only pages for a non-member.
	"frappe.www.list.get_list_data": "churchit.cit_website.pages.get_list_data",
	# The paths that apps on other websites call (connected sites), which stay when the code moves.
	"ibt_people.get_site_info": "churchit.cit_people.connected_sites.get_site_info",
	"ibt_people.register_site": "churchit.cit_people.connected_sites.register_site",
	"ibt_people.connect": "churchit.cit_people.connected_sites.connect",
	"ibt_people.get_connection": "churchit.cit_people.connected_sites.get_connection",
	"ibt_people.get_members": "churchit.cit_people.connected_sites.get_members",
	"ibt_people.receive_contact": "churchit.cit_people.connected_sites.receive_contact",
	"ibt_people.get_contact_statuses": "churchit.cit_people.connected_sites.get_contact_statuses",
	"ibt_people.withdraw_contact": "churchit.cit_people.connected_sites.withdraw_contact",
	"ibt_people.unlink_member": "churchit.cit_people.connected_sites.unlink_member",
	"ibt_people.disconnect": "churchit.cit_people.connected_sites.disconnect",
	# The old paths of the methods that moved with the rename to "Cit ", for one release.
	**_moved_methods,
}

# Churchit's agents for Flow, Frappe's AI agents. A Frappe without Flow never reads this hook.
flow_agents = ["churchit.ai.flow.agents"]

# AI drafts (churchit.ai.drafts), and the caller and the answer of each AI action run
# (churchit.ai.runner), survive a full clear_cache, such as a migrate or a Church Features save.
persistent_cache_keys = [
	"churchit:ai_draft:*",
	"churchit:ai_run:*",
	# The setup wizard clears the cache between showing the Bible picker and adding the picks.
	"churchit.cit_study.bible_catalog.download_catalog*",
]

# A Person Link field also finds people by phone number or email address, and an Event Link field
# offers the coming events first.
standard_queries = {
	"Cit Person": "churchit.cit_people.search.search_people",
	"Cit Event": "churchit.cit_ministries.search.search_events",
}

# The search bar (Ctrl+K) finds these records by their title field. Never add a record about one person's
# care, prayer or history. They come first in Global Search Settings, whose first 5 rows are the search
# dialog's filter buttons. Frappe reads this list only in the setup wizard, so a new entry reaches existing
# sites through a new patch that calls `add_to_global_search` with only the new doctypes.
global_search_doctypes = {
	"Default": [
		{"doctype": "Cit Person", "index": 0},
		{"doctype": "Cit Family", "index": 1},
		{"doctype": "Cit Group", "index": 2},
		{"doctype": "Cit Sermon", "index": 3},
		{"doctype": "Cit Event", "index": 4},
		{"doctype": "Cit Song", "index": 5},
		{"doctype": "Cit Ministry", "index": 6},
		{"doctype": "Cit Sermon Series", "index": 7},
		{"doctype": "Cit Missionary", "index": 8},
		{"doctype": "Cit Missionary Agency", "index": 9},
		{"doctype": "Cit Fund", "index": 10},
		{"doctype": "Cit Vendor", "index": 11},
		{"doctype": "Cit Room", "index": 12},
		{"doctype": "Cit Location", "index": 13},
		{"doctype": "Cit Asset", "index": 14},
		{"doctype": "Cit Bulletin", "index": 15},
		{"doctype": "Cit Belief", "index": 16},
	]
}

# Data Import targets that read another system's people export, or Churchit's own spreadsheet,
# and build Address, Family and Person records from each row.
data_import_providers = {
	"Cit People Import": "churchit.cit_people.imports.people.PeopleImportProvider",
	"Cit Planning Center Import": "churchit.cit_people.imports.planning_center.PlanningCenterImportProvider",
	"Cit Rock RMS Import": "churchit.cit_people.imports.rock_rms.RockRMSImportProvider",
	"Cit Breeze Import": "churchit.cit_people.imports.breeze.BreezeImportProvider",
	"Cit Giving Import": "churchit.cit_finances.imports.giving.GivingImportProvider",
}

# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
override_doctype_dashboards = {
	"User": "churchit.cit_people.doctype.cit_person.cit_person.get_user_dashboard_data"
}

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

ignore_links_on_delete = ["Cit Person Group", "Cit Person Ministry Team", "Cit Person Team Position"]

# Request Events
# ----------------
# before_request = ["churchit.utils.before_request"]

# No other site may frame Frappe's OAuth pages, where an approver's Allow approves an app.
after_request = ["churchit.cit_people.connected_site_access.refuse_framing_of_sign_in"]

# Job Events
# ----------
# before_job = ["churchit.utils.before_job"]
# after_job = ["churchit.utils.after_job"]

# User Data Protection
# --------------------

# A member's data download includes their Person. Their email rows are left out: Frappe matches a row by the
# address alone, so it would download, and a deletion would redact, a spouse's or a family's row of a shared
# address. A deletion request anonymizes the whole Person through doc_events instead.
user_data_fields = [
	{"doctype": "Cit Person", "filter_by": "user"},
]

# Authentication and authorization
# --------------------------------

# Frappe's MCP server takes every desk user; only the AI roles may use it. A token of a connected
# site (an ibt. scope) can only connect a member.
auth_hooks = [
	"churchit.ai.switch.refuse_mcp_to_other_users",
	"churchit.cit_people.connected_site_access.limit_connected_site_tokens",
]


# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }
