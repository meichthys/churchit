# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import json

import frappe
import requests
from frappe import _
from frappe.model.document import Document

from churchit import scripture


class CitBibleTranslation(Document):
	def validate(self):
		if self.is_free_use:
			if not self.source_id:
				frappe.throw(_("Enter the translation's Free Use Bible API ID, such as BSB."))
			changed = self.has_value_changed("source") or self.has_value_changed("source_id")
			if changed and self.has_shipped_text:
				self.update(self.get_shipped_text_details())
				self.flags.use_shipped_text = True
			# flags.skip_download: added without fetching its text yet, by the setup wizard or the
			# migration patch; churchit.scripture.is_readable downloads it the first time it is read.
			elif changed and not self.flags.skip_download:
				self.status = "Downloading"
				self.flags.queue_download = True
		elif self.has_value_changed("source") or self.has_value_changed("text_file"):
			self.read_text_file()

	def on_update(self):
		scripture.clear_cache(self.name)
		if self.flags.use_shipped_text:
			self.remove_text_file()
		if self.flags.queue_download:
			self.queue_download()

	def on_trash(self):
		scripture.clear_cache(self.name)

	def after_rename(self, old, new, merge=False):
		scripture.clear_cache(old)

	@property
	def is_free_use(self):
		return self.source == scripture.FREE_USE_BIBLE_API

	@property
	def has_shipped_text(self) -> bool:
		return self.is_free_use and self.source_id in scripture.get_shipped_texts()

	def read_text_file(self):
		"""Parse an imported file on save, so a bad file fails here rather than in the reader."""
		self.status, self.verse_count = "No Text", 0
		if not self.text_file:
			return
		if not frappe.db.get_value("File", {"file_url": self.text_file}, "is_private"):
			frappe.throw(_("Attach the text as a private file, so the website does not publish it."))
		self.verse_count = scripture.count_verses(scripture.load_text(self.text_file))
		if not self.verse_count:
			frappe.throw(_("{0} holds no verses.").format(self.text_file))
		self.status = "Ready"

	@frappe.whitelist(methods=["POST"])
	def download_again(self) -> None:
		"""Download a free translation's text again from the API, in a background job. Changes data."""
		self.reload()  # the saved record, not the copy the browser sent
		self.check_permission("write")
		if not self.is_free_use:
			frappe.throw(_("Only a Free Use Bible API translation can be downloaded."))
		self.db_set("status", "Downloading")
		self.queue_download(from_api=True)

	def queue_download(self, from_api: bool = False):
		frappe.enqueue_doc(
			self.doctype,
			self.name,
			"download_text",
			queue="long",
			timeout=900,
			enqueue_after_commit=True,
			from_api=from_api,
		)

	def download_text(self, from_api: bool = False):
		"""Background job: fetch the whole translation and attach it as a private file.

		A text the app ships is read from the app instead, unless *from_api* asks for the API's copy. A
		translation that is still Ready is read from its old file until then, and when the download fails.
		"""
		if not self.is_free_use:
			return
		if self.has_shipped_text and not from_api:
			self.use_shipped_text()
			return
		try:
			data = scripture.download_free_use_bible(self.source_id)
			verse_count = scripture.count_verses(scripture.from_free_use_json(data))
		except (requests.RequestException, KeyError, TypeError, ValueError):
			self.log_error(_("Could not download {0} from the Free Use Bible API").format(self.name))
			if self.status != "Ready":
				self.db_set("status", "Failed")
			return
		self.attach_text(data, verse_count)

	def use_shipped_text(self):
		"""Read the text the app ships, and delete the site's own copy, so the site stores no text."""
		self.remove_text_file()
		self.db_set(self.get_shipped_text_details())
		scripture.clear_cache(self.name)

	def get_shipped_text_details(self) -> dict:
		data = scripture.read_shipped_text(self.source_id)
		verse_count = scripture.count_verses(scripture.from_free_use_json(data))
		return self.get_text_details(data, verse_count, text_file=None)

	def attach_text(self, data, verse_count):
		"""Replace the text file with a Free Use Bible API download and fill in what it says about itself.

		The old file goes last, because a File is deleted from the disk at once and no rollback restores it.
		"""
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{self.name}.json",
				"content": json.dumps(data, ensure_ascii=False),
				"is_private": 1,
				"attached_to_doctype": self.doctype,
				"attached_to_name": self.name,
				"attached_to_field": "text_file",
			}
		).insert(ignore_permissions=True)
		self.db_set(self.get_text_details(data, verse_count, file.file_url))
		self.remove_text_file(keep=file.name)
		scripture.clear_cache(self.name)

	def get_text_details(self, data: dict, verse_count: int, text_file: str | None) -> dict:
		"""The fields a Free Use Bible API text fills in, from what it says about itself."""
		details = data.get("translation") or {}
		return {
			"text_file": text_file,
			"status": "Ready",
			"verse_count": verse_count,
			"language": self.language or details.get("languageEnglishName"),
			"text_direction": details.get("textDirection") or "ltr",
			"website": self.website or details.get("website"),
			"license_url": self.license_url or details.get("licenseUrl"),
		}

	def remove_text_file(self, keep: str = ""):
		"""Delete the text's file, though text_file still names it (Frappe 17 refuses that unless forced).

		*keep* names the File that has replaced it.
		"""
		for file in frappe.get_all(
			"File",
			filters={
				"name": ("!=", keep),
				"attached_to_doctype": self.doctype,
				"attached_to_name": self.name,
				"attached_to_field": "text_file",
			},
			pluck="name",
		):
			frappe.delete_doc("File", file, ignore_permissions=True, force=True)
