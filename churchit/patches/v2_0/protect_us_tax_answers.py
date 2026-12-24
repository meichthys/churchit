# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

from churchit.ai.private_doctypes import add_to_lists_with_rows


def execute():
	"""Keep the tax answers of workers away from AI, like the other pay records."""
	doctypes = ("Cit US Tax Answers",)
	add_to_lists_with_rows({"private_model_doctypes": doctypes, "blocked_knowledge_doctypes": doctypes})
