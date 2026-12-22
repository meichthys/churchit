# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Read each Free Use Bible API text that the app ships, the KJV, from the app, and delete the
site's own copy of it, which every files backup carried."""

import frappe

from churchit import scripture


def execute():
	# Old per-site cache keys had no TTL, and a shipped text is now shared under its app file's hash.
	for name in frappe.get_all(scripture.TRANSLATION, pluck="name"):
		scripture.clear_cache(name)

	for name in frappe.get_all(
		scripture.TRANSLATION,
		filters={
			"source": scripture.FREE_USE_BIBLE_API,
			"source_id": ("in", list(scripture.get_shipped_texts())),
		},
		pluck="name",
	):
		frappe.get_doc(scripture.TRANSLATION, name).use_shipped_text()
