# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""Download each Bible text that a site took from the Free Use Bible API again, because spaces are missing
in it, above all where words of Jesus begin or end. A background job does it: until the new text is there,
and also when it can't be had, the old one stays readable."""

import frappe

from churchit import scripture


def execute():
	for name in frappe.get_all(
		scripture.TRANSLATION,
		filters={"source": scripture.FREE_USE_BIBLE_API, "text_file": ("is", "set")},
		pluck="name",
	):
		# A text that the app ships has a file of its own only after Download Again, so from_api fits it too.
		frappe.get_doc(scripture.TRANSLATION, name).queue_download(from_api=True)
