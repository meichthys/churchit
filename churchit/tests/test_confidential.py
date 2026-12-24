# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""What the two kinds of confidential records share: only their own roles reach a Discipline Case or pay.

Each test asks for a record the way Frappe's own screens and API do, as a user who holds one role.
"""

import json
from collections.abc import Callable
from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe import _, client
from frappe.desk import query_report, reportview, search
from frappe.desk.doctype.number_card.number_card import get_result
from frappe.desk.form import assign_to
from frappe.desk.form.load import getdoc
from frappe.email.doctype.auto_email_report.auto_email_report import download
from frappe.mcp import tools
from frappe.utils import CallbackManager, strip_html
from frappe.utils.global_search import update_global_search
from frappe.utils.print_format import download_pdf
from frappe.www.printview import get_html_and_style

from churchit.confidential import DOCTYPES, ROLES, SUBJECT_FIELDS
from churchit.tests.helpers import RollbackEachTest, ensure_user, force_single_church, make_person
from churchit.tests.payroll_helpers import (
	INCOME_TAX,
	WAGES,
	make_answers,
	make_employer,
	make_run,
	make_worker,
	submit_run,
)

CASE = "Cit Discipline Case"
# Frappe skips Version rows while it runs tests, unless a save asks for them.
SAVE_WITH_HISTORY = {"ignore_permissions": True, "ignore_version": False}
SECRET = "_Test Confidential Zebedee"
DASHBOARD_CHART = "frappe.desk.doctype.dashboard_chart.dashboard_chart"


def get_outsider_roles() -> list[str]:
	"""Every role that Churchit ships, and System Manager, without the roles that open a confidential record."""
	shipped = frappe.get_file_json(frappe.get_app_path("churchit", "fixtures", "role.json"))
	return ["System Manager", *(role["name"] for role in shipped if role["name"] not in ROLES)]


def make_holder(role: str, which: str = "first") -> str:
	"""A user who holds only *role*."""
	return ensure_user(f"_test_confidential_{frappe.scrub(role)}_{which}@example.com", role, (role,))


def mention(name: str, is_group: bool = False) -> str:
	return f'<p><span class="mention" data-id="{name}" data-is-group="{str(is_group).lower()}">@{name}</span></p>'


class ConfidentialRecordsTest(RollbackEachTest):
	"""A Discipline Case and one record of each kind of pay, and a user for each role."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		person = make_person(SECRET, "Case").name
		steps = [{"step_date": "2026-01-10", "stage": "Private Conversation"}]
		case = frappe.new_doc(CASE, person=person, summary=SECRET, steps=steps)
		employer = make_employer(SECRET)
		worker = make_worker(employer, SECRET, WAGES, INCOME_TAX)
		run = submit_run(make_run(employer, "2026-11-30"))
		cls.person = person
		cls.records = {
			CASE: case.insert(ignore_permissions=True).name,
			"Cit Pay Run": run.name,
			"Cit Pay Slip": frappe.db.get_value("Cit Pay Slip", {"pay_run": run.name}),
			"Cit Payroll Due Item": frappe.db.get_value("Cit Payroll Due Item", {"pay_run": run.name}),
			"Cit Payroll Employer": employer.name,
			"Cit Payroll Worker": worker.name,
			"Cit US Tax Answers": make_answers(worker, from_date="2026-12-01").name,
		}
		cls.outsiders = {role: make_holder(role) for role in get_outsider_roles()}
		cls.system_manager = cls.outsiders["System Manager"]
		cls.leader, _reader, cls.editor = (make_holder(role) for role in ROLES)

	def tearDown(self):
		super().tearDown()
		frappe.local.form_dict = frappe._dict()
		frappe.local.response = frappe._dict(docs=[])

	def get_insider(self, doctype: str) -> str:
		"""The user who may do the most with *doctype*."""
		return self.leader if doctype == CASE else self.editor

	def ask(self, method: Callable, doctype: str, **values) -> None:
		"""Call a list *method* of Frappe, which takes its arguments from the request."""
		frappe.local.form_dict = frappe._dict(doctype=doctype, fields=["name"], **values)
		method()

	def refuse_each(self, calls: dict, message: str) -> None:
		"""Assert that Frappe refuses each of *calls* to the current user."""
		for what, call in calls.items():
			with self.assertRaises(frappe.PermissionError, msg=f"{what}: {message}"):
				call()


class TestOutsiders(ConfidentialRecordsTest):
	def test_the_tests_know_every_confidential_record(self):
		rows = {doctype for doctype in DOCTYPES if frappe.get_meta(doctype).istable}
		self.assertEqual(set(self.records), DOCTYPES - rows)

	def test_no_other_role_opens_finds_counts_or_exports_a_record(self):
		for role, user in self.outsiders.items():
			frappe.set_user(user)
			for doctype, name in self.records.items():
				self.refuse_each(
					{
						"open": lambda: getdoc(doctype, name),
						"read": lambda: client.get(doctype, name),
						"read a value": lambda: client.get_value(doctype, "owner", name),
						"list": lambda: client.get_list(doctype),
						"list on its page": lambda: self.ask(reportview.get_list, doctype),
						"count": lambda: client.get_count(doctype),
						"export": lambda: self.ask(reportview.export_query, doctype, file_format_type="CSV"),
						"search": lambda: search.search_link(doctype, SECRET),
						"print": lambda: get_html_and_style(doctype, name),
						"download": lambda: download_pdf(doctype, name),
						"create": lambda: client.insert({"doctype": doctype}),
						"delete": lambda: client.delete(doctype, name),
					},
					f"{doctype} as {role}",
				)
				self.assertEqual(search.get_link_title(doctype, name), name, f"{doctype} as {role}")

	def test_a_payroll_role_opens_no_case_and_a_church_leader_no_pay(self):
		for doctype, name in self.records.items():
			outsider = self.editor if doctype == CASE else self.leader
			self.assertFalse(frappe.has_permission(doctype, "read", doc=name, user=outsider), doctype)
			self.assertTrue(
				frappe.has_permission(doctype, "read", doc=name, user=self.get_insider(doctype)), doctype
			)

	def test_a_row_is_refused_without_its_record_and_through_another_doctype(self):
		"""A row has no permission of its own, so Frappe asks for the doctype that holds it."""
		frappe.set_user(self.system_manager)
		for doctype in DOCTYPES - set(self.records):
			row = frappe.db.get_value(doctype, {"parent": ("in", list(self.records.values()))})
			self.assertTrue(row, doctype)
			self.refuse_each(
				{
					"read": lambda: client.get(doctype, row),
					"list": lambda: client.get_list(doctype, fields=["parent"]),
					"list as the user's own rows": lambda: client.get_list(doctype, parent="User"),
					"list with its record": lambda: client.get_list(
						doctype, parent=frappe.db.get_value(doctype, row, "parenttype")
					),
				},
				doctype,
			)

	def test_global_search_finds_no_record(self):
		"""Nothing of a record goes to the search index, whose rows would outlive the rollback."""
		with patch("frappe.utils.global_search.sync_value_in_queue") as queue:
			for doctype, name in self.records.items():
				update_global_search(frappe.get_doc(doctype, name))
		queue.assert_not_called()

	def test_an_ai_app_reads_no_more_than_the_person_who_connected_it(self):
		for role in ("System Manager", "Church Manager"):
			frappe.set_user(self.outsiders[role])
			for doctype, name in self.records.items():
				for tool, arguments in (
					("get_document", {"doctype": doctype, "name": name}),
					("list_documents", {"doctype": doctype}),
					("count_documents", {"doctype": doctype}),
				):
					with self.assertRaises(frappe.PermissionError, msg=f"{tool}: {doctype} as {role}"):
						tools.call({"name": tool, "arguments": arguments})

	def test_a_refused_delete_does_not_tell_which_record_names_the_person(self):
		"""Frappe names the first record that is in the way, and a Church Manager may try to delete anyone."""
		other = make_person("_Test Confidential Priscilla", "Counseled").name
		values = {"person": other, "start_date": "2026-01-10"}
		frappe.new_doc("Cit Counseling Case", **values).insert(ignore_permissions=True)
		for role in ("Church Manager", "System Manager"):
			frappe.set_user(self.outsiders[role])
			for person in (self.person, other):
				name = frappe.db.get_value("Cit Person", person, "full_name")
				with self.assertRaises(frappe.LinkExistsError) as refusal:
					client.delete("Cit Person", person)
				self.assertEqual(
					strip_html(str(refusal.exception)),
					f"Other records name {name}, so this person can't be deleted.",
					role,
				)

		frappe.set_user("Administrator")
		frappe.delete_doc("Cit Person", other, force=True)
		self.assertFalse(frappe.db.exists("Cit Person", other))

	def test_a_list_that_is_read_as_an_insider_shows_nothing_to_an_outsider(self):
		"""Frappe's report Permitted Documents For User reads as the user that its filter names."""
		for doctype, name in self.records.items():
			as_insider = {"user": self.get_insider(doctype), "doctype": doctype}
			run = lambda: query_report.run(  # noqa: E731
				"Permitted Documents For User", filters=as_insider
			)["result"]
			frappe.set_user("Administrator")
			self.assertIn(name, [row["name"] for row in run()])
			frappe.set_user(self.system_manager)
			self.assertFalse(run(), doctype)

	def test_the_links_of_a_record_do_not_tell_that_a_confidential_one_exists(self):
		"""Frappe's own Links window says how many records it hides, which tells who is under discipline."""
		get_links = frappe.get_attr(frappe.override_whitelisted_method("frappe.desk.form.linked_with.get"))
		frappe.set_user(self.outsiders["Church Staff"])
		self.assertNotIn(CASE, get_links("Cit Person", self.person))

		frappe.set_user(self.leader)
		self.assertEqual(
			[row.name for row in get_links("Cit Person", self.person)[CASE]["docs"]], [self.records[CASE]]
		)


class TestChartsAndReportsOfTheirOwn(ConfidentialRecordsTest):
	def test_a_chart_or_a_card_shows_nothing_to_an_outsider(self):
		"""The page names a chart, or sends the settings of one that is not saved."""
		get_chart = frappe.get_attr(frappe.override_whitelisted_method(f"{DASHBOARD_CHART}.get"))
		for doctype in self.records:
			based_on = {
				"document_type": doctype,
				"filters_json": "[]",
				"based_on": "creation",
				"is_public": 1,
			}
			charts = {
				"Count": {"chart_type": "Count", "timespan": "Last Year", "time_interval": "Yearly"},
				"Group By": {
					"chart_type": "Group By",
					"group_by_based_on": "owner",
					"group_by_type": "Count",
				},
				"Heatmap": {"chart_type": "Count", "type": "Heatmap", "heatmap_year": "2026"},
			}
			for kind, values in charts.items():
				chart = frappe.new_doc(
					"Dashboard Chart", chart_name=f"_Test {doctype} {kind}", **based_on, **values
				)
				chart.insert(ignore_permissions=True)
				card = {
					"doctype": "Number Card",
					"name": "_Test",
					"document_type": doctype,
					"function": "Count",
				}
				for role in ("System Manager", "Church Manager"):
					frappe.set_user(self.outsiders[role])
					self.refuse_each(
						{
							"a saved chart": lambda: get_chart(chart_name=chart.name, refresh=1),
							"a chart": lambda: get_chart(chart=chart.as_json(), no_cache=1),
							"a card": lambda: get_result(card, filters=[]),
							"making a chart": lambda: frappe.new_doc(
								"Dashboard Chart", chart_name="_Test Own", **based_on, **values
							).insert(),
						},
						f"{kind} of {doctype} as {role}",
					)
				frappe.set_user("Administrator")

	def test_a_report_shows_nothing_to_a_system_manager(self):
		for doctype in self.records:
			frappe.set_user("Administrator")
			report = self.make_report(doctype)
			frappe.set_user(self.system_manager)
			self.refuse_each(
				{
					"run": lambda: query_report.run(report.name),
					"look up a field": lambda: query_report.get_data_for_custom_field(doctype, "owner"),
					"make": lambda: self.make_report(doctype, report_name="_Test Own"),
				},
				doctype,
			)

	def test_no_report_about_a_record_goes_out_by_email(self):
		"""The email of a report runs as the user that its form names, and in the scheduler as Administrator."""
		reports = [self.make_report(doctype) for doctype in DOCTYPES]
		reports.append(
			self.make_report("Cit Event", report_type="Custom Report", reference_report="Payroll Register")
		)
		frappe.set_user(self.system_manager)
		for report in reports:
			with self.assertRaisesRegex(frappe.PermissionError, "does not email them", msg=report.name):
				self.mail(report)

	def test_a_report_that_turns_to_a_record_after_its_email_was_set_up_is_not_sent(self):
		frappe.set_user(self.system_manager)
		report = self.make_report("Cit Event")
		email = self.mail(report)
		report.ref_doctype = "Cit Payroll Worker"
		with self.assertRaises(frappe.PermissionError):
			report.save()
		frappe.db.set_value("Report", report.name, "ref_doctype", report.ref_doctype)

		with self.assertRaisesRegex(frappe.PermissionError, "does not email them"):
			download(email.name)
		frappe.set_user("Administrator")
		with self.assertRaisesRegex(frappe.PermissionError, "does not email them"):
			frappe.get_doc("Auto Email Report", email.name).send()

	def make_report(self, doctype: str, **values):
		values = {"report_type": "Report Builder", "json": json.dumps({}), **values}
		values.setdefault("report_name", f"_Test {doctype} {values['report_type']}")
		return frappe.new_doc("Report", ref_doctype=doctype, is_standard="No", **values).insert()

	def mail(self, report):
		return frappe.new_doc(
			"Auto Email Report",
			report=report.name,
			user="Administrator",
			email_to=self.system_manager,
			frequency="Daily",
			format="CSV",
		).insert()


class TestHandingARecordOn(ConfidentialRecordsTest):
	def test_nobody_shares_assigns_or_emails_a_record(self):
		"""Frappe shares a record with an assignee who can't open it. Nobody holds the right to share one."""
		for doctype, name in self.records.items():
			frappe.set_user(self.get_insider(doctype))
			sharing = {"doctype": doctype, "name": name, "user": self.system_manager}
			self.refuse_each(
				{
					"share": lambda: frappe.share.add(**sharing),
					"assign": lambda: assign_to.add(
						{"doctype": doctype, "name": name, "assign_to": [self.system_manager]}
					),
					"email": lambda: frappe.get_doc(doctype, name).check_permission("email"),
				},
				doctype,
			)
			frappe.set_user(self.system_manager)
			share = frappe.new_doc(
				"DocShare", user=self.system_manager, share_doctype=doctype, share_name=name, read=1
			)
			with self.assertRaises(frappe.PermissionError, msg=f"their own share of {doctype}"):
				share.insert()

	def test_a_comment_mentions_only_users_who_open_the_record(self):
		"""Frappe emails a mention with no permission check, to each member of a group too."""
		manager = self.outsiders["Church Manager"]
		group = frappe.new_doc("User Group", user_group_members=[{"user": manager}])
		group.insert(set_name="_Test Confidential Group", ignore_permissions=True)
		for doctype, name in self.records.items():
			insider = self.get_insider(doctype)
			frappe.set_user(insider)
			record = frappe.get_doc(doctype, name)
			for text in (mention(manager), mention(group.name, is_group=True)):
				with self.assertRaisesRegex(frappe.PermissionError, "can be mentioned", msg=doctype):
					record.add_comment("Comment", text)
			record.add_comment("Comment", mention(insider))

	def test_a_comment_stays_with_those_who_open_the_record(self):
		"""Church Manager holds Website Manager, which reads the comments of other records."""
		comments = [
			frappe.get_doc(doctype, name).add_comment("Comment", SECRET).name
			for doctype, name in self.records.items()
		]
		for user in (make_holder("Website Manager"), self.system_manager):
			frappe.set_user(user)
			self.assertFalse(frappe.get_list("Comment", filters={"name": ("in", comments)}), user)
			for comment in comments:
				self.assertFalse(frappe.has_permission("Comment", "read", doc=comment), user)

	def test_the_mail_about_an_assignment_or_a_mention_names_only_the_record(self):
		"""Every System Manager reads it in Email Queue."""
		for doctype, name in self.records.items():
			insider = self.get_insider(doctype)
			second = make_holder("Church Discipline" if doctype == CASE else "Church Payroll", "second")
			title = frappe.get_doc(doctype, name).get_title()
			frappe.set_user(insider)
			task = {"doctype": doctype, "name": name, "assign_to": [second], "description": SECRET}
			assign_to.add(task)
			frappe.get_doc(doctype, name).add_comment("Comment", f"{SECRET} {mention(second)}")
			frappe.set_user(second)
			for kind in ("Assignment", "Mention"):
				log = frappe.get_last_doc("Notification Log", {"document_type": doctype, "type": kind})
				self.assertEqual(log.subject, f"{_(doctype)} {name}", kind)
				self.assertFalse(log.email_content, kind)
				self.assertIn(title, log.title, kind)

	def test_a_file_of_a_record_is_private(self):
		"""Anyone opens a public file with its address, without a login."""
		for doctype, name in self.records.items():
			file = {"file_name": "_test.txt", "content": SECRET, "attached_to_doctype": doctype}
			with self.assertRaisesRegex(frappe.ValidationError, "are private", msg=doctype):
				frappe.new_doc("File", **file, attached_to_name=name, is_private=0).run_method(
					"before_insert"
				)


class TestTraces(ConfidentialRecordsTest):
	def test_a_record_keeps_no_history(self):
		"""Every System Manager reads Version rows, so none keeps a copy."""
		changes = {
			CASE: {"summary": "Unrepentant after two private meetings"},
			"Cit Payroll Employer": {"tax_year_starts_on": "2026-07-01"},
			"Cit Payroll Worker": {"city": "Ephesus"},
			"Cit US Tax Answers": {"extra_withholding": 100},
		}
		for doctype, values in changes.items():
			record = frappe.get_doc(doctype, self.records[doctype])
			record.update(values)
			record.save(**SAVE_WITH_HISTORY)
		self.assertFalse(frappe.db.exists("Version", {"ref_doctype": ("in", list(DOCTYPES))}))
		self.assertFalse([doctype for doctype in self.records if frappe.get_meta(doctype).track_changes])

	def test_what_users_save_beside_a_record_stays_with_those_who_read_it(self):
		"""A list filter, a board, a chart, a card, a report or a task can hold a name or an amount."""
		for doctype, name in self.records.items():
			frappe.set_user("Administrator")
			for kind, saved in self.save_beside(doctype, name).items():
				self.assertIn(saved, frappe.get_list(kind, limit=0, pluck="name"))  # as Administrator
				for role in ("System Manager", "Church Manager", "Church Staff"):
					user = self.outsiders[role]
					self.assertFalse(frappe.has_permission(kind, "read", saved, user=user), (kind, role))
					frappe.set_user(user)
					if frappe.has_permission(kind, "read"):
						self.assertNotIn(saved, frappe.get_list(kind, limit=0, pluck="name"), (kind, role))
				frappe.set_user(self.get_insider(doctype))
				if kind != "Report":  # nobody but a manager of reports lists them
					self.assertTrue(frappe.has_permission(kind, "read", saved), (kind, doctype))
				frappe.set_user("Administrator")

	def save_beside(self, doctype: str, name: str) -> dict[str, str]:
		"""{kind: name} of what the insider of *doctype* can save beside the record *name*."""
		filters = json.dumps([[doctype, "name", "=", SECRET]])
		title = f"_Test {doctype}"
		kinds = {
			"Dashboard Chart": {
				"chart_name": title,
				"chart_type": "Count",
				"based_on": "creation",
				"filters_json": filters,
				"is_public": 1,
			},
			"Kanban Board": {"kanban_board_name": title, "field_name": "owner", "filters": filters},
			"List Filter": {"filter_name": SECRET, "filters": filters},
			"Number Card": {"label": title, "function": "Count", "filters_json": filters, "is_public": 1},
			"Report": {"report_name": title, "report_type": "Report Builder", "json": filters},
			"ToDo": {
				"reference_name": name,
				"description": SECRET,
				"allocated_to": self.get_insider(doctype),
			},
		}
		self.assertEqual({*kinds, "Comment", "File"}, set(SUBJECT_FIELDS))
		return {
			kind: frappe.new_doc(kind, **{SUBJECT_FIELDS[kind]: doctype}, **values).insert().name
			for kind, values in kinds.items()
		}

	def test_a_deleted_record_leaves_no_copy_in_deleted_documents(self):
		"""Every System Manager reads and restores Deleted Documents. A record takes its files along."""
		with self.running_what_waits_for_the_commit():
			for doctype, name in self.records.items():
				first, _second = (self.attach_file(doctype, name, number) for number in (1, 2))
				frappe.delete_doc("File", first)
				comment = frappe.get_doc(doctype, name).add_comment("Comment", SECRET)
				frappe.delete_doc("Comment", comment.name)
			frappe.get_doc("Cit Pay Run", self.records["Cit Pay Run"]).cancel()
			doctypes = (
				"Cit Pay Run",
				"Cit US Tax Answers",
				"Cit Payroll Worker",
				"Cit Payroll Employer",
				CASE,
			)
			for doctype in doctypes:
				frappe.delete_doc(doctype, self.records[doctype])

		left = {doctype for doctype, name in self.records.items() if frappe.db.exists(doctype, name)}
		self.assertFalse(left, "the run takes its slips and its due items along")
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": ("in", list(self.records.values()))}))
		self.assertFalse(frappe.db.exists("Deleted Document", {"data": ("like", f"%{SECRET}%")}))
		self.assertFalse(frappe.db.exists("Deleted Document", {"deleted_doctype": ("in", list(DOCTYPES))}))

	def attach_file(self, doctype: str, name: str, number: int) -> str:
		text = f"{SECRET} {doctype} {number}"
		file = frappe.new_doc("File", file_name=f"{text}.txt", content=text, is_private=1)
		file.update({"attached_to_doctype": doctype, "attached_to_name": name})
		return file.insert().name

	@contextmanager
	def running_what_waits_for_the_commit(self):
		pending, frappe.db.before_commit = frappe.db.before_commit, CallbackManager()
		try:
			yield
			frappe.db.before_commit.run()
		finally:
			frappe.db.before_commit = pending


class TestWebForms(ConfidentialRecordsTest):
	def test_no_web_form_takes_or_lists_a_record(self):
		"""Frappe saves what a guest sends, and offers the names of a Link field, without a permission check."""
		frappe.set_user(ensure_user("_test_confidential_web@example.com", "Web", ("Website Manager",)))
		for doctype in DOCTYPES:
			name = {"fieldname": "first_name", "fieldtype": "Link", "label": "Name", "options": doctype}
			for doc_type, fields in ((doctype, []), ("Cit Person", [name])):
				form = frappe.new_doc("Web Form", title=f"_Test {doctype}", doc_type=doc_type, is_standard=0)
				form.set("web_form_fields", fields)
				with self.assertRaisesRegex(
					frappe.PermissionError, "a web form can't", msg=(doc_type, doctype)
				):
					form.insert()


class TestSetupWizard(RollbackEachTest):
	def test_the_first_user_of_the_setup_wizard_loses_the_roles(self):
		"""Frappe gives that user every role. A user with the role profile keeps it."""
		hooks = frappe.get_hooks("setup_wizard_complete")
		setup_wizard_complete = frappe.get_attr(
			next(hook for hook in hooks if "churchit.confidential" in hook)
		)
		first_user = ensure_user("_test_confidential_wizard@example.com", "Wizard")
		frappe.get_doc("User", first_user).add_roles(*ROLES, "System Manager")
		setup_wizard_complete({"email": first_user})
		self.assertFalse(set(ROLES) & set(frappe.get_roles(first_user)))
		self.assertIn("System Manager", frappe.get_roles(first_user))

		for role in ROLES:
			holder = frappe.get_doc("User", make_holder(role))
			holder.append("role_profiles", {"role_profile": role})
			holder.save(ignore_permissions=True)
			setup_wizard_complete({"email": holder.name})
			self.assertIn(role, frappe.get_roles(holder.name))

		setup_wizard_complete(None)
