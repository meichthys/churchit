# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The code behind each page of the member app, for the scan of published_fields.py.

A module of churchit/portal serves several pages, so its code is split by the page that each endpoint
names in `require_page`. A part that shows only while another page is on stands behind `is_on`, such as
`get_notices() if is_on("announcements") else []`.
"""

import ast
import inspect
from collections import defaultdict
from types import ModuleType

import frappe

from churchit.portal.nav import APP_PAGES

# Home is always on. Code that no endpoint of its module reaches, such as the app's boot, counts for it.
HOME = ""


def get_page_code(module_name: str) -> dict[tuple[str, frozenset[str]], str]:
	"""{(page, needs): code}: what *page* runs of a portal module while the other pages *needs* are on."""
	module = frappe.get_module(f"churchit.portal.{module_name}")
	definitions = get_definitions(module)
	parts = defaultdict(set)
	for name, node in definitions.items():
		if not is_endpoint(node):
			continue
		uses = get_uses(name, definitions)
		for page in get_required_pages(set().union(*uses.values()), definitions, module) or {HOME}:
			for needs, names in uses.items():
				parts[page, needs] |= names
	parts[HOME, frozenset()] |= definitions.keys() - set().union(*parts.values())

	return {
		part: ast.unparse(ast.Module([node for name, node in definitions.items() if name in names], []))
		for part, names in parts.items()
	}


def get_definitions(module: ModuleType) -> dict[str, ast.stmt]:
	"""The imports, functions and constants at the top of *module*, by name."""
	definitions = {}
	for node in ast.parse(inspect.getsource(module)).body:
		if isinstance(node, ast.ImportFrom):
			for name in node.names:
				definitions[name.asname or name.name] = ast.ImportFrom(node.module, [name], node.level)
		elif hasattr(node, "name"):
			definitions[node.name] = node
		else:
			for child in ast.walk(node):
				if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
					definitions[child.id] = node
	return definitions


def is_endpoint(node: ast.stmt) -> bool:
	"""Whether *node* is a function that the browser may call."""
	decorators = getattr(node, "decorator_list", [])
	return any(ast.unparse(decorator).startswith("frappe.whitelist(") for decorator in decorators)


def get_uses(endpoint: str, definitions: dict[str, ast.stmt]) -> dict[frozenset[str], set[str]]:
	"""{needs: names} of the *definitions* that *endpoint* runs, itself included."""
	uses = defaultdict(set)

	def follow(node, needs):
		match node:
			case ast.IfExp(ast.Call(ast.Name("is_on"), [ast.Constant(page)]), shown, other):
				follow(shown, needs | {page})
				follow(other, needs)
			case ast.If(ast.Call(ast.Name("is_on"), [ast.Constant(page)]), shown, other):
				follow(ast.Module(shown, []), needs | {page})
				follow(ast.Module(other, []), needs)
			case ast.Name(name) if name in definitions and name not in uses[needs]:
				uses[needs].add(name)
				follow(definitions[name], needs)
			case _:
				for child in ast.iter_child_nodes(node):
					follow(child, needs)

	follow(ast.Name(endpoint), frozenset())
	return uses


def get_required_pages(names: set[str], definitions: dict[str, ast.stmt], module: ModuleType) -> set[str]:
	"""The pages that the functions *names* pass to `require_page`. A helper may do it for its endpoint."""
	pages = set()
	for function in (definitions[name] for name in names):
		for node in ast.walk(function):
			match node:
				case ast.Call(ast.Name("require_page"), [ast.Constant(page)]):
					pages.add(page)
				case ast.Call(ast.Name("require_page"), [ast.Name(variable)]):
					pages |= get_pages_in(variable, function, module)
	return pages


def get_pages_in(variable: str, function: ast.stmt, module: ModuleType) -> set[str]:
	"""The page in the constant *variable* of *module*, or the pages that the browser may put in an argument.

	*function* checks such an argument against a constant that holds the pages it allows.
	"""
	if page := getattr(module, variable, None):
		return {page}
	constants = [getattr(module, node.id, None) for node in ast.walk(function) if isinstance(node, ast.Name)]
	allowed = [constant for constant in constants if isinstance(constant, tuple | dict)]
	return {page for page in APP_PAGES if any(page in constant for constant in allowed)}
