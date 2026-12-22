# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""/manifest.json, served the way frappe serves sitemap.xml: the file is its own base template."""

import json

from churchit.church_scope import is_multi_church
from churchit.cit_website.pwa import get_manifest

base_template_path = "www/manifest.json"


def get_context(context):
	# With branches the app takes the visitor's own church's name, so Frappe's page cache, which keeps
	# one copy per path for everyone, must not keep it. Otherwise pwa.clear_manifest drops the copy.
	context.no_cache = int(is_multi_church())
	context.manifest = json.dumps(get_manifest(), indent=1)
