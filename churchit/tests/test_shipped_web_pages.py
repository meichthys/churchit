# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The shipped home, sermons, ministries, missions and beliefs Web Pages, the footer links and their patches."""

from unittest.mock import patch

import frappe
from frappe.utils import getdate

from churchit.cit_study.doctype.cit_sermon_handout.cit_sermon_handout import make_handout
from churchit.cit_website.pages import is_link_off, sync_page_switches
from churchit.patches import after_install
from churchit.patches.after_install import read_template
from churchit.patches.v2_0 import add_podcast_icon_to_sermons_page as podcast_icon
from churchit.tests.helpers import (
	RollbackEachTest,
	ensure_root_church,
	force_single_church,
	make_address,
	make_event,
	make_person,
)


def make_sermon(title, **values):
	return frappe.get_doc({"doctype": "Cit Sermon", "title": title, "publish": 1, **values}).insert(
		ignore_permissions=True
	)


def render(page, **context):
	return frappe.render_template(read_template(f"{page}.html"), context)


def count_queries(page):
	"""The queries one render of *page* runs, once a first render has filled the caches."""
	render(page)
	database = frappe.db.__class__
	with patch.object(database, "sql", autospec=True, side_effect=database.sql) as counted:
		render(page)
	return counted.call_count


def missionary_card(html, title):
	return html.partition(title)[2].partition('class="col-md-4')[0]


class TestShippedPages(RollbackEachTest):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		force_single_church()
		ensure_root_church()

	def setUp(self):
		super().setUp()
		frappe.local.form_dict = frappe._dict()

	def tearDown(self):
		frappe.local.form_dict = frappe._dict()
		super().tearDown()

	def switch_off(self, *routes):
		sync_page_switches()
		features = frappe.get_single("Cit Features")
		for route in routes:
			features.get("website_pages", {"route": route})[0].enabled = 0
		features.save()

	def test_the_home_page_shows_the_newest_sermon_not_the_last_edited(self):
		make_sermon("_Test Shipped Newest Sermon", sermon_date="2099-01-05")
		make_sermon("_Test Shipped Older Sermon", sermon_date="2098-01-05")

		html = render("home")
		self.assertIn("_Test Shipped Newest Sermon", html)
		self.assertNotIn("_Test Shipped Older Sermon", html)

	def test_the_upcoming_panel_does_not_repeat_the_next_gathering(self):
		make_event("_Test Shipped First Gathering", start_date=getdate(), start_time="00:00:01", publish=1)
		make_event("_Test Shipped Second Gathering", start_date=getdate(), start_time="00:00:02", publish=1)

		html = render("home")
		self.assertEqual(html.count("_Test Shipped First Gathering"), 1)
		self.assertIn("_Test Shipped Second Gathering", html.partition('class="home-schedule"')[2])

	def test_the_home_page_hides_links_to_a_switched_off_calendar_or_contact_page(self):
		make_event("_Test Shipped Linked Gathering", start_date=getdate(), start_time="00:00:01", publish=1)
		make_event("_Test Shipped Later Gathering", start_date=getdate(), start_time="00:00:02", publish=1)
		html = render("home")
		self.assertEqual(html.count('href="/calendar"'), 3)
		self.assertIn('href="/contact"', html)

		self.switch_off("calendar", "contact")
		html = render("home")
		self.assertNotIn('href="/calendar"', html)
		self.assertNotIn('href="/contact"', html)

	def test_before_setup_the_home_page_shows_no_login_details(self):
		html = render("home", get_church=lambda: None)
		self.assertIn("This website is being set up", html)
		self.assertIn('href="/login"', html)
		self.assertNotIn("Administrator", html)
		self.assertNotIn("Password", html)

	def test_a_sermon_card_shows_only_an_escaped_summary_of_its_notes(self):
		make_sermon(
			"_Test Shipped Summary Sermon",
			sermon_date="2099-03-02",
			notes="<p>_Test the opening &lt;script&gt;</p><h3>Points</h3><ol><li>_Test point one</li></ol>",
		)

		frappe.local.form_dict = frappe._dict(q="_Test Shipped Summary")
		html = render("sermons")
		self.assertIn("_Test the opening &lt;script&gt;", html)
		self.assertNotIn("_Test the opening <script>", html)
		self.assertNotIn("_Test point one", html)
		self.assertIn("Monday, March 2, 2099", html)

	def test_a_sermon_with_a_handout_shows_none_of_its_notes(self):
		sermon = make_sermon(
			"_Test Shipped Handout Sermon", sermon_date="2099-02-01", notes="<p>God so loved the [world].</p>"
		)
		make_handout(sermon.name)

		home = render("home")
		self.assertIn("_Test Shipped Handout Sermon", home)
		self.assertNotIn("[world]", home)

		frappe.local.form_dict = frappe._dict(q="_Test Shipped Handout")
		html = render("sermons")
		self.assertIn("_Test Shipped Handout Sermon", html)
		self.assertNotIn("[world]", html)

	def test_ministries_read_their_start_date_in_the_long_form(self):
		frappe.get_doc(
			{
				"doctype": "Cit Ministry",
				"ministry_name": "_Test Shipped Ministry",
				"publish": 1,
				"status": "Active",
				"start_date": "2021-09-12",
			}
		).insert(ignore_permissions=True)

		self.assertIn("Est. Sunday, September 12, 2021", render("ministries"))

	def test_a_missionary_photo_has_alt_text(self):
		frappe.get_doc(
			{
				"doctype": "Cit Missionary",
				"title": "_Test Shipped Missionary",
				"publish": 1,
				"photo": "/files/_test_shipped_missionary.png",
			}
		).insert(ignore_permissions=True)

		self.assertIn(
			'<img src="/files/_test_shipped_missionary.png" alt="_Test Shipped Missionary">',
			render("missions"),
		)

	def test_a_sermon_summary_skips_the_outline_heading_and_the_handout_blanks(self):
		make_sermon(
			"_Test Shipped Outline Sermon",
			sermon_date="2099-04-02",
			notes="<h3>I. The call</h3><p>Paul urges us by God's [mercy].</p><p>Second paragraph</p>",
		)

		home = render("home")
		frappe.local.form_dict = frappe._dict(q="_Test Shipped Outline")
		for html in (home, render("sermons")):
			self.assertIn("Paul urges us by God&#39;s mercy.", html)
			self.assertNotIn("The callPaul", html)
			self.assertNotIn("[mercy]", html)
			self.assertNotIn("Second paragraph", html)

	def test_the_missions_page_shows_the_map_only_with_a_listed_missionary(self):
		frappe.db.set_value("Cit Missionary", {"publish": 1}, "publish", 0)
		html = render("missions")
		self.assertNotIn('id="missions-map"', html)
		self.assertIn("Our missions information is being updated.", html)

		frappe.get_doc(
			{"doctype": "Cit Missionary", "title": "_Test Shipped Map Missionary", "publish": 1}
		).insert(ignore_permissions=True)
		self.assertIn('id="missions-map"', render("missions"))

	def test_the_list_pages_run_no_more_queries_for_more_rows(self):
		preacher = make_person("_Test Shipped", "Preacher").name
		agency = frappe.get_doc(
			{"doctype": "Cit Missionary Agency", "agency_name": "_Test Shipped Agency"}
		).insert(ignore_permissions=True)

		def add_rows(number):
			for row in range(number):
				# Dated after every other sermon, so each is on the first page of 12.
				make_sermon(
					f"_Test Shipped Count Sermon {number} {row}",
					prepared_by=preacher,
					sermon_date="2099-12-31",
				)
				frappe.get_doc(
					{
						"doctype": "Cit Missionary",
						"title": f"_Test Shipped Count Missionary {number} {row}",
						"publish": 1,
						"agency": agency.name,
						"country": "Kenya",
					}
				).insert(ignore_permissions=True)
				frappe.get_doc(
					{
						"doctype": "Cit Ministry",
						"ministry_name": f"_Test Shipped Count Ministry {number} {row}",
						"publish": 1,
						"status": "Active",
					}
				).insert(ignore_permissions=True)
				frappe.get_doc(
					{
						"doctype": "Cit Belief",
						"title": f"_Test Shipped Count Belief {number} {row}",
						"belief_statement": "_Test",
						"publish": 1,
					}
				).insert(ignore_permissions=True)

		pages = ("sermons", "missions", "ministries", "beliefs")
		add_rows(1)
		few = {page: count_queries(page) for page in pages}
		add_rows(3)
		many = {page: count_queries(page) for page in pages}

		self.assertEqual(many, few)
		self.assertIn("_Test Shipped Preacher", render("sermons"))
		card = (
			render("missions")
			.partition("_Test Shipped Count Missionary 1 0")[2]
			.partition('class="col-md-4')[0]
		)
		self.assertIn("_Test Shipped Agency", card)
		self.assertIn("flagcdn.com/w40/ke.png", card)

	def test_the_newest_sermon_of_a_series_opens_the_rest_of_it(self):
		series = frappe.get_doc(
			{"doctype": "Cit Sermon Series", "series_name": "_Test Shipped Series", "publish": 1}
		).insert(ignore_permissions=True)
		for day in (1, 2, 3):
			make_sermon(
				f"_Test Shipped Series Sermon {day}", series=series.name, sermon_date=f"2099-05-0{day}"
			)
		make_sermon("_Test Shipped Single Sermon", sermon_date="2099-05-04")

		frappe.local.form_dict = frappe._dict(q="_Test Shipped S")
		html = render("sermons")

		rows = html.split('<li class="sermon-entry">')[1:]
		self.assertEqual(len(rows), 2, "one row for the single sermon, one for the series")
		self.assertIn("_Test Shipped Single Sermon", rows[0])
		newest, _, rest = rows[1].partition("<details")
		self.assertIn("_Test Shipped Series Sermon 3", newest)
		self.assertIn("2 more sermons in _Test Shipped Series", rest)
		self.assertIn("_Test Shipped Series Sermon 2", rest)
		self.assertIn("_Test Shipped Series Sermon 1", rest)

	def test_the_missions_page_leaves_out_an_inactive_missionary(self):
		for title, status in (
			("_Test Shipped Active Missionary", "Active"),
			("_Test Shipped Gone Missionary", "Inactive"),
		):
			frappe.get_doc(
				{"doctype": "Cit Missionary", "title": title, "publish": 1, "status": status}
			).insert(ignore_permissions=True)

		html = render("missions")
		self.assertIn("_Test Shipped Active Missionary", html)
		self.assertNotIn("_Test Shipped Gone Missionary", html)

	def test_a_missionary_card_names_the_country_and_has_a_body_only_with_a_photo(self):
		for title, photo in (
			("_Test Shipped Photo Missionary", "/files/_test_shipped_photo.png"),
			("_Test Shipped Plain Missionary", None),
		):
			frappe.get_doc(
				{
					"doctype": "Cit Missionary",
					"title": title,
					"publish": 1,
					"photo": photo,
					"country": "Kenya",
				}
			).insert(ignore_permissions=True)

		html = render("missions")
		with_photo = missionary_card(html, "_Test Shipped Photo Missionary")
		plain = missionary_card(html, "_Test Shipped Plain Missionary")

		self.assertIn('class="card-body"', with_photo)
		self.assertNotIn('class="card-body"', plain)
		for card in (with_photo, plain):
			self.assertIn('<img src="https://flagcdn.com/w40/ke.png" alt="" style="width: 2em">', card)
			self.assertIn("Kenya", card.partition('alt=""')[2])
			self.assertNotIn("mailto:", card)

	def test_a_missionary_card_escapes_the_title_and_website_that_staff_type(self):
		frappe.get_doc(
			{
				"doctype": "Cit Missionary",
				"title": "_Test Shipped <b>Bold</b> Missionary",
				"publish": 1,
				"website": 'https://example.com/" onmouseover="alert(1)',
			}
		).insert(ignore_permissions=True)

		card = missionary_card(render("missions"), "_Test Shipped &lt;b&gt;Bold&lt;/b&gt; Missionary")

		self.assertNotIn("<b>Bold</b>", render("missions"))
		self.assertIn('href="https://example.com/&#34; onmouseover=&#34;alert(1)"', card)

	def test_the_next_gathering_is_a_named_section_and_the_emoji_are_hidden(self):
		make_event("_Test Shipped Named Gathering", start_date=getdate(), start_time="00:00:01", publish=1)
		make_event("_Test Shipped After Gathering", start_date=getdate(), start_time="00:00:02", publish=1)
		make_sermon("_Test Shipped Message Sermon", sermon_date="2099-06-07")
		church = frappe._dict(
			frappe.get_cached_doc("Cit Church", ensure_root_church()).as_dict(),
			address=make_address("_Test Shipped Home Address").name,
		)

		html = render("home", get_church=lambda: church)

		self.assertNotIn("<aside", html)
		self.assertIn('<section class="card home-aside" aria-labelledby="home-next-gathering">', html)
		self.assertIn('<h2 class="home-aside-title" id="home-next-gathering">', html)
		for emoji in ("📍", "🎧", "📅"):
			self.assertEqual(html.count(emoji), 1, emoji)
			self.assertIn(f'<span aria-hidden="true">{emoji}</span>', html)

	def test_sermons_come_twelve_to_a_page_with_older_and_newer_links(self):
		for day in range(1, 15):
			make_sermon(f"_Test Paged Sermon {day:02}", sermon_date=f"2099-07-{day:02}")
		frappe.local.form_dict = frappe._dict(q="_Test Paged Sermon")

		first = render("sermons")
		frappe.local.form_dict.page = "2"
		second = render("sermons")

		self.assertIn("_Test Paged Sermon 14", first)
		self.assertIn("_Test Paged Sermon 03", first)
		self.assertNotIn("_Test Paged Sermon 02", first)
		self.assertIn('href="/sermons?q=_Test+Paged+Sermon&page=2"', first)
		self.assertNotIn("Newer sermons", first)
		self.assertIn("_Test Paged Sermon 02", second)
		self.assertIn("_Test Paged Sermon 01", second)
		self.assertNotIn("_Test Paged Sermon 03", second)
		self.assertIn('href="/sermons?q=_Test+Paged+Sermon">&larr; Newer sermons', second)
		self.assertNotIn("Older sermons", second)

	def test_a_page_after_the_last_sermon_links_back_to_the_newest(self):
		make_sermon("_Test Last Page Sermon", sermon_date="2099-08-01")
		frappe.local.form_dict = frappe._dict(q="_Test Last Page", page="5")

		html = render("sermons")

		self.assertIn("There are no more sermons.", html)
		self.assertIn('href="/sermons?q=_Test+Last+Page"', html)
		self.assertNotIn("No sermons have been published yet", html)

	def test_a_series_opens_every_sermon_of_the_series_from_any_page(self):
		series = frappe.get_doc(
			{"doctype": "Cit Sermon Series", "series_name": "_Test Paged Series", "publish": 1}
		).insert(ignore_permissions=True)
		for day in range(1, 14):
			make_sermon(
				f"_Test Paged Series Sermon {day:02}", series=series.name, sermon_date=f"2099-09-{day:02}"
			)
		frappe.local.form_dict = frappe._dict(q="_Test Paged Series Sermon")

		self.assertIn("12 more sermons in _Test Paged Series", render("sermons"))

	def test_the_home_page_leaves_out_a_recurring_template(self):
		template = make_event(
			"_Test Shipped Template", start_date=getdate(), start_time="00:00:01", publish=1
		)
		frappe.db.set_value("Cit Event", template.name, "auto_repeat", 1)
		make_event("_Test Shipped Occurrence", start_date=getdate(), start_time="00:00:02", publish=1)

		html = render("home")

		self.assertNotIn("_Test Shipped Template", html)
		self.assertIn("_Test Shipped Occurrence", html)

	def test_the_next_gathering_reads_its_date_in_the_long_form(self):
		day = getdate()
		make_event("_Test Shipped Long Date", start_date=day, start_time="00:00:01", publish=1)
		make_event("_Test Shipped Short Date", start_date=day, start_time="00:00:02", publish=1)

		html = render("home")

		self.assertIn(frappe.utils.formatdate(day, "EEEE, MMMM d, yyyy"), html)
		schedule = html.partition('class="home-schedule"')[2]
		self.assertIn(f'<span class="home-schedule-date">{frappe.utils.formatdate(day)}</span>', schedule)

	def test_a_missionary_card_is_as_tall_as_its_own_text(self):
		frappe.get_doc(
			{"doctype": "Cit Missionary", "title": "_Test Shipped Short Missionary", "publish": 1}
		).insert(ignore_permissions=True)
		html = render("missions")
		self.assertIn('<div class="card">', html)
		self.assertNotIn("h-100", html)


class TestPodcastIconPatch(RollbackEachTest):
	def set_sermons_page(self, html):
		frappe.db.set_value("Web Page", "sermons", "main_section_html", html)

	def test_the_shipped_sermons_page_gets_the_podcast_icon(self):
		template = read_template("sermons.html")
		self.assertIn(podcast_icon.PODCAST_LINK, template)
		self.set_sermons_page(template.replace(podcast_icon.PODCAST_LINK, podcast_icon.SHIPPED_LINK))

		podcast_icon.execute()
		self.assertEqual(frappe.db.get_value("Web Page", "sermons", "main_section_html"), template)

	def test_a_church_that_changed_the_link_keeps_it(self):
		edited = '<a href="/podcast.xml">Our podcast</a>'
		self.set_sermons_page(edited)

		podcast_icon.execute()
		self.assertEqual(frappe.db.get_value("Web Page", "sermons", "main_section_html"), edited)


class TestFooterLinks(RollbackEachTest):
	def footer_urls(self):
		return [row.url for row in frappe.get_doc("Website Settings").footer_items]

	def test_install_links_the_guest_pages_from_the_footer(self):
		after_install._setup_website_settings()

		self.assertEqual(
			self.footer_urls(), ["/connection-card/new", "/prayer-request-anonymous/new", "/portal"]
		)

	def test_a_switched_off_page_loses_its_footer_link(self):
		self.assertTrue(is_link_off("/connection-card/new", {"connection-card"}))
		self.assertTrue(is_link_off("/prayer-request-anonymous/new", {"prayer-request-anonymous"}))
