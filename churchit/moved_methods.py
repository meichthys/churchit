# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The old paths of the whitelisted methods that moved with the rename to "Cit " (issue #301).

Remove this module and its use in hooks.py in the next release.

The rename moved each module folder (church_people to cit_people) and each doctype folder (function to
cit_event). A client that got its script before the upgrade still calls the old path: a desk script that
the browser keeps (public/js), an open website page or kiosk, a web form, a workspace block or the
installed member app. hooks.py gives this map to `override_whitelisted_methods`, which /api/method,
/api/v2/method and MCP apply. Frappe then checks the moved function's own whitelist, guest access and
HTTP methods. After a migrate the desk asks for a reload, and its form and page scripts then come fresh,
so they need no old path.
"""

MOVED_METHODS = {
	"churchit.church_communications.doctype.bulletin.bulletin.download_pdf": "churchit.cit_communications.doctype.cit_bulletin.cit_bulletin.download_pdf",
	"churchit.church_communications.preferences.set_preference": "churchit.cit_communications.preferences.set_preference",
	"churchit.church_communications.push.subscribe": "churchit.cit_communications.push.subscribe",
	"churchit.church_communications.push.unsubscribe": "churchit.cit_communications.push.unsubscribe",
	"churchit.church_foundations.church_access.set_church_filter_expansion": "churchit.cit_foundations.church_access.set_church_filter_expansion",
	"churchit.church_foundations.church_access.set_include_branches": "churchit.cit_foundations.church_access.set_include_branches",
	"churchit.church_ministries.doctype.function_check_in.function_check_in.check_in_persons": "churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in.check_in_persons",
	"churchit.church_ministries.doctype.function_check_in.function_check_in.print_name_tags": "churchit.cit_ministries.doctype.cit_event_check_in.cit_event_check_in.print_name_tags",
	"churchit.church_ministries.kiosk.check_in": "churchit.cit_ministries.kiosk.check_in",
	"churchit.church_ministries.kiosk.check_in_code": "churchit.cit_ministries.kiosk.check_in_code",
	"churchit.church_ministries.kiosk.find_household": "churchit.cit_ministries.kiosk.find_household",
	"churchit.church_ministries.member_attendance.change_own_attendance": "churchit.cit_ministries.member_attendance.change_own_attendance",
	"churchit.church_ministries.member_ministry_team.add_own_block": "churchit.cit_ministries.member_ministry_team.add_own_block",
	"churchit.church_ministries.member_ministry_team.answer_by_key": "churchit.cit_ministries.member_ministry_team.answer_by_key",
	"churchit.church_ministries.member_ministry_team.answer_own_assignment": "churchit.cit_ministries.member_ministry_team.answer_own_assignment",
	"churchit.church_ministries.member_ministry_team.ask_for_replacement": "churchit.cit_ministries.member_ministry_team.ask_for_replacement",
	"churchit.church_ministries.member_ministry_team.ask_for_replacement_by_key": "churchit.cit_ministries.member_ministry_team.ask_for_replacement_by_key",
	"churchit.church_ministries.member_ministry_team.get_replacement_candidates": "churchit.cit_ministries.member_ministry_team.get_replacement_candidates",
	"churchit.church_ministries.member_ministry_team.get_replacement_candidates_by_key": "churchit.cit_ministries.member_ministry_team.get_replacement_candidates_by_key",
	# The serving calendar feed, which a member's calendar app keeps reading at the link it was given.
	"churchit.church_ministries.member_ministry_team.get_team_calendar": "churchit.cit_ministries.member_ministry_team.get_team_calendar",
	"churchit.church_ministries.member_ministry_team.make_own_calendar_key": "churchit.cit_ministries.member_ministry_team.make_own_calendar_key",
	"churchit.church_ministries.member_ministry_team.remove_own_block": "churchit.cit_ministries.member_ministry_team.remove_own_block",
	"churchit.church_ministries.member_ministry_team.set_own_frequency": "churchit.cit_ministries.member_ministry_team.set_own_frequency",
	# A song file link that the member app shows on the Serving page.
	"churchit.church_ministries.songs.media.get_team_song_file": "churchit.cit_ministries.songs.media.get_team_song_file",
	"churchit.church_missions.doctype.missionary.missionary.get_map_markers": "churchit.cit_missions.doctype.cit_missionary.cit_missionary.get_map_markers",
	"churchit.church_missions.doctype.missionary.missionary.get_public_map_markers": "churchit.cit_missions.doctype.cit_missionary.cit_missionary.get_public_map_markers",
	"churchit.church_operations.ai.action_items": "churchit.cit_operations.ai.action_items",
	"churchit.church_people.address_states.get_state_names": "churchit.cit_people.address_states.get_state_names",
	"churchit.church_people.ai_actions.brief": "churchit.cit_people.ai_actions.brief",
	"churchit.church_people.ai_actions.describe_people": "churchit.cit_people.ai_actions.describe_people",
	"churchit.church_people.ai_actions.draft_note": "churchit.cit_people.ai_actions.draft_note",
	"churchit.church_people.ai_actions.suggest_import_mapping": "churchit.cit_people.ai_actions.suggest_import_mapping",
	"churchit.church_people.doctype.group.group.add_people": "churchit.cit_people.doctype.cit_group.cit_group.add_people",
	"churchit.church_people.group_api.decide_join_request": "churchit.cit_people.group_api.decide_join_request",
	"churchit.church_people.group_api.get_member_groups": "churchit.cit_people.group_api.get_member_groups",
	"churchit.church_people.group_api.join_group": "churchit.cit_people.group_api.join_group",
	"churchit.church_people.group_api.joinable_public_groups": "churchit.cit_people.group_api.joinable_public_groups",
	"churchit.church_people.group_api.leave_group": "churchit.cit_people.group_api.leave_group",
	"churchit.church_people.group_api.message_group": "churchit.cit_people.group_api.message_group",
	"churchit.church_people.group_meetings.record_group_attendance": "churchit.cit_people.group_meetings.record_group_attendance",
	"churchit.church_people.list_actions.get_household_adult_emails": "churchit.cit_people.list_actions.get_household_adult_emails",
	"churchit.church_people.list_actions.get_household_emails": "churchit.cit_people.list_actions.get_household_emails",
	"churchit.church_people.list_actions.get_people_emails": "churchit.cit_people.list_actions.get_people_emails",
	"churchit.church_people.list_actions.mark_inactive": "churchit.cit_people.list_actions.mark_inactive",
	"churchit.church_people.list_actions.new_church_email": "churchit.cit_people.list_actions.new_church_email",
	"churchit.church_people.member_access.add_household_child": "churchit.cit_people.member_access.add_household_child",
	"churchit.church_people.merge.get_merge_choices": "churchit.cit_people.merge.get_merge_choices",
	"churchit.church_prayers.api.create_prayer": "churchit.cit_prayers.api.create_prayer",
	"churchit.church_setup.ai.draft_followup_workflow": "churchit.cit_setup.ai.draft_followup_workflow",
	"churchit.church_setup.ai.draft_question_set": "churchit.cit_setup.ai.draft_question_set",
	"churchit.church_setup.doctype.form_response.form_response.get_form": "churchit.cit_setup.doctype.cit_form_response.cit_form_response.get_form",
	"churchit.church_setup.doctype.form_response.form_response.pay": "churchit.cit_setup.doctype.cit_form_response.cit_form_response.pay",
	"churchit.church_study.ai.study_helper": "churchit.cit_study.ai.study_helper",
	"churchit.church_study.doctype.bible_memory_item.bible_memory_item.complete_session": "churchit.cit_study.doctype.cit_bible_memory_item.cit_bible_memory_item.complete_session",
	"churchit.church_study.doctype.bible_memory_item.bible_memory_item.record_mistake": "churchit.cit_study.doctype.cit_bible_memory_item.cit_bible_memory_item.record_mistake",
	"churchit.church_summary.ai.get_weekly_note": "churchit.cit_summary.ai.get_weekly_note",
	"churchit.church_summary.ai.set_weekly_note": "churchit.cit_summary.ai.set_weekly_note",
	"churchit.church_website.ai.translate_web_page": "churchit.cit_website.ai.translate_web_page",
	"churchit.church_website.api.get_published_fields": "churchit.cit_website.api.get_published_fields",
	"churchit.church_website.api.get_published_web_page": "churchit.cit_website.api.get_published_web_page",
	"churchit.church_website.api.get_website_home_page": "churchit.cit_website.api.get_website_home_page",
	"churchit.church_website.contact.send_message": "churchit.cit_website.contact.send_message",
	"churchit.church_website.theme_palette.get_website_theme_palette": "churchit.cit_website.theme_palette.get_website_theme_palette",
	"churchit.church_website.theme_palette.get_website_theme_palettes": "churchit.cit_website.theme_palette.get_website_theme_palettes",
}
