# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Rename every churchit doctype, module and renamed record to its "Cit " name, before the model sync.

The new code ships only the new names, so the sync would make empty tables beside the data, and the orphan
sweep would then delete the old DocTypes. This runs first, while the database still has the old schema.

1. Refuse a site with the old modules that did not run every patch of the last release, because those
   patches are gone.
2. Rename the DocTypes with rename_doc, then move what it leaves under the old name (renamed_doctypes).
3. Merge each old Module Def into the new one that migrate made from modules.txt.
4. Rename the shipped records whose names change, so the sync updates them instead of adding copies,
   and point the reports saved from a renamed report at its new name.
5. Rename the old names inside saved views and in columns that store doctype or field names, desk routes
   or translations (stored_names).
6. Refuse to go on if a churchit DocType would still lose its data to the orphan sweep.

Each DocType rename commits (RENAME TABLE), so every step skips what is done and the patch can run again
after a crash. A fresh install marks this patch done without running it. patches.txt runs it again for a site
with the nine doctypes that develop named "Cit Church ..." (see rename_map).
"""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.model.rename_doc import rename_doc
from frappe.model.sync import create_entity_file_map
from frappe.utils.global_search import sync_global_search

from churchit.patches.v2_0.released_patches import LAST_RELEASE, PATCHES
from churchit.patches.v2_0.rename_map import DOCTYPES, MODULES, RECORDS
from churchit.patches.v2_0.renamed_doctypes import finish_renamed_doctype, rename_deleted_documents
from churchit.patches.v2_0.saved_views import rename_saved_views
from churchit.patches.v2_0.stored_names import rename_stored_names

CHURCHIT_MODULES = {*MODULES, *MODULES.values()}


def execute():
	with patch_mode():
		refuse_a_site_behind_the_last_release()
		# Search rows still queued name the old doctypes; write them now, so the rename moves them too.
		sync_global_search()
		rename_doctypes()
		for old, new in DOCTYPES.items():
			if frappe.db.exists("DocType", new):
				finish_renamed_doctype(old, new)
		rename_deleted_documents()
		merge_modules()
		rename_records()
		rename_saved_views()
		rename_stored_names()
		refuse_an_unfinished_rename()


@contextmanager
def patch_mode():
	"""Run as migrate runs a patch: in_patch on and developer mode off, so no rename writes app files.

	migrate sets both itself. A direct call from a test or the console does not, and in developer mode
	rename_doc would export DocType JSON into the app, or move its folders.
	"""
	in_patch, developer_mode = frappe.flags.in_patch, frappe.local.conf.developer_mode
	frappe.flags.in_patch = True
	frappe.local.conf.developer_mode = 0
	try:
		refresh_module_map()
		reset_link_caches()
		yield
	finally:
		frappe.flags.in_patch = in_patch
		frappe.local.conf.developer_mode = developer_mode


def refresh_module_map():
	"""Read the modules from the new modules.txt: a cached map still names the old module folders."""
	frappe.cache.delete_value("app_modules")
	frappe.client_cache.delete_value("installed_app_modules")
	frappe.setup_module_map()


def reset_link_caches():
	"""Forget the link fields Frappe caches per process, which still name the tables a rename moved."""
	frappe.flags.link_fields = {}
	frappe.local.dynamic_link_map = None


def refuse_a_site_behind_the_last_release():
	"""Stop before any change unless the site ran every patch of the last release before the rename.

	A site without the old modules was renamed before or installed after the rename, so it has none to run.
	A patch that `migrate --skip-failing` only skipped counts as run, because the old code could only try
	it again. The rename deletes it, so each one is printed and logged for a System Manager.
	"""
	if not any(frappe.db.exists("Module Def", old) for old in MODULES):
		return
	logs = frappe.get_all("Patch Log", filters={"patch": ("in", PATCHES)}, fields=["patch", "skipped"])
	done = {log.patch for log in logs}
	missing = [patch for patch in PATCHES if patch not in done]
	if missing:
		frappe.throw(
			_(
				"Update Churchit to version {0} (commit {1}), the last release before the Cit rename, run "
				"migrate, then update again. This site did not run {2} of the patches of that release, for "
				'example {3}. The README section "Updating to the Cit names" gives the steps.'
			).format(LAST_RELEASE["version"], LAST_RELEASE["commit"], len(missing), missing[0]),
			title=_("Churchit is too old to update"),
		)
	ran = {log.patch for log in logs if not log.skipped}
	for patch in PATCHES:
		if patch not in ran:
			log_skipped_patch(patch)


def log_skipped_patch(patch: str):
	"""Print and log once that *patch* never ran. Error Log keeps its rows when a crashed run rolls back."""
	title = f"Churchit rename: skipped patch {patch}"
	message = (
		f"Migrate skipped the patch {patch} of the last release before the Cit rename (--skip-failing). "
		"This update deletes that patch, so it cannot run again. Do its work by hand, or restore the backup "
		"taken before this update, correct the error and migrate the last release again."
	)
	print(f"Churchit rename: {message}")
	if not frappe.db.exists("Error Log", {"method": title}):
		frappe.log_error(title=title, message=message)


def rename_doctypes():
	"""Rename each churchit DocType, its table and every link to it."""
	for old, new in DOCTYPES.items():
		is_churchit = is_churchit_doctype(old)
		has_new = frappe.db.exists("DocType", new)
		if is_churchit and has_new:
			frappe.throw(
				_(
					"Both {0} and {1} exist, so the update cannot tell which one holds the data. "
					"Restore the backup taken before the update and ask for help."
				).format(old, new),
				title=_("Churchit update stopped"),
			)
		if is_churchit:
			frappe.rename_doc("DocType", old, new, force=True, show_alert=False, rebuild_search=False)
			reset_link_caches()
		elif has_new and not frappe.db.exists("DocType", old):
			finish_table_rename(old, new)


def is_churchit_doctype(name: str) -> bool:
	"""Whether *name* is a standard DocType of a churchit module (custom and other apps' ones stay)."""
	row = frappe.db.get_value("DocType", name, ["custom", "module"], as_dict=True)
	return bool(row) and not row.custom and row.module in CHURCHIT_MODULES


def finish_table_rename(old: str, new: str):
	"""Rename the table that a rename left behind when it stopped at RENAME TABLE.

	MariaDB commits before a RENAME TABLE, so the DocType row can carry the new name while the table
	still has the old one.
	"""
	if frappe.db.table_exists(old, cached=False) and not frappe.db.table_exists(new, cached=False):
		frappe.db.rename_table(old, new)


def merge_modules():
	"""Merge each old Module Def into the new one, which migrate already made from modules.txt.

	frappe.rename_doc refuses a module an app ships, so this calls rename_doc without its checks. A merge
	moves every Link to the module. Block Module stores the name as Data, so that moves by hand.
	"""
	for old, new in MODULES.items():
		if frappe.db.exists("Module Def", old):
			rename_doc(
				"Module Def",
				old,
				new,
				merge=bool(frappe.db.exists("Module Def", new)),
				force=True,
				validate=False,
				show_alert=False,
				rebuild_search=False,
			)
			reset_link_caches()
		blocked = frappe.qb.DocType("Block Module")
		frappe.qb.update(blocked).set(blocked.module, new).where(blocked.module == old).run()
	refresh_module_map()


def rename_records():
	"""Rename churchit's shipped records whose names change, so the sync updates them instead of copying."""
	for doctype, names in RECORDS.items():
		for old, new in names.items():
			if is_churchit_record(doctype, old) and not frappe.db.exists(doctype, new):
				frappe.rename_doc(doctype, old, new, force=True, show_alert=False, rebuild_search=False)
				reset_link_caches()
	rename_report_references()


def rename_report_references():
	"""Point each report saved with Save As from a renamed report at its new name, kept in a Data field."""
	report = frappe.qb.DocType("Report")
	for old, new in RECORDS["Report"].items():
		if not frappe.db.exists("Report", old):
			frappe.qb.update(report).set(report.reference_report, new).where(
				report.reference_report == old
			).run()


def is_churchit_record(doctype: str, name: str) -> bool:
	"""Whether the record *name* is churchit's: by its module, or for an Onboarding Step by its doctype."""
	if doctype == "Onboarding Step":
		return frappe.db.get_value(doctype, name, "reference_document") in DOCTYPES.values()
	return frappe.db.get_value(doctype, name, "module") in CHURCHIT_MODULES


def refuse_an_unfinished_rename():
	"""Stop before the model sync if a churchit DocType, module or table still has its old name.

	After the patches, migrate deletes every standard DocType that has no JSON file, and its data stays in
	a table that nothing reads. A DocType the rename missed would lose its data that way.
	"""
	shipped = create_entity_file_map(["DocType"])["DocType"]
	doctypes = frappe.get_all(
		"DocType", filters={"custom": 0, "module": ("in", list(CHURCHIT_MODULES))}, pluck="name"
	)
	no_file = [name for name in doctypes if name not in shipped]
	old_tables = [old for old in DOCTYPES if is_table_left_behind(old)]
	old_modules = [old for old in MODULES if frappe.db.exists("Module Def", old)]
	problems = []
	if no_file:
		problems.append(_("These DocTypes have no file in the app: {0}.").format(", ".join(no_file)))
	if old_tables:
		problems.append(_("These tables keep their old names: {0}.").format(", ".join(old_tables)))
	if old_modules:
		problems.append(_("These modules keep their old names: {0}.").format(", ".join(old_modules)))
	if problems:
		frappe.throw(
			" ".join(
				[
					_("The rename to Cit did not finish. Restore the backup taken before the update."),
					*problems,
				]
			),
			title=_("Churchit update stopped"),
		)


def is_table_left_behind(old: str) -> bool:
	"""Whether the table of the old doctype *old* is still there and churchit's.

	Another app can ship a DocType of that name with its own table, as Frappe Learning ships Function.
	"""
	if not frappe.db.table_exists(old, cached=False):
		return False
	module = frappe.db.get_value("DocType", old, "module")
	return module is None or module in CHURCHIT_MODULES
