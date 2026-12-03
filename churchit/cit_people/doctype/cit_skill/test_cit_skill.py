# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

import frappe

from churchit.cit_people.doctype.cit_skill.cit_skill import STARTER_GIFTS
from churchit.patches.after_install import execute as after_install
from churchit.tests.helpers import RollbackEachTest

GIFTS = [skill_name for skill_name, _description in STARTER_GIFTS]


class TestStarterGifts(RollbackEachTest):
	def test_a_new_site_gets_the_gifts(self):
		frappe.db.delete("Cit Skill", {"name": ("in", GIFTS)})

		after_install()

		self.assertEqual(frappe.db.count("Cit Skill", {"name": ("in", GIFTS)}), len(GIFTS))
