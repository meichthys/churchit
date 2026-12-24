# AGENTS.md

Notes for anyone (person or agent) adding functionality to Churchit. `README.md` covers installing,
contributing and how the app ships its data, and each module's docstring explains how that area
works. This file covers the things that are not visible in a diff and will break quietly if you do
not know them.

Read this before adding a doctype, a report, a chart, a notification, or a page. The general rules
come first, from "The one invariant" to "House style". Notes on single areas of the app follow.

Every churchit doctype and module has a name that starts with "Cit ", such as `Cit Person` and
`Cit People`, and the desk shows its English label (see "Translations"). Prose here calls a doctype by
the name that users know, such as Person or Event. Code spans use its full name or its controller
class (`CitPerson.validate`).

## The one invariant

A site can run in **multi-church** mode: one main church with branch churches under it, switched on
in `Cit Features`. Records belong to a church, and a user sees only their own church's records
unless they opt into the branches beneath it.

People and families are the exception. Every church reads the whole directory, the way one
congregation over several campuses expects. Only a person's own church may change them.
`Keep People and Families Private to Each Church` in `Cit Features` scopes them like every
other record, except their addresses, which the staff of every church read (see "Roles"). Records
about a person, such as care requests, counseling and giving, keep their own church either way.

The failure mode is silent. Nothing errors when you get this wrong; a branch simply sees rows that
belong to another church. The hygiene tests in `churchit/tests/` (`test_*_hygiene.py`) check the
rules below where they can. CI does not run the tests, so run them before you commit.

Access rides on native Frappe **User Permissions** on `Cit Church`. A user's `CitPerson.church` drives the
permission; `hide_descendants` is the "include branch churches" switch. A user with no Church
permission sees every church. `permission_query_conditions` is never used for church scoping.
Person (a member lists their own record and the household Children they may edit, see "Member
portal"), Family (a member's own household), Person Note (Note Category roles), Follow-up Card (the
Church Follow-up role), Prayer Request (Visibility), and Pledge and Event Sign-Up (a member's own
records, `member_access.own_records_query_conditions`) use it for other rules.

The directory is the one place where User Permissions do not limit a record by its church. The
`church` Link on `Cit Person` and `Cit Family` ships with `ignore_user_permissions: 1`, so User Permissions
do not filter them. A User Permission cannot tell a read from a write, so the `has_permission` hook
`church_scope.refuse_changing_another_churches_people` refuses every other action outside the
user's churches. A Frappe `has_permission` hook refuses on any falsy return, `None` included. When
the directory is private, `multi_church.apply_people_privacy` adds a Property Setter that turns
the flag off.

A read of `Cit Person` or `Cit Family` that a user sees must follow the setting. `frappe.get_list` does this
by itself. A raw read asks `church_scope.is_people_directory_private()`, as the Check-In Station
does. A count is the opposite case: Frappe's own count totals every church. A Number Card or
Dashboard Chart over `Cit Person` or `Cit Family` must be Custom and count only the reader's churches. A
card calls `churchit.dashboard.count_people` or `count_families`, or `count_people_in_list` for a
saved Person list. A chart source scopes its query with `scoped` or `church_query_filters`, as the
Life Events and People Added sources do.

## Reading data: the rule that matters most

| API                      | Applies the reader's church?    |
| ------------------------ | ------------------------------- |
| `frappe.get_list`        | **yes**, Frappe does it for you, shared records included |
| `frappe.get_all`         | **no**                          |
| `frappe.db.count`        | **no**                          |
| `frappe.qb` / raw SQL    | **no**                          |
| A child table            | only through `get_list` with `parent_doctype` |

`frappe.get_all` looking permission-aware is the single most common mistake in this codebase; it is
`get_list` with permissions turned off. Prefer `get_list` for anything a user will see. When you
need the others, scope them yourself with `churchit/church_scope.py`:

```python
from churchit.church_scope import church_filters, church_query_filters, scoped

scoped(query, Person, filters)  # query builder, for the churches the reader may see
frappe.get_all("Cit Person", filters=church_query_filters(filters))  # same, as a filters dict
frappe.get_all("Cit Fund", filters=church_filters(church, allow_giving=1))  # one known church
```

The first two answer "what may this reader see", so they belong in reports and desk code. The third
answers "what belongs to this church", so it belongs on public pages and anywhere the church comes
from the record rather than the reader. All three admit shared records, so use them rather than
writing `church == x` by hand, which would silently drop everything shared.

A child table carries no church of its own. `frappe.get_list` reads one only with `parent_doctype`:
it joins the parent and applies the parent's permissions, church included. Every other API applies
nothing, so scope the parent and join to it, the way the Life Events chart source joins
`Cit Life Event` to `Cit Person`.

`churchit/tests/test_church_scope_hygiene.py` fails on a `frappe.get_all`, `frappe.db.count` or
`frappe.qb.DocType` call that names a scoped doctype as a literal, unless the function holding it
calls a `church_scope` helper. It skips reports, patches, setup and tests. It does not see a doctype
held in a variable, `frappe.db.get_value`, `frappe.db.exists`, `frappe.get_doc`, `frappe.qb.from_`
or raw SQL, so scope those yourself. If a particular read genuinely cannot cross churches, say so
where it happens:

```python
# church-scope: a shared room has one diary for every church, so a clash is found across all of them
conflicts = frappe.qb.from_(Booking).where(Booking.room == self.room)
```

The reason is required and lives in the function holding the read, so review sees it and the next
read in the same file still has to justify itself.

## Whitelisted endpoints: the desk is not a rule

A link field's dropdown filters by church and its pre-save check refuses a name typed in by hand, so
the desk looks safe. But a whitelisted function that takes a name is called directly by anyone with
a login, and `PRSN-.####` names are a counter anyone can walk.

- A **document method** (`self`) is not safe on its own. `run_doc_method` checks only **read**, and
  called with `docs` it checks the copy the browser sent, whose `church`, `owner` and `user` the
  caller fills in. Before a method writes, sends, or reads anything beyond the document, it checks
  the stored record: `self.reload()` (or `load_from_db()`) and then `self.check_permission(...)`, as
  `CitEmail.load_saved` does, or `frappe.get_doc(self.doctype, self.name).check_permission(...)`.
  A method the form calls without saving first, such as on refresh, loads the stored record into a
  separate document (`CitBudget.get_progress`), because Frappe sends `self` back to the form and a
  reloaded `self` would overwrite unsaved edits. `tests/test_doc_method_hygiene.py` fails on a write
  before such a check.
- A whitelisted function or document method that changes data takes `methods=["POST"]`. Frappe
  never checks the CSRF token on a GET, and the session cookie still travels with a GET that another
  site starts. `tests/test_http_method_hygiene.py` fails on one that takes GET; one that must take
  GET (a signed email link, a guest read API) goes in its `GET_BY_DESIGN` with the reason.
- A function that only reads takes `methods=["GET"]`, and every caller sends GET
  (`frappe.xcall(method, args, "GET")`, `frappe.call({type: "GET"})`). Under MCP a GET method runs
  with read permission and a rollback. A read that a script under `public/js` calls takes
  `["GET", "POST"]` for one release, because browsers keep that script for 12 hours. The same test
  fails on a function that takes every verb or GET and POST without a listed reason.
- The first docstring line of a whitelisted function ends with "Reads only.", "Changes data." or
  "Sends messages.", every parameter has a type hint, and a read has a return annotation. MCP
  discovery shows only that first line. `tests/test_agent_docs_hygiene.py` enforces it.
- A **has_permission hook sees the edited document.** A save checks write on the document after the
  caller's changes, and REST `PUT` returns the saved document. When a hook decides access from a
  field the caller can change (a category, a visibility), `validate` checks the stored document from
  `get_doc_before_save()` too. (`owner` and `creation` are set-once in Frappe.) User Permissions are
  no different: Frappe measures the `church` the caller sent, so
  `church_scope.refuse_changing_another_churches_record` refuses a save (from `ensure_church`), a
  cancel or an update after submit when the user cannot see the church stored on the record.
- A **row of a table** can be sent by itself (`/api/resource/Cit Position/<row>`, `frappe.client.save`).
  Frappe asks only for write on the record, and the record's `validate` then sees no change. A record
  can also be sent with the name of another record's row, and Frappe then moves that row, with no check
  of the record that loses it. `churchit/table_rows.py`, document events on every doctype, refuses both
  for the rows of each Churchit record, so a check in `validate` can count on seeing every change of a row.
- A **module-level function taking a name** is not checked at all. `frappe.get_doc`,
  `frappe.db.get_value` and `frappe.qb` check nothing. Add the check yourself, against the record
  the caller named:

```python
frappe.has_permission("Cit Event", doc=event, throw=True)  # before reading anything about it
frappe.get_doc("Cit Group", group).check_permission("read")  # when you need the document anyway
```

- A **name can be a filter.** Where Frappe takes a name or a key it also takes a dict or a list, and
  finds the first record that matches. A plain number finds each text that starts with it. The type
  hints of a whitelisted function refuse them, but not inside JSON text that the function reads itself,
  and a page has no type hints. So read a list of names with `list_actions.parse_names`, and each value
  of the request in a page with `cstr`, `cint` or `flt` (`tests/test_permission_hygiene.py` fails on a
  page that does not).

Do not reason from "this is keyed to one event, and an event belongs to one church". That says
the *data* cannot cross churches; it says nothing about whether this caller may see that event.
"Templates are shared on purpose" is the same trap: it justifies reading a template, not reading any
event whose name the caller supplies. So `apply_template` takes a source the reader cannot read
only when an Event Type names it as its template.

Watch for three things that switch the checks off:

- **A plain Link to a scoped doctype.** Frappe applies user permissions to `Cit Church`, not to `Cit Person`,
  so a `person` field is never measured against whose member it is. Check the linked record's church
  yourself, as `CitMemberTransfer.validate_both_churches_are_mine` does.
- **`ignore_user_permissions: 1`** on a Link exempts that field from the only check Frappe would make.
  It is right on `shared_by_church`, on tree parents, on the directory's `church` fields and on the
  `church` of a per-church settings row (see "Settings a church can differ on"), and suspicious
  anywhere else.
- **`ignore_permissions=True`** on a write reached from a whitelisted call. It skips the check that
  refuses the same edit made on the form.

## Adding a doctype

Frappe keeps one record of each name, so an ERPNext `Budget` would take over a Churchit `Budget`.
So the name of a new doctype is "Cit " and its English label, as in `Cit Person` and `Cit Budget`.
The desk shows the label, which comes from a translation. Add the row `Cit Budget,Budget` to
`churchit/translations/en.csv`, and in each `churchit/locale/*.po` give the msgid `Cit Budget` the
label in that language (see "Translations"). `test_doctype_labels` fails until both are there. Give
a report or other shipped record a name that no other Frappe app is likely to use.
`cit_setup/app_clashes.py` still refuses to install an app that ships a record of the same name, and
`test_app_clashes` checks ERPNext, Frappe HR and Frappe Learning when they are on the bench.

Every doctype that stores records must either carry a church or be declared global; the hygiene test
fails until one is true. Child tables and Singles are exempt automatically.

Scoped doctype: add this field near the top of the form, after the title field.

```json
{ "fieldname": "church", "fieldtype": "Link", "options": "Cit Church", "label": "Church",
  "hidden": 1, "in_standard_filter": 0 }
```

Leave it `hidden`, and keep it out of any hidden tab, section or column. `Cit Features` creates
site-local Property Setters that reveal it when multi-church is on, so single-church sites never see
it. These setters are deliberately not fixtures, so never export them. A setter reveals the field,
not the tab, section or column around it (`test_desk_ui_hygiene` checks this).
`church_scope.ensure_church` (a wildcard `validate` hook) fills the field on save and refuses the
save if it cannot.

Give it this `depends_on` as well, and the shareable form of it when the doctype can be shared:

```json
"depends_on": "eval:!(frappe.boot.churchit && frappe.boot.churchit.single_church)"
```

A user who can see one church never needs to pick it. Decide that in `depends_on`, which the form
layout resolves while it renders, and never by calling `frm.toggle_display` on `refresh`: that paints
the field first and then hides it, which reads as a flicker on every form load.

When the record hangs off another scoped record, derive it instead of defaulting it, so it cannot
drift: add `"fetch_from": "<link_field>.church"` and `"read_only": 1`. A sign-up takes its
event's church; a care request takes its person's.

Global doctype: add it to `GLOBAL_DOCTYPES` in the hygiene test with its reason. The existing
entries are lookup and type tables, shared reference data such as Bible Translation, records that
belong to a person rather than a church, the Church tree itself, and the virtual import targets. A
virtual doctype is not exempt, so a new import source goes in the import group.

### Records a church can share

Between the two lies a third bucket: a doctype in `SHAREABLE_DOCTYPES` (`churchit/church_scope.py`)
is scoped as usual, but each record may be handed to every church with a **Shared with all churches**
checkbox. Today that is the reusable content (question sets among it), the supplier directory, the
places and equipment that congregations share, the occasions they hold together (Event, Meeting
Minutes), and the two containers money runs through (Fund, Ministry).

**A container may be shared; money never is.** Every Collection, Expense, Online Donation and Fund
Transfer keeps the church that gave, spent or moved it, so per-church figures come from those rows at
read time. A money record never takes the empty church of a shared container
(`CitFundTransfer.set_church_when_the_source_is_shared`), and moves money only out of a fund of the
user's church or a shared one (`refuse_another_churches_parent` on `from_fund`). What a shared container holds is the joint
pot, and a stored total on it has to be the joint truth rather than one reader's share:
`CitFund.balance` is the joint balance, `CitMinistry.total_expenses` the combined spending,
`CitEvent.attendance_total` the one head count of one joint service. Say the consequence out loud
when you add a doctype here, because it is the owning church's decision to publish that figure:
sharing a fund publishes its balance and its ledger to every church.

**A record may not use another church's money.** A church-owned record that names a Fund or another
church-owned record, directly or through a global record such as Expense Type, calls
`church_scope.refuse_another_churches_record(doc, doctype, name)` in its own `validate`, as Expense,
Collection, Online Donation, Fund Transfer and Ministry Team Assignment do. The guard compares
churches rather than permissions, because the writes that most need it run with
`ignore_permissions`. The fix for the church that trips over it is to share the fund.

Call the guard from the controller's `validate`, as every caller does. `ensure_church` is a wildcard
`doc_events` hook, which Frappe runs after the controller and after the doctype's own hooks, so
`church` may still be empty in either place. The guard resolves the church itself, and any other
`validate` check that needs the church must do the same.

Listing a doctype only offers the checkbox, and `is_shared` defaults to 0, so nothing is shared
until someone ticks it. Belief is the exception: its box defaults to ticked, so a new Belief is
shared unless someone unticks it. Give a newly listed doctype a default of 0. Model sync gives every
existing row the column's default, and a ticked row is shared on its next save. Leave `is_shared`
out of `in_list_view` and `in_standard_filter`, because a single-church list would show an empty
column (`test_desk_ui_hygiene` checks this). On a multi-church site, Churchit Features reveals the
field and its filter, but not a list column.

A shared record stores the **empty string** in `church`, which Frappe's permission clause reads as
"every church", so the read side costs nothing. That holds while System Settings' Apply Strict User
Permissions is off, which is Frappe's default. Churchit does not check it: with it on, lists and
forms hide shared records from every user who holds a Church permission, but the `church_scope`
helpers still admit them. Three rules follow, and breaking any of them is how this gets confusing:

- **An empty church is the empty string, not NULL.** Frappe's permission clause reads both as
  shared, but `church == SHARED` only matches the empty string, so a NULL does not pass sharing on
  to records that derive their church. `multi_church.normalise_shared_church` settles this on the
  transition.
- **An empty church always means shared, never "not filled in yet".** `church` carries a
  `depends_on` so it vanishes when the box is ticked, and the desk prefills it on new documents
  (`church.prefill_church`). Keep both if you add a shareable doctype.
- **A shareable doctype keeps the church that shared it in `shared_by_church`**, revealed alongside
  the checkbox so a record shared by the main church does not look like one the branch shared
  itself. The form notes it and locks the checkbox, from `frappe.boot.churchit.churches`
  (`church.note_shared_by_another_church`). Unticking the box returns the record to that church
  rather than to whoever saved it. Without the field, the guard below skips the doctype.

**Only the church in `shared_by_church` may take a shared record away from the rest.** Unticking the
box and deleting the record are the same loss through different doors, so both go through
`only_the_sharing_church_may`. A shared record is writable by every church, so without the guard
any branch could pull a resource out of the whole organization. Administrator is nobody's church and
bypasses it. A user holding no Church permission does not, because holding none means unrestricted
*reading*, not ownership of what other churches shared. The guard steps aside for
`ignore_permissions` saves, so patches and jobs are unaffected. There is no per-recipient opt-out: a
branch that wants something gone asks the owner.

Sharing is not hierarchical: a branch may share upward and sideways, not only the main church
downward.

A record that derives its church with `fetch_from` inherits sharing. A booking of a shared room is
itself shared, so every church sees that the room is taken, with `shared_by_church` recording who
booked it. `church_scope.inherits_a_shared_church` keeps `ensure_church` from stamping its own
default over an inherited blank. When the source stops being shared, `restamp_dependents` stamps
those records back to its church.

A Room is named `ROOM-.####`, so code that shows a room to a person reads `room_name`.
`CitRoom.refuse_a_second_room_with_this_name` keeps `room_name` unique among the rooms one church
lists: its own and the shared ones. A shared room's name is compared with every room. A clash read
of a room or of equipment crosses churches on purpose (see "Room bookings").
`churchit/unique_names.refuse_a_second_with_this_name` gives Fund, Group, Sermon, Sermon Series,
Missionary, Ministry, Belief, Vendor, Pathway and Follow-up Workflow the same rule with a message that
names the field. It checks a new or changed name, church or sharing, so a stored duplicate still saves.
The name field of a doctype with a church is never `unique`: that index covers the whole site, so it
refuses one church a name that another uses, and tells it so (`test_unique_names` checks this).

A record's ID is unique on the whole site too. A doctype whose ID comes from its name (Vendor, Sermon
Series, Pathway, Follow-up Workflow, Belief, and a Sermon once its title changes) takes it from
`unique_names.get_record_name`: on a multi-church site the name and the abbreviation of the record's
church, or of the church that shares it, such as `Easter - BC`. The doctype shows its title in links,
so code that prints such a link reads the name field. A record named before multi-church keeps its ID,
so find a record by its name field, never by a literal ID. A workflow's Kanban Board is named by the
workflow's ID, because a board's name is unique on the whole site.

Two shapes that are neither, and how they are handled today:

- **Family** follows its primary contact's church (`CitFamily.follow_primary_contacts_church`),
  because a household can span branches. The directory therefore lists a family under every branch
  that has one of its members, rather than filtering on the family's own church. Frappe checks the
  family before it takes that church, so `CitFamily.refuse_another_churches_primary_contact` refuses a
  primary contact whose church the user cannot see, except on `ignore_permissions` saves.
- **Event Type** templates are shared configuration, so `template_event` carries
  `ignore_user_permissions`, and `apply_template` takes such a template even when the reader cannot
  read it (see "Whitelisted endpoints").

Budgets are the one aggregate anchored to a record's church rather than the reader's scope. A budget
counts its own church, and counts the churches beneath it only when **Include Branch Churches** is
ticked, which is how a main church budgets for the whole organisation without forcing that on every
budget it owns. That is also why Budget is not shareable: a shared budget would have no church to
anchor to and would show organisation-wide spending to everyone. On a multi-church site a budget's
name holds its church's abbreviation (`BUDGET MC 2026-01-01 to 2026-12-31`), so two churches can
budget the same dates. Frappe names a record before `ensure_church` runs on `validate`, so
`CitBudget.autoname` fills the church first in the same way. A budget made on a single-church
site keeps `BUDGET 2026-01-01 to 2026-12-31`, even when a user's default church fills its hidden
church field. A budget made before this naming keeps its old name, and a church can change its
abbreviation, so never read the church or the dates out of a budget name: use its fields.

## Adding a report, chart or number card

Reports run raw and bypass permissions entirely; `query_report.run` only checks the role-level
report permission.

- Server, and this is the one that matters: pass `filters` through to the query and wrap it in
  `scoped(query, Table, filters)`. Scope the table that owns `church`; for a child table, scope its
  parent. Forget this and the report shows every church's rows to everyone.
- Client: spread the shared filter into the report's own: `filters: [...church.report_filters(), ...]`.
  This is the picker, not the guard. A report without it is still scoped, because the server falls
  back to the reader's own churches; the reader simply cannot narrow to one branch.
- Church column: a scoped script report whose rows each belong to one church selects `church` and
  ends its columns with `get_church_columns(filters)` (`[*get_columns(), *get_church_columns(filters)]`).
  The column shows only on a multi-church site, with no church picked, to a reader who sees more
  than one church. A report whose rows add up across churches leaves it out.
- A number card over Prayer Request or Care Request is hidden from a user whose every read of that
  doctype is if_owner (`cit_summary/card_access.py`, has_permission and query hooks on Number Card).

`tests/test_reports_hygiene.py` checks both, by text in each report module, with separate messages so
you can tell a leak from a missing picker. It does not see a `frappe.get_doc` or a read in a helper
module. A report that takes a record name in its filters checks that record itself
(`frappe.has_permission(<doctype>, doc=name, throw=True)`), as Budget vs Actual does.

A script report that appends its own total row (`is_total_row`) sets Add Total Row to 0. Migrate
keeps a site's Add Total Row, Disabled and Prepared Report on a standard report (Frappe's
`import_file.ignore_values`), so a change to one of them reaches existing sites only through a patch.

Use the site's date: pass `frappe.utils.getdate()` (or `add_days` of it) as a value. CURDATE() reads
the database clock, which can be a day off the site's time zone, so `churchit/query.py` has no CurDate
(`test_reports_use_the_sites_date`). A week is `query.this_week()`, from the site's first day of the
week, as Weekly Metrics and the weekly charts count it.

Give a field that reports, cards or summaries filter a large table by `search_index` (Donation.person,
Collection.date, Expense.date, Event.start_date, Event Attendance.person, Event Check-In.person,
Group Member.person). Migrate adds the index. Read a value per row from one grouped query merged in
Python, not from a dependent subquery per row (YTD Giving by Person, Inactive Members, Visitor Log).

Charts and number cards of type **Document Type** go through `get_list` and apply the reader's
churches, except over `Cit Person` and `Cit Family`, which total every church while the directory is shared
(see "The one invariant"). Frappe counts a **Heatmap** chart with no permission check, so
`cit_summary/chart_access.py` reads it with `get_list` in its place. **Custom** sources and methods
are not scoped: scope them by hand, as `churchit/dashboard.py` and the Life Events chart source do.

A **Custom** chart or card method is whitelisted, so any signed-in user can call it, portal
members included. Start it with `frappe.has_permission(<doctype>, "report", throw=True)`: staff
roles hold the report right, and without a document Frappe does not count Church User's `if_owner`
one. On Prayer Request, Church Prayer Team passes this check too, so a card there also applies
Visibility (`cit_prayers/prayer_access.py`). Give a Custom chart a `document_type` as well.
Frappe shows a chart with neither roles nor a doctype to System Managers only.

A report, card or page that lists people to celebrate, contact or check in must leave out the
people who have died. `membership.living_people_filter(Person)` is the one rule: use it in
`frappe.qb`, or as an item of a `get_list` filters list. For a couple, apply it to the spouse too,
through a left join on `Cit Person` as `spouse`.

Attendance counts only the types in `cit_ministries/attendance.COUNTED_TYPES`, and only on a
Event whose start date is today or earlier. Take both from there, and a total from
`attendance.get_total`; `test_reports_hygiene` fails on a second copy of the types.

`CitEvent.attendance_total` is written only through `attendance.get_attendance_total`
(`CitEvent.before_save`, the daily `refresh_started_totals`, `set_headcount`): the larger of the
Event's `headcount` and the counted rows, and 0 until the Event starts.

Write a person's attendance row only through `attendance.record(person, event, status)`,
`attendance.record_many(event, {person: status})` and `attendance.remove(person, event, status)`.
They load the Event with `for_update` and save it whole, so two check-ins at once lose no row and a
stale desk save fails. `record` and `record_many` never lower a type (`STATUS_RANK`). `record_many`
writes a household or a group in one save. The save skips Frappe's link check of the rows
(`save_attendance`), so `record_many` checks the Person and the type that it writes. An Event save
refreshes the attendance summaries of only the people whose rows changed, and the serving summaries of
its team only when its date, church or sharing changes; a change of those fields refreshes everyone on
it. A `CitEvent.validate` check acts only when `has_value_changed` on its own field, or an attendance
save trips it.

Weekly Metrics rows are written only by `cit_summary/metrics.py`, by the daily
`record_recent_weeks` and the Church Manager backfill. Attendance, first-time visitors and giving are
counted again from dated records on each run; active members, people in groups and people serving
are the state on the day, so only the current week gets them. A shared Event counts once, for the
church in `shared_by_church`. Giving stays at permlevel 2, and the Giving by Week chart has the
roles Church Finance and Church Manager.

Recurring Events are made in `cit_ministries/recurrence.py`. Deleting an occurrence adds its
date to the template's Skip Dates (`CitEvent.on_trash`), so the daily job does not make it again.
A template (`auto_repeat` 1) is only a rule: saving it makes its first occurrence on its own date,
and its attendance rows are a roster that `apply_template` copies to each occurrence. Every reader
of attendance or dates (reports, number cards, metrics, calendar, feed, kiosk, Check-In Station,
portal) filters `auto_repeat = 0`. `attendance.refuse_a_template` and `CitEventCheckIn.validate`
refuse counted attendance on a template, and `CitEvent.before_save` keeps its `attendance_total`
at 0. A new reader filters `auto_repeat = 0` too.

A group meeting is an Event with `group` set, and the group's schedule is the `auto_repeat`
Event with that group. `group` is the only link from an Event to a Group: `CitEvent.validate`
refuses a new Group association row, a group of another church and a shared Event with a group. A
schedule takes no attendance rows, because `apply_template` copies them to each occurrence. A
leader's attendance goes through `attendance.record_many` (`group_meetings.record_group_attendance`),
which also sets `did_not_meet` and `attendance_recorded_on`. `CitGroup.meets` is display only:
`group_meetings.get_meets` writes it from the schedule on load and on save, so do not add schedule
fields to Group. Group attendance figures leave out `did_not_meet` meetings and schedules, and count
only `COUNTED_TYPES` on past meetings.

Birthdays and ages come from the Person fields, never from Life Event rows. `birth_month` and
`birth_day` are set from the Birth event even when its year is unknown (0 when there is no
birthday). `birth_date` needs a known year. `age` needs one too and, for someone who died, a known
death date. The age column stores 0 for an unknown age, so test `derived.has_known_age(Person)`, not
the age. For a window of days use `celebrations.get_birthday_rows`; for this week use
`query.month_day_this_week(Person.birth_month, Person.birth_day)`, since a week across the new year
needs (month, day) pairs rather than a range.

An anniversary's month and day always count, its year only when `anniversary_year_unknown` (No
Year) is off. `marriage_years` stores 0 for an unknown year, so test the check, not the years.
`anniversary` and its check are read-only copies of the Wedding life event of the current marriage
(`derived.get_current_wedding`: the row whose `spouse` is the person's spouse, else the last row
naming no one), set only while the marital status is Married, Widowed or blank. A value written to
`anniversary` (portal, card, import, API) moves onto that row (`weddings.record_typed_anniversary`),
and `CitPerson.link_spouse` copies the row to the spouse's (`weddings.share_with_spouse`). A new
marriage (a person who becomes Married, or links a different spouse) gets its own row without a date
(`weddings.start_wedding`), so an earlier marriage's row never becomes the new one, and a Widowed
person set back to Married with the spouse who died is refused (`weddings.refuse_marrying_a_late_spouse`). A deleted or anonymized
person's name goes from the Wedding rows that name them (`weddings.forget_spouse`). Birth, Death and
Wedding cannot be renamed or deleted (`cit_life_event_type.FILLS_IN_PERSON_FIELDS`). Change a marriage
date on the Wedding row, never on `anniversary` alone.

`next_birthday` and `next_anniversary` hold the next date on or after today
(`derived.get_next_occurrence`), and are empty for someone who died. Frappe's Days Before and Days
After match the whole date, year included, so a Notification on `birth_date`, a Life Event date or
`anniversary` never sends. Put a yearly Notification on these two fields, with Days Before, as
Birthday Greeting and Anniversary Greeting do. Code that writes a spouse's anniversary with
`frappe.db` also writes `next_anniversary`.

## Roles

Church User is the **portal member** role, with no desk access. Staff hold desk roles, bundled
into Role Profiles in `fixtures/role_profile.json`. A member who also holds one narrow desk role
(`member_access.NARROW_DESK_ROLES`: Church Check-In, Church Follow-up, Church Discipline or a payroll role)
is still a portal member (see the member paragraphs below):

| Role | Owns |
| --- | --- |
| Church Staff | Reads people, events, groups, ministries and the lookup types. Changes only records it created, except Task: it edits any task but adds none. The Church Staff, Church Office, Church Care Team and Church Treasurer profiles hold it. |
| Church People Editor | Person, Family, Group, Member Transfer, Event Sign-Up (and approves sign-ups), Form Response and Inactive Reason. Adds and edits Person Notes and Follow-up Cards, adds, edits and deletes Connection Cards (it adds one from a Connection Card Photo), adds Connection Card Photos and reads them again with AI, and records Communication Consent. Marks a Possible Duplicate Not a Duplicate, but cannot merge, because a merge deletes a Person. |
| Church Pastoral Care | Care, counseling, visitation, background checks, prayer, alms. Adds and edits Person Notes and Follow-up Cards, records Communication Consent, and reads the care figures on Person (permlevel 3). |
| Church Finance | Collections, online donations, the payments and refunds of sign-ups and form responses, expenses, funds and transfers, budgets, statements, vendors, and their types. Edits Alms Requests and reads the giving figures on Person (permlevel 2). |
| Church Check-In | The Check-In Station. Reads people, families and events. |
| Church Follow-up | The Follow-up Cards assigned to it (`followup.has_card_permission`), and reads the cards it was assigned before. Reads connection cards and follow-up workflows. |
| Church Discipline | Discipline Cases, as the only role with rights on them, and reads people to pick the person (see "Church discipline"). It comes in its own Church Discipline profile, because Frappe rebuilds the roles of a user who has a profile from their profiles on each save, so a role added by hand drops off. The Pastor, Elder and Deacon positions give the profile to their holders. Its home page is the Discipline Case list. |
| Church Payroll | Reads pay runs, pay slips, workers, employers and the Payroll Register, and changes none of them (see "Payroll"). It comes in its own profile, which the Pastor, Elder, Deacon, Secretary and Trustee positions give while payroll is on. |
| Church Payroll Editor | The same records, and it also changes them, runs payroll and exports the register. Its own profile comes from the Treasurer position. |
| Church Manager | Everything, including settings, except Discipline Cases and pay |

Church Prayer Team has no desk access and is in no profile. Give it on its own to a member or staff
user who prays for the requests: it reads Prayer Team and Whole Church requests.

Church AI User has no desk access, no DocPerms and is in no profile, so it gives a member nothing.
It gates one thing: who may sign in an AI app and use Frappe's MCP server (see "AI"). A System
Manager gives it on the User record, in addition to the person's other roles, to someone they trust
to send what they can read to an AI company. Church Manager and System Manager need no extra role.
Removing it closes MCP to the person at once, but an app already connected keeps its token for the
REST API: also delete the person's tokens in OAuth Bearer Token.

Church Check-In Kiosk has no desk access, no DocPerms and is in no profile. Give it alone to the
User of a self check-in kiosk, with exactly one Church User Permission (the kiosk refuses otherwise)
and Restrict IP. `cit_ministries/kiosk.py` reads past permissions for it and sends only the
names, photos and grades of one whole phone number's household, and the Events it may check in
to. `accounts.link_portal_user` adds no Person for a kiosk login.

A new doctype gives its rights to Church Manager and to the role that owns its area, and read to
Church Staff if staff look it up. Discipline Case and the pay records are the exceptions (see "Church
discipline" and "Payroll").
Church Check-In and Church Follow-up do not hold Church Staff, so give them read on what their forms
link to. `tests/test_role_hygiene.py` fails when a profile can fill in a form but cannot pick what
one of its Link fields points at. It also fails when a profile reads a list whose default `filters`
in `<doctype>_list.js` name a Link field whose target the profile cannot pick: the list checks the
filter value and shows "Insufficient Permission" each time it opens. Reports and workspaces carry
the same roles.

A portal member reaches their own records through `if_owner` DocPerms, and their own Person
through `cit_people/member_access.py`. That module also limits their Person edits to the
fields a member changes on My Details (`PERSONAL_DETAILS_EDITABLE`), and a prayer or alms recipient
to their own church. A member form
must not link to Person (see the web form bullet in "Frappe behaviours worth knowing");
`tests/test_portal_members.py` checks this.

`is_portal_member` is a Website User, or a user whose desk roles are all in `NARROW_DESK_ROLES`,
because a role profile makes a member a System User: the member validations
(`refuse_member_edits_beyond_personal_details` and the others) still hold for them. The Person and
Family validations step aside for an `ignore_permissions` save, the app's own, such as a visitor that
a check-in volunteer adds, so never save either that way with values a member sent. The Person, Family
and Group File permission hooks instead ask `is_member_only(doctype, user, ptype)`, true when only
Church User gives the user that right, so a narrow role keeps what its own DocPerm gives (Check-In and
Discipline read every Person). A question about the login itself, such as whose churches a link moves,
asks `frappe.permissions.is_system_user`. A new desk profile without Church Staff adds its role to
`NARROW_DESK_ROLES`; `test_role_hygiene` fails on one that does not.

Staff also record Pledges and Event Sign-Ups for a member, so Church User also reads both
without `if_owner`. `member_access.has_own_record_permission` and
`own_records_query_conditions` keep a user who reads them only through Church User to the records
that name their Person or that they made. A change still needs `if_owner`, and the member app
offers Change only on a record the member may write.

Rights on a Frappe doctype, such as Church Manager on Data Import or Role Profile, live in that
doctype's `cit_customizations/custom/<doctype>.json` under `custom_perms`. A Custom DocPerm
replaces the doctype's standard permissions, and migrate replaces every Custom DocPerm of that
doctype with the file's rows, so the file lists System Manager's rows too. Church Manager's Data
Import rights are `if_owner`: a Data Import has no church, and its file holds every row.

Address is the exception, because ERPNext adds its own Address rule (read for Accounts Manager) and
a file's rows would delete it. `custom/address.json` holds no rows. Instead
`after_install.let_church_roles_read_addresses` adds read for Church Manager,
Church Staff and Church People Editor with `frappe.permissions.add_permission`, as ERPNext does,
which keeps every other rule and any rule the site already has for the role. These roles read
every address, so the Map of Addresses and the addresses of people show. Frappe's own rule lets
other roles read only the addresses they added. An address has no church and is titled with the
household or person name, so the staff of every church read it, also when Keep People and
Families Private to Each Church is ticked (`cit_customizations/test_address_customization.py`).

## Notifications

`Notification` is overridden by `churchit/cit_communications/scoped_notification.py`. Recipients
resolved from a **role** are dropped when their church permission excludes the document's church,
covering email, the desk bell and SMS, for records your users create too.

Frappe gap: with no Email Account that can send, `frappe.sendmail` throws. A Notification has then
already added a "sent" email to the record's timeline, and it skips its bell entry. A Notification Log
that is made in the request leaves the message "Please setup default outgoing Email Account" for the
person who saved the record. `cit_communications/outgoing_email.py` closes both:
`EmailOnlyWithAnAccount` (extend_doctype_class on Notification) sends no email while no account can
send it, and `forget_no_account_message` (after_insert on Notification Log) removes only that one
message. Its tests fail when Frappe fixes the gap; then remove the module and its two hooks.

Recipients resolved from a document field are inherently fine. If you add a notification on a
doctype with no church field there is nothing to filter by, so every role recipient receives it.
Consent filters recipients too, on churchit's and Frappe's doctypes
(`scoped_notification.is_under_church_consent`), so another app's Notifications, such as an ERPNext
invoice, still reach church members (see "Church Emails, consent and bounces").

A shipped Notification with a `condition` sets `"condition_type": "Python"` in its JSON. Migrate
syncs it without field defaults, and Frappe ignores a condition whose type is empty
(`tests/test_notification_templates.py` checks this).

Production cannot enable a shipped Notification. Its form says how to duplicate it
(`public/js/notification.js`), and the list shows each Notification by its name
(`public/js/notification_list.js`). A Notification that must work there, or that a
church may change, is inserted once as a record that is not standard, from `after_install` and a
versioned patch, as `cit_room_booking.create_decided_notification` does for Room Booking Decided. To tell
staff that a record waits for them, assign it with `frappe.desk.form.assign_to`: the assignment
sends its own email, so add no second Notification.

New Prayer Request for the Prayer Team, Approved Prayer Request for the Prayer Team, New Private
Prayer Request (`cit_prayer_request.create_new_prayer_request_notifications`), New Alms Request
(`cit_alms_request.create_new_alms_request_notification`), Alms Request Approved
(`cit_alms_request.create_alms_request_approved_notification`, Value Change on `status` to Church
Finance, while the request has no expense), New Care Request
(`cit_care_request.create_new_care_request_notification`, to the care team only for a request that no
caregiver with a desk login gets, condition `not doc.caregiver_user`, because the assignment emails
that caregiver) and Task Due
(`cit_task.create_due_notification`) are inserted the same way. A patch that adds a new one to
existing sites inserts only that one (`create_new_prayer_request_notifications(names=...)`), so a
Notification a church deleted stays deleted. The Church Prayer Team recipient
row has the condition `doc.approved_for_list`. Approved Prayer Request for the Prayer Team (Value
Change on `approved_for_list`, not Private) tells the team when staff approve a request later.
Frappe does not run Value Change on insert, so a request approved at creation sends one email. A
Private request goes to Church Pastoral Care and Church Manager only, and its email leaves out the
request, the title and the requester. Escape free text with `| e` in a Notification body: Frappe's
Jinja does not escape, and guests write prayer requests.

The reminders Follow-up Card Overdue, Care Request Overdue and Visitation Follow-Up Due are Frappe
notification templates in `cit_people/doctype/cit_people_settings/reminders/`, inserted turned off
by `cit_people_settings.create_reminders` (Frappe's `create_notifications`). People Settings owns their
`enabled` and `days_in_advance` (`CitPeopleSettings.set_reminders`, with ignore_permissions), because a
Church Manager has no Notification rights: conditions and Jinja run code there. Donation receipts
are not a Notification: `CitCollection.on_submit` sends one email per donor with the Email Template
Donation Acknowledgment while Giving Settings `email_receipts` is on.

## Public website and portal

`get_church()` resolves which church a page is about: an explicit `?church=` (published churches
only), else the signed-in member's church, else the root. An unknown value falls back to the root
rather than raising, because the navbar and footer resolve it on every page including error pages.

A church's own identity comes before the site-wide Singles: `CitChurch.about` and `mission_statement`
drive the About Us page, and `church_contact_details()` prefers `CitChurch.phone`/`email` over
`Contact Us Settings`, which holds one number for the whole site. A printed letterhead takes the
church of the document being printed, through `get_letterhead_church(doc)`.

Scope page data with `selected_church_filters(...)`, a Jinja method, so a Web Page template, the
shipped ones and a church's own, is one call away from being scoped. Python that already knows the
church keeps passing it: `church_filters(selected_church_name(), ...)`.

Shipped Web Pages are records, so a site keeps whatever it was installed with; the hygiene test
cannot see into the database. Changing one of these templates means a patch that rewrites the
queries in place, rather than
replacing a page a church has edited.

A published Web Page is resolved ahead of a `www/` page on the same route (`DocumentPage` runs
before `TemplatePage`), so moving a page into `www/` means unpublishing the record it replaces.

`site_church.js` carries `?church=` onto the page's links, and Frappe's `can_cache` skips any
request with a query string, so a selected branch is never served from the shared page cache. A
cookie would be invisible to that cache; do not swap the parameter for one.

Frappe caches rendered pages by path alone, shared between guests and users, so
`cit_website.context.before_request` disables the cache for signed-in visitors in multi-church
mode and while a members-only Web Page exists, because the menu then differs per visitor. It skips
`/api/` requests, which read no page cache. It also skips the file routes in `pages.FILE_ROUTES`
(sw.js, manifest.json and the like), which are the same for every visitor or set `no_cache`
themselves; `update_website_context` and `MembersOnlyPage` skip them too. Do not remove that without
replacing it. `/manifest.json` uses the page cache unless multi-church is on (it then names the
visitor's church); `pwa.clear_manifest` (Church `on_update`) and the theme and color saves clear it.
Desk requests return early from `before_request` and `update_website_context`, because desk.html
renders none of the website context.

Some portal surfaces read past document permissions by design and apply the member's church by
hand: the community prayer request list (`get_community_filters`), the Join a public group picker
(`group_api.joinable_public_groups`), the member directory (`portal.directory`), the events the
member app offers for sign-up (`portal.events.get_open_event_rows`) and the recipient search
(`portal.care.search_recipients`). A new one must do the same.

The group leader surfaces read past permissions too, but gate on leadership, not on the church: a
portal leader holds no DocPerm on Group or Event. Groups I Lead (`portal.groups.get_leader_view`)
reads only the groups that `get_led_groups` returns; `group_meetings.get_group_meetings`,
`record_group_attendance`, `group_api.message_group` and `portal.groups.add_group_file` call
`group_leaders.require_leader(group)`, and `decide_join_request` calls it unless the user may write
the Group. `group_meetings.get_roster` is the one answer to who a leader sees and messages: the
group's living members. `/find-a-group` lists the selected church's open groups and shows only the
city and a pin rounded to 2 decimals from each group's schedule Event. It never reads `meets` or
the street. A member's own requests come from `joinable_public_groups` and their own groups from
`group_api.get_member_groups`, both called from the browser, so the public page reads no Group Join
Request and no Group Member row.

`/register` is the guest sign-up page (`no_cache = 1`). It lists the selected church's published
Events from today on with Allow Guest Sign-Ups that are inside their sign-up window
(`register.get_open_events`, `frappe.get_all` with `church_filters`), and every `/register`
endpoint asks it first. `register.sign_up` is a rate-limited guest POST with a honeypot; it takes no
person, status, price or amount from the browser. Other units extend the page only through
`get_attendee_rows`, `get_answer_rows`, `get_calendar_link`, `get_payment_link` and the includes in
`templates/includes/register/`, which add named inputs (a JSON value goes in a hidden input). The
household and the selections come from the guest GET `get_attendee_choices` after the page loads,
so the page HTML holds no name; `get_attendee_rows` rebuilds the household from the session and
refuses any other Person. The questions come from `get_questions`, and the page sends the answers as
one JSON object by attendee (`""` is the registrant, another key is an attendee's person or typed
name). The insert passes `set_child_names=False`, because Frappe renames every child row on insert
and the answers name their attendee rows.

A guest endpoint behind a public page declares no `church` parameter. `churchit.with_church`
(`site_church.js`) sends the page's `?church=` with the call, and the endpoint reads it through
`selected_church_name()`, which accepts only a published church. A signed link is the exception:
`newsletter.unsubscribe` takes `church`, and Frappe's `verify_request` checks the signature.

Calendar feeds are built in `churchit/ics.py`: `make_event`, `make_calendar` (folds every line) and
`calendar_response` (ETag and 304). Stamp each event with the `modified` of the records it shows,
never the time of the request, or the ETag changes on every GET. Do not add a second feed mechanism.

`/calendar` offers Subscribe (`webcal://`) and Download .ics links to
`churchit.ics.get_public_calendar?church=<selected church>` (`calendar.get_context`). The team
feed and the sign-up calendar file also pass the meeting link to `make_event`.

`/calendar`, its feed, the home page and the `/register` list leave out an Event with Link Only
(`is_link_only=0` beside `church_filters`). The guest GET `churchit.www.calendar.get_event` opens
one Event by name for a `?event=` link, a link-only one too, but only a published Event whose
church is published or blank. Event names are a counter, so Link Only hides nothing from a person
who guesses. `get_events` takes `include_branches`, which adds the published churches below the
selected one (`get_published_branches` reads the tree by `lft` and `rgt`: `get_descendants_of` with
`ignore_permissions` counts as a write in the HTTP method hygiene test, and without it a guest
cannot read the tree).

An event lists the rooms of its Approved bookings (`calendar.get_rooms`). In multi-church mode it
leaves out a booking whose church is set and is not the Event's church. An Event's
`meeting_url` must be https and hold no space or line break (`CitEvent.validate_meeting_url`),
because a URL field accepts `javascript:` and feeds write the link as it is. The page shows it only
when it starts with `https://`, and `make_event` writes it as the event `URL` only when it holds no
line break.

Every field a page shows carries a badge on its desk form, worked out by scanning the pages
themselves (`cit_website/published_fields.py`). A new www page,
published Web Page, Web Form or guest endpoint is picked up by itself, and so are the helpers, jinja methods
and included templates it calls, and a template it renders with `frappe.render_template` and a literal
`churchit/...` path (a path held in a variable is not followed). The scan finds a read by the doctype it names as a string, so pass
doctypes to `frappe.get_all` and similar calls as literals. A checkbox counts only in a Web Form, on
My Details and on the pages that `SHOWN_CHECKBOXES` names for it. A page reads most checkboxes, such as
Publish and Deceased, only to decide what it shows, and the scan cannot tell the two apart, so name a page
there when it starts to show a tick, or to show what a `share_` box publishes. A table counts when a page reads it on its form (`sermon.slides`), or
asks for `fields` of its rows in a call that names the form or whose child doctype only one form has
(`tables_read_in`). `TABLES_SHOWN` lists by hand each table that a page reads in another way, such as
through `self` or `frappe.qb`. An Event's schedule row shows the
title of whatever record it links to, so `schedule_item_entries` badges the title field of each
doctype that a schedule row names, as members-only. The member app's My Details page reads the Person
fields of `member_access.PERSONAL_DETAILS_EDITABLE` by names held in a variable, which the scan cannot
see, so `PERSONAL_DETAILS_SOURCE` badges them, as members-only. `PREFERENCES_SOURCE` does the same for the email and phone on Preferences, and `MEMORIZE_SOURCE` for `Cit Bible Memory Item.word_mistakes`. The scan reads the fields of a Web Form but not its Python, so `CONNECTION_CARD_SOURCE` badges the Adult Age in the label of the Connection Card form. The scan also counts an import path
such as `churchit.cit_people.membership` as a read of the field `membership`, so a badge can name
a field the page does not show. It takes in the whole of a module that a page or its helper imports, so a
function that only follows a private record, as `household.get_restricted_children` follows a Pickup
Restriction, imports the reader inside the function (`test_no_page_shows_a_pickup_restriction`).
`HOUSEHOLD_SOURCE` lists the roster on My Household by hand, as members-only. The desk draws a badge only on
a form's own fields, so a column of a table shows only in `get_published_fields`, which AI apps read.

The scan is cached in `frappe.cache` (`published_field_map(use_cache=True)`).
A Web Page or Web Form save or delete and every migrate clear it (`clear_published_field_cache`);
Event schedule entries are read on each call. The badges read `get_reachable_field_map`, which
applies the page switches on each call: a page that is off badges no field, nor does /locations while
multi-church is off. While the public website is off, a page that sends guests to the login page
(`pages.sends_guests_to_login`) counts as members-only.

Each source is public, members-only or for link holders (`PUBLIC`, `MEMBERS`, `LINK_HOLDERS`). A
web form with `login_required`, or a page that sends every guest to the login screen, is
members-only. A web form with only `key_required` is for whoever holds the emailed link. So a
portal-only field is not announced as public.

Two things defeat the scan: reading records with `frappe.qb` or `frappe.db.sql`, and giving a
doctype a web view, which renders from a template no source reads. A test fails on a web view, and
on `frappe.qb` or `frappe.db.sql` in a source's own code, but not in a helper it calls. Extend
`code_sources()` before adding either.

The scan counts any `record.fieldname` attribute in a page's code, so a page that reads a field
whose name is also a private field of a published doctype reads it with `.get()` (the sermon
presentation reads slide notes this way). It also counts every fieldname in quotes inside a read
call, a filter too. So a page that only looks records up by a private field builds the filter outside
the call, as `care.get_prayed_today` does.

The sermon presentation shows a Song row with no fields picked as the Song's own slides, then a
last slide with its copyright and CCLI numbers. A viewer without Song read sees only a
`public_domain` song (`get_public_slide`), and no title of any other song. A guest never gets a
`/private/` background image. The license number is the sermon's church's, or the viewer's church
(`default_church()`) when the sermon stores no church and for `?song=`, which needs Song read.

The scan does not follow a method of a Single or its `self.` reads. A page that shows a field
through such a method imports the class as the type of its document
(`settings: CitGivingSettings = frappe.get_cached_doc("Cit Giving Settings")`), and the method reads the
field as an attribute of a row (`wording.other_ways_to_give`), as `/give` does.

`/sermon/<name>` (`www/sermon.py`, through `website_route_rules`) shows one published Sermon to
anyone with the link, and 404 when the sermon's church is set and not published. It does not narrow
to the selected church, so a shared link opens from any branch page, and it has no staff preview.
Jinja has no autoescape there: escape every plain value with `| e`, and pass Text Editor HTML
through `sanitize_html(..., always_sanitize=True)`. The page shows no Sermon Presentation row,
because a presentation's notes are staff notes. A sermon with a Handout shows the handout in place
of its notes, so the bracketed answers stay off the page. Listener notes stay in the browser's
`localStorage`; add no field or method that sends them to the server.
`cit_study/media.py:get_embed_url` is the one list of players a page may put in an iframe; any
other link, or one that is not https, gets a plain link. A sermon is renamed to its title, so
`CitSermon.after_rename` adds a Website Route Redirect row in Website Settings from the old
`/sermon/<name>` to the new one, only while a Guest can open the sermon (`get_published_sermon`), so
a draft's new title never shows in a Location header. Under the same rule it retargets older rows
to the new name; a sermon a Guest cannot open leaves them on its last public name. It removes a row
whose source is the new name, so every old link takes one hop and none loops. It writes only the
redirect rows and clears the website cache; it does not save Website Settings. A
page whose route follows a record name uses the same Route Redirect rows; do not add a second
redirect store.

`/podcast.xml` (`www/podcast.py`) is the selected church's sermon podcast. It builds the XML with
`xml.etree.ElementTree`; never join record text into XML by hand. It lists a published Sermon when
its `audio_recording` File is public, else the newest Sermon Presentation row with a public
recording. `CitSermon.on_update` makes every recording public while the sermon is published and
private otherwise, and writes the sermon's own `audio_recording` again after a move, because Frappe
writes a moved grid row file's URL into the parent field of the same name. The `/sermons` head links
the feed (`context._add_podcast_link`), and `podcast.get_feed_url` adds `?church=` in multi-church
mode.

`/live` plays the selected church's `live_stream_url`, or its nearest parent's (`inherited_value`),
in an iframe when `get_embed_url` knows the link, and redirects (302) to any other link; no link
gives 404. It sets `frappe.local.no_cache` first, so Frappe never stores that 404. The calendar
sends `live_url` (`calendar.get_live_url`) for an Event with Streamed from 15 minutes before it
starts until it ends, only when its church has a stream link. Do not add a second streamed flag on
Event. `utils.validate_https_url` is the one check for a link that guests open
(`CitEvent.meeting_url`, `CitSermon.media_url`, `CitChurch.live_stream_url`).

`/bulletins` is members-only and lists the reader's own churches (`church_query_filters({})`), never
the `?church=` selection. `CitBulletin.has_website_permission` also requires `has_church_access`, so the
PDF and the digital bulletin at `/bulletins?name=<bulletin>` refuse another church's bulletin. The
digital bulletin includes the print template, so a new bulletin section shows on the portal too.
`/announcements` is public and shows only `announcements` from the selected church's 5 newest
published bulletins with `share_announcements`. Bulletin has `make_attachments_public`, so its uploads
and pasted images are public files that members see on the digital bulletin without file access;
`CitBulletin.validate_shared_announcements` refuses a link to a private file in shared announcements.

A Web Page with Members Only is served only to a signed-in active member (`is_directory_member`, the
member directory's rule) or a user who can edit Web Pages, dynamic routes included. A guest goes to the
login page and anyone else gets 403. The check is the `MembersOnlyPage` renderer in
`cit_website/pages.py`, which runs before Frappe's page cache. It matches an exact route in the
database, because Frappe finds a Web Page by route case and accent insensitively; never compare a
Web Page route in Python. `MembersOnlyWebPage` keeps such a page out of global search, and
`pages.get_list_data` (an override of `frappe.www.list.get_list_data`) keeps it out of the portal
list API for a non-member. `pages.get_hidden_pages` is the one list of pages whose links a visitor
must not see: switched-off pages, members-only pages the visitor cannot open, /locations while
multi-church is off (the page does not exist then), /group-leader for anyone who leads no group
(`group_leaders.get_led_groups`), and /give while it takes no gift online (`pages.is_online_giving_on`). The menu, footer, sidebar and `/sitemap.xml` filter on it at
render time. A link matches by lower case route, as a site path or a full URL to this site, and a
dynamic route matches from its fixed start (`members/<name>` hides `/members` and every link under
it). An accent variant is not matched; the gate is still the renderer. Ticking or clearing Members
Only clears the whole website cache
(`MembersOnlyWebPage.on_update`), because every cached page holds the menu. `/portal` is the member
app (see "Member portal"), so `/portal?doctype=Web Page` lists nothing. `www/portal.html` stays as the
template Frappe's list renderer draws another app's list route with (ERPNext's `/orders`, through
Frappe's own `portal.py`); do not add a churchit `portal.py`, and keep its `no_cache` front matter,
because those routes read the page cache under the `portal` key. A new way to read Web Pages without
permission checks must apply the same rule.

The Contact page posts to `cit_website.contact.send_message`, not Frappe's
`frappe.www.contact.send_message`: a rate-limited guest POST with a honeypot that takes the church
through `selected_church_name()`, stores a received Communication on the Church and mails the
branch's email, else Contact Us Settings `forward_to_email`, else the main church's email. On a
multi-church site the Locations dropdown sits beside the Home link (`context._add_locations_menu`), which also sets the body class `has-locations-menu`. The navbar shows its links from 1200px (`templates/includes/navbar/navbar.html` renders Frappe's navbar as `navbar-expand-xl`), and below that the menu button's list leaves out Home. website.css also takes Home off the bar below 1280px for a signed-in visitor with that body class. A navbar rule for the collapsed menu uses `max-width: 1199.98px`, not Bootstrap's lg breakpoint.

The website and the member app share one look, "Order of Service": `public/css/order_of_service.css`
(type, rules and motion), `public/css/website.css` (the website's pages, for every Website Theme) and
`public/css/fonts.css` (Newsreader, shipped in `public/css/fonts/newsreader`, and Frappe's Inter). Colors
come only from Espresso's tokens (`--surface-*`, `--ink-*`, `--outline-*`, the names frappe-ui shares) and
`--accent`. The Website Theme is the palette: its Background, Text and Primary Color are the paper, ink
and accent, and `cit_website/palette.py` works out every token from them, for the light and the dark
mode, at the lightness of the member app's own steps. `update_website_context` puts that `<style>` in the
head of each website page and of the member app page, with selectors that outrank the token blocks of
Espresso and frappe-ui. Code that a page runs asks for them through `pwa.ask_palette` and imports nothing
from `palette.py`, so a fault there costs the pages their colors and never closes the site; one Error Log an
hour names it. The Standard theme has no palette and keeps Frappe's colors. A page uses the
shared classes (`t-title`, `t-label`, `t-dateline`, `rule-double`, and the `ch-index`, `ch-row`,
`ch-date` and `ch-empty` of `website.css`) and Espresso's `es-button`, never a color of its own. No app
SCSS goes into a compiled theme: a compiled theme stays stale until someone saves it again.

Small drawings help a page to say one thing: nothing is here yet, this did not load, it worked. They are
the SVG files in `public/drawings`, which the website includes
(`{% include "churchit/public/drawings/bell.svg" %}`) and the member app shows with
`components/Drawing.vue`. A page shows at most one. A drawing is gray lines and one part in `--accent`, has
no color of its own, stays hidden from screen readers and has a `width`, because a visitor's browser can
keep an older stylesheet (`test_drawings`). `done.svg` is the green check of something that worked, alone
or in front of a line of text (`done-line`). A motion plays once and is over in about a second; only while
something loads may one repeat, and `prefers-reduced-motion` turns each off.

Each shipped palette is a user-owned Website Theme with three Color records
(`after_install.create_website_theme`, from `palette.PALETTES`). A test keeps every shipped palette
readable, and `test_the_churchit_palette_is_the_member_app_look` keeps the Churchit palette and
`frontend/src/style.css` in step. A changed Color of the website's theme clears the page cache
(`palette.clear_pages_on_color_change`). A church picks a theme in the picker under the Website Theme
field (`theme_palette.get_website_theme_palettes`). `?theme_preview=<theme>` shows a page in another
theme only to a user who may change Website Settings; the query string keeps it out of the page cache.
Migrate compiles only the theme in use, so a change to what every theme compiles reaches the other
themes only through a patch that saves each one.

The home page is a Page Builder Web Page built from the church's own Web Templates
(`cit_website/web_template`: Church Welcome, Events, Sermons, Announcements, Ministries, Next
Steps and Visit), standard records that migrate updates, so a new look reaches every site without a
patch. A church adds, moves, retitles or hides them as it does Frappe's own blocks, on any Web Page. A
block's template only lays out what its function in `cit_website/blocks.py` (a jinja method)
returns; each function reads the selected church's public records with `church_filters`, sets
`frappe.local.no_cache` because those records change without a save of the page, and checks
`get_hidden_pages` before it links to a page. `published_fields.page_builder_sources` scans a page built
from blocks, with the whole of `blocks.py` for one of the church's blocks. `templates/home.html` is the
last HTML home page. The home page keeps it, so the Content Type HTML shows it again.

Live updates on the website are hints, like the member app's. `cit_website/live.py` sends the event
`churchit_website` with only a doctype to Frappe's website room after the commit, from the `doc_events`
of the doctypes that pages show, when the record is on the website before or after the change
(`live.is_shown`). A save of an Event's attendance (`attendance.save_attendance`, one per check-in and
sign-up) sets `flags.attendance_only` and sends none. A part of a page that shows such records has an
`id` and `data-live="<Doctype>,<Doctype>"`: `public/js/website_live.js` reads the page again, with a
query string so that the page cache is not used, puts the visitor's `?church=` on its links
(`churchit.carry_church`) and swaps each part that changed, but not a part in use (a recording plays or
it holds the focus). A page drawn by a script calls `churchit.live.on(doctypes, read_again)`, as the
calendar does. Every visitor is in the website room, guests too, so a hint never names a record or holds
a field. A page with no live part never connects. `test_live` keeps the hooked doctypes and the ones
pages listen for the same.

A new shipped public page (a www page, a shipped Web Page or a web form) gets a `SHIPPED_PAGES`
entry in `cit_website/pages.py`, with its label and its owning `enable_*` field (None when no
module owns it). Every migrate adds its switch to Churchit Features (`sync_page_switches`). Do not add
home, portal, manifest.json, sw.js, offline, app-start (the `AppStartPage` renderer, where the
installed app opens), preferences or a Frappe route. A switched-off page
answers 404 from the `SwitchedOffPage` renderer, its web form refuses Frappe's web form APIs
(`SwitchedOffWebForm`), and its navbar, footer, portal and sitemap links go at render time
(`get_hidden_pages`). `SwitchedOffPage` reads the request path, not `frappe.local.path`, which only
Frappe's own resolver sets (Frappe Builder's does not). Never change the cached Website Settings
rows: build new lists. A template that links to another shipped page asks `get_switched_off_pages()`
first, as `sermons.html` and `home.html` do.

**Turn Off the Public Website** (`disable_public_website` in Churchit Features) is for a church that
has its own website. The `ClosedWebsitePage` renderer, before `SwitchedOffPage`, sends a guest from
`/` and from every shipped page, Web Page and web form to the login page with a 302, so no browser
keeps the redirect. `get_switched_off_pages` then adds `VISITOR_PAGES` and every published Web Page
that is not members-only, so those pages go for members too, and `get_hidden_pages` hides every
shipped page from a guest. A new shipped page that tells visitors about the church goes in
`VISITOR_PAGES`. A page that a key in an email opens for someone with no login goes in
`EMAILED_KEY_PAGES`. File routes, such as the podcast feed, stay open. A new site starts with the
box ticked (`after_install`), and the `before_tests` hook (`tests.helpers.open_public_website`)
clears it, so a test that serves a page to a guest needs no setup.

## Settings a church can differ on

Three Singles hold site-wide configuration. Each takes per-church overrides through one resolution
point, so no caller threads a church around:

| Single | Override | Resolved by |
| ------ | -------- | ----------- |
| Giving Settings | a `church` column on each `Cit Giving Gateway` row | `gateways_for(church)` |
| Giving Settings | `Cit Giving Wording` rows | `get_thank_you_message`, `get_statement_acknowledgment`, `get_other_ways_to_give` |
| Check-In Settings | `Cit Check In Printer` rows | `for_church(church)` |
| Bulletin Settings | `Cit Bulletin Sections` rows | `for_church(church)` |

Two rules the shapes differ on, and both are forced rather than chosen:

- **A blank field means "inherit" only where blank is not also a value.** A gateway row
  with no church serves every church, and a printer row's empty host falls back. A
  `Check` cannot do this, because unticked and unset are the same value, so a Bulletin
  Sections row replaces the whole set and its fields carry the Single's own defaults.
  `Cit Bulletin Settings.roles` is the one thing a row cannot override, since Frappe has no
  child table inside a child table. That list is only which job titles to print;
  `sections.position_holders` reads the people from the bulletin's own church, so a
  branch already prints its own pastor.
- **`for_church` never changes the Single.** `frappe.get_cached_doc` hands out one shared
  instance, so a church's row is applied to a copy. With no row for the church, it returns
  the Single itself, so treat the result as read-only.

Only someone who works across every church (`church_access.has_every_church`) changes the rest of
these Singles, and all of Churchit Features and People Settings. Each controller's `validate`
calls `church_access.refuse_changing_shared_settings(self, church_tables)` first. It lets a user add,
change or delete only the rows of a per-church table that name one of their churches. The `church`
Link of each per-church row has `ignore_user_permissions: 1`, because Frappe checks User Permissions
on every child-row link, so a row of another church would make the whole Single unreadable. The
guard and the form's `set_query` take the place of that check. A new per-church table needs all
three.

Lookups that every church shares (Member Status, Membership Type, Expense Type, Event Type and
the rest of `church_access.GLOBAL_LOOKUPS`) have no church field. On a multi-church site only a
`has_every_church` user adds, changes, renames or deletes one
(`church_access.refuse_changing_global_lookup`, a `"*"` doc_event on validate, on_trash and
before_rename that skips ignore_permissions saves, installs and patches). A new shared lookup
doctype goes in `GLOBAL_LOOKUPS`; `test_church_permissions` compares it with the scope hygiene list.
Note Category keeps its own narrower guard.

The gateway override matters most: without it, a gift given on a branch's page goes through the
merchant account the main church set up.

Only the gateways in `cit_giving_settings.SUPPORTED_GATEWAY_SETTINGS` (Stripe and PayPal) call back
`on_payment_authorized` with an Online Donation, so Giving Settings refuses any other and
`gateways_for` skips one stored before. `CitGivingSettings.get_gateway(church, payment_gateway)` gives
the row a payment uses: the one asked for when the church is offered it, else the church's default.

The payments app is optional (not in `required_apps`), and `payments.is_payments_on()` is its switch.
Without it `gateways_for` offers no row, so /give shows its unavailable notice, a sign-up is not
payable and `get_payment_url` refuses in `get_gateway` before it imports the app. Giving Settings
refuses Enable Online Giving without the app, and its form says why. Never import `payments` at
module level. A test that needs the app gets its gateway from `test_cit_giving_settings.make_gateway`,
which skips the test without the app, and a doctype test module whose doctype links Payment Gateway
sets `IGNORE_TEST_RECORD_DEPENDENCIES = ["Payment Gateway"]`. The Docker image ships the app, and
installs it only when `.env` lists it in `EXTRA_APPS`.

## Giving and the fund ledger

Write Fund ledger rows only with `cit_fund.add_transaction` and `cit_fund.remove_transactions`. They lock
the Fund row, insert or delete only their own Financial Transaction rows by name, and set `balance`
and `goal_progress` with `frappe.db.set_value`, so a gift adds no Version and a stale desk form fails
as modified. Never append to `CitFund.transactions` and save the Fund from code. A document that
touches two funds calls `add_transaction` in fund name order, so two writers cannot deadlock. Do
not take a locking read on Financial Transaction rows: its gap locks block writers on other Funds.
`CitFund.before_save` keeps the same sum, so a desk save corrects a drifted balance.

A message about a fund goes through `cit_fund.show_fund_change` (a short green alert) or
`cit_fund.warn_of_negative_balance` (an orange message, only when the balance is or would be below
zero), and an amount in a message goes through `cit_fund.format_amount`, which uses the site currency as
the desk's Currency fields do. Never write '$' or a raw float. The currency of a gift, a price or a
statement comes from `cit_giving_settings.get_currency()` (Giving Settings, then the site default, then
USD). A shipped number card or chart leaves `currency` empty, so it shows the site currency, and its
label names no currency sign. A gift that a guest gives goes
through `add_single_donation`, which sets `flags.hide_fund_messages` on its Collection, so the giver
never sees a fund name or a church's balance.

A payable record gets its checkout URL from `cit_finances/payments.get_payment_url`, which takes
only a gateway that `get_gateway` offers to the record's church. Its `on_payment_authorized(status)`
locks its row, records once when `payments.is_charge_confirmed` (the newest Completed Integration
Request has the amount and currency), and else calls `payments.notify_finance`, which alerts the
Church Finance users of the record's church. Churchit calls no vendor API and has no dispatch map.
An Online Donation compares `charged_amount`: the gift plus `fee_amount`, the fee the giver chose
to cover, which `start_donation` works out on the server from the gateway row
(`payments.get_fee_to_cover`). The covered fee is part of the gift everywhere: the Donation row,
`expected_total`, the receipt and the statement. Giving Settings refuses a fee percent of 100 or
more and a negative fee.

An Online Donation gets its `collection` only in `record_donation` (`refuse_a_changed_collection`).
When Finance sets or clears `person` on a recorded gift, `on_update` copies it to the Collection's
Donation row with the person's primary email, comments on the Collection and refreshes both
people's summaries after commit. Cancelling a Collection is the refund: `CitCollection.on_cancel` sets
each of its Paid Online Donations to Refunded before it removes the ledger rows, and
`record_charge` skips a Paid or Refunded gift, so a late callback records nothing. A partial
refund is a negative Donation row in a new Collection.

Event Sign-Up and Form Response are payable records too. Their payments go to `payment_church`:
the Event's or Question Set's church, or `shared_by_church` when it is shared. Its fund must be
that church's or a shared one (`church_scope.refuse_another_churches_fund`; do not use
`refuse_another_churches_record`, which reads a shared record's empty church as the editor's). A
registration fee or form payment is one Donation row with no person through
`cit_collection.add_single_donation`, which `CitOnlineDonation.record_donation` uses too, so it is on no
Giving Statement. A sign-up's Pay now link is the signed GET `register.pay`; a form's is the POST
`cit_form_response.pay`. A charge on a record already paid records nothing and alerts Finance. A sign-up
payment that arrives after its hold ended confirms only while seats are free, else it is Refund Due.
A paid sign-up that is cancelled or declined is Refund Due and alerts Finance, and only a
`PAYMENT_RECORDERS` user deletes a paid sign-up. A guest of a shared Event or Question Set is
matched and added as a Person at its `payment_church`.
Refunds are made at the processor; then Finance cancels the Collection or adds a negative row and
calls `record_refund`. `alert_unrecorded_gifts` also reports sign-ups and form responses that a
gateway charged and that are still unpaid.

Giving statements are tax receipts. `get_donations` and `get_givers` count only funds with
`is_tax_deductible`; a shared Fund has one flag for every church. A Payment Type with `is_non_cash`
marks donated property: `CitCollection.validate` refuses such a row with an amount or with no
`description`, so the ledger, the totals and every report stay cash only, and the statement prints
the description in place of an amount. Never add an estimated value. `emailed_on` is the only record
that a statement went: a rebuild that changes any line clears it, and a send that the queue drops (a
global unsubscribe) does not set it. `send_statement_emails` runs on the long queue, locks each
statement, sends to the person's primary email at that time and commits after each one.

Pledge Campaign owns its fund, dates and goal and is never shared; a Pledge takes its church from
its campaign. Pledge Progress counts only the Donation rows of the campaign church's submitted
Collections to the campaign fund, to the end of the last day. Never derive it from `CitFund.balance`
or `CitFund.goal_progress`, which an Expense changes. In the member app every login pledges only for
its own Person (`CitPledge.take_members_own_pledge`).

GL Account Mapping maps a Fund, Payment Type, Expense Type or Church to an account, once for each
church and record. The GL Journal takes each line's mapping from the source document's church,
refuses a document whose debits and credits differ, lists every missing mapping in one message,
and names a source document by its doctype and name only. Do not add a title or a person to the
memo: an Expense title can hold a person's name.

A Collection's title is its Event's name and its day, such as 'Sunday Worship, Tuesday, October
20, 2026' (`cit_collection.get_title`, set in `before_save`). A stored title that holds a day writes it
with `churchit.utils.get_dated_title` (`LONG_DATE_FORMAT`), here and in the Event, Bulletin and
Prayer titles, so it reads the same after a church changes its date format. A title takes the new
form when its record is saved next; no patch rewrites stored titles. Weekly Metrics keeps an ISO
day. An Online
Donation's title is `donor_name`: Remove Personal Data rewrites it and removes the Version rows of
the gift. A Fund Transfer is titled with the names of its funds,
'General to Building' (`cit_fund_transfer.get_title`), and an Alms Request with its recipient's name
(`cit_alms_request.get_recipient_name`), a stored copy that Remove Personal Data writes Anonymized over
like any copy of a full name. The Expense that Create Expense makes is titled with the request's
ID, such as 'Alms Request ALMS-0002' (`cit_alms_request.get_expense_title`), because no Expense links to
the recipient, so Remove Personal Data could not find a name there.

## Integrations

A connector to another system uses Frappe's doctypes, hooks and APIs as they are designed, and stays
small. Do not build one that depends on another app's internals, calls an unstable vendor API
directly, or handles its own protocol or payment payloads: it breaks when the other side changes.

- **Use Frappe's settings doctype first:** SMS Settings, Payment Gateway, Email Account, OAuth
  Client, Geolocation Settings or Webhook. Sending a record to another system is a Webhook, not code.
- **A service with no Frappe home keeps its settings on a Single in the module that owns its data**:
  fields on that module's settings Single (People Settings holds the address lookup), or one
  `<Name> Settings` Single when the module has none. Keep secrets in Password fields.
- **Give each connector one switch, `is_<name>_on()`**, like `geocoding.is_address_lookup_on()`, and
  ask it before each call. Add no connector registry and no Churchit Features check. (A payroll pack is no
  connector: `churchit_payroll_packs` names one class for each country, see "Payroll".)
- **An inbound endpoint refuses while the switch is off**, compares its secret with
  `hmac.compare_digest`, and sets a `rate_limit`. Follow "Whitelisted endpoints" for everything else.
- **An outbound call runs on the long queue, from the server**, never from the browser, and is safe
  to run again.

Web Push is a planned exception (Fit 3, High upkeep): it follows the Web Push protocol and the
browsers' push services, so keep it small. `cit_communications/push.py` owns it. `subscribe` and
`unsubscribe` (POST, signed-in users) keep one Push Subscription per browser endpoint, and accept
only an endpoint of a push service in `PUSH_SERVICES`, because the server posts to it; a new
browser push service needs a line there. `subscribe` has a rate limit, and a user keeps at most
`MAX_BROWSERS` subscriptions (a new browser replaces the one used longest ago). A deleted or disabled
User loses its subscriptions (`delete_user_subscriptions`, User on_update and on_trash).
`send_push(user, title, body, url)` queues one `deliver` job per subscription on the short queue
after the commit, with a ttl of one day; `deliver` deletes a subscription on HTTP 404 or 410 and
logs any other refusal or a timeout once, with a short message only: the locals of a traceback hold
the endpoint, its keys and the signed header. pywebpush (2.5 or later, for
`WebPushException.status_code`) does the VAPID signing and the encryption, so write no crypto code.
The private key stays on the server: read it only with `get_password` in the job, and give a page
only `get_public_key()`. A user reads and deletes only
their own subscriptions (`has_subscription_permission`, `subscription_query_conditions`); System
Manager reads all. A notification's url is a path or a URL of this site, and the service worker
opens only a same-origin url. Ask `push.is_push_on()` before you offer or send push. A browser that
changes its push service, iOS rules (Home Screen apps only, iOS 16.4 or later) and pywebpush or
py_vapid upgrades can break it.

Staff chat is Raven, which a System Manager installs beside Churchit (Manual: Communications, Staff
Chat). Churchit's only Raven code is the Staff Chat link to `/raven` in the Communications sidebar:
`cit_communications.staff_chat.extend_bootinfo` drops it when the Apps screen does not offer Raven
to the user (not installed, or Raven's own permission check refuses). Do not add a Raven hook or
Document Notification to a Churchit doctype. Raven does not follow church scoping, so the manual
gives Raven access by hand.

Connections with the other IBTools apps follow `contracts/README.md` in the IBTools repository `ibit`.
This app gives: people, palette. It asks for: nothing. The pages Connection Cards and Connected Sites in
the manual say what moves.

Other IBTools apps on the site, such as Evangelizeit, find Churchit only through `ibt_*` hooks in
`hooks.py`, and Churchit never checks one of them by its app name. Churchit declares two:
`ibt_people_provider` names `cit_people/people_provider.py`, through which another app hands over
a person who asked the church to contact them (a Connection Card that keeps the app's `reference`)
and asks about its members, and `ibt_palette_style` names `cit_website.palette.get_palette_style`.
Only server code calls the provider, so nothing in it is whitelisted. Other repositories depend on its
names, arguments and answers. A change that an older app cannot follow gets a new function name beside
the old one. `cit_people/test_people_provider.py` runs the check file `tests/people_contract.py` on the
provider. That file is a copy from `ibit`, so change it there and never here. The member app finds the
other apps a member may open on Frappe's Apps screen (`add_to_apps_screen`, through
`portal.nav.get_other_apps`), never by name.

The other app, on this site or on another website, shows a guest only the churches whose `is_public` is
true (`publish`). The provider's `get_contact_line` is for a public page too, so it answers for no other
church, and never with the line of another one. `get_leader_churches` goes by the roles that read
Connection Cards and the login's Church permissions. A card that Frappe shared with a login, as each
assignment does, makes nobody a leader.

An IBTools app on another website, such as Evangelizeit on a hosted site, connects through
`cit_people/connected_sites.py` (Manual: People, Connected Sites). The app's server registers with
the guest call `ibt_people.register_site`. That makes a public OAuth Client with the scopes
`ibt.member` and `ibt.church`, and a `Cit Connected Site` with a site key in a Password field, which
only that answer gives out. Any app can register, under a name that it gives itself, so the approver
decides by its address: show `site_host` wherever you show `app_title`. `is_app_name` refuses a name that
could look like an address. The app signs every later call with the key (HMAC-SHA256 over the time, a
nonce, the method, the path, the query and the body hash). Redis takes each nonce once, so calls are
refused while it is down. The calls are the `ibt_people.*` names in `override_whitelisted_methods`. A
member links their account on Frappe's own Allow screen, and the app then exchanges the code with
PKCE and calls `ibt_people.connect` once with the token, which first revokes every Active token of
that app and member. Without a `member_key` it links nobody: such an app asks only the church office. The
signature test vector in `cit_people/test_connected_sites.py` is shared with the other repository, so keep
it passing.

The checks of a call are in `cit_people/connected_site_access.py`. Two of its hooks run at every
request, so it imports nothing but Frappe: a fault in the people provider must not close the whole site.
Three OAuth rules there keep such a token from doing anything but `connect`:

- Only `register_site` makes a client with an `ibt.` scope. `check_oauth_client` also refuses `<` and
  `>` in any app name or scope, because members read both on the Allow screen.
- An `ibt.` token comes only from the code exchange of a registration, never from a refresh
  (`refuse_other_ibt_tokens`).
- An `ibt.` token can only POST `ibt_people.connect`, with no `cmd` (`limit_connected_site_tokens`).

Only an approver (`cit_ai_settings.can_loosen()`) changes a registration, also through REST, and its
key never changes. A sign-in approves nothing when Frappe can skip the Allow screen (Skip
Authorization in OAuth Settings, or on the client), so the site waits for an approver. When the
switch is off, registration, sign-in, cards and facts are refused, but withdrawals, status checks,
unlinks and disconnects still go through, so a friend's withdrawal always reaches the church.
Evangelizeit refuses a long title or contact line, or one with `<` or `>`, so send them through
`clean_text`. `refuse_framing_of_sign_in` stops other sites from framing Frappe's OAuth pages.
`tell_approvers` sends the notices, and the daily `remove_unused_registrations` removes
registrations that nobody signed in to and sign-ins that no app finished.

## The switch

`Cit Features.enable_multi_church` is off by default and a single-church site must notice nothing.
Each off-to-on change stamps the root church on every scoped record that has no church and is not
shared. It gives each enabled user without a Church permission, except Administrator and Guest, a
root permission with branches hidden. The switch turns off only while no branch exists, so keep both
steps safe to repeat. Migrate never runs them, so a permission an administrator deleted stays
deleted.

A user with no Church permission sees every church, so a login made **after** the switch is scoped
too, by `church_access.scope_new_user` on User `after_insert`. It takes the church the request is
about: the branch whose page took a sign-up, or the church of whoever adds the user in the desk.
Linking a Person repoints a portal login's permission afterwards, so this is only the starting
point. A staff login that a user links by hand keeps its churches (`CitPerson.sync_church_permission`);
the Person form names the login's church under Portal User (`CitPerson.login_church_note`) and warns on
the save that links it. `church_access.limit_login_to_church` moves the login, for someone across
every church or a System Manager. A later change of the person's church and the app's own links
(`ignore_permissions`) still move them.

## AI

An AI app that connects over Frappe's MCP server runs as its user, with that user's permissions. It opens no permission hole; it only lets the user act faster. So churchit does not guard doctypes, fields or Frappe methods against AI apps. It controls whether AI is on, who may connect an app, and it warns where people decide.

- **The switch:** AI is off until a Church Manager or System Manager turns on `Cit AI Settings.enabled`. Call `switch.is_ai_on()` before you offer or run an AI feature, and `switch.require_ai(feature)` in an endpoint. While AI is off, `enable_mcp` is cleared (after install, after every migrate and when AI is turned off) and `refuse_mcp_while_ai_off` refuses to set it. Churchit never sets `enable_mcp` to 1. Read the switch with a default of off, because a hook can run before migrate adds the field. On a multi-church site only a Church Manager with no Church restriction (or a System Manager) turns AI on.
- **Who may connect an app:** Frappe lets a user sign in an OAuth app only when the user holds one of the app's Allowed Roles, and gives an app with none "Desk User", which every desk user holds. Dynamic client registration, which every MCP client uses, saves an app with none. `switch.limit_new_app_to_ai_roles` (doc_events OAuth Client before_insert) gives such an app `switch.AI_ROLES`: Church Manager, System Manager and Church AI User. An app made with roles keeps them, and churchit does not change existing apps: the exposure panel lists each app that every desk user may still sign in. The app of a connected site is no AI app: it has the `ibt.` scopes, which only it may have, and the Allowed Role "All", because `ibt_people.connect` decides who may connect it and says why not (see "Integrations"). So the panel leaves it out. Frappe's MCP server itself takes every desk user, by session, API key or any app's token, so `switch.refuse_mcp_to_other_users` (`auth_hooks`) refuses `/api/v2/mcp` to a signed-in user without one of `AI_ROLES`, at every request. A token outlives a removed role (Frappe checks Allowed Roles only at sign-in, not at refresh) and still reaches the REST API. Only a System Manager creates API keys (Frappe's `generate_keys`), and a key gives its owner's access.
- **Warnings:** the Church AI Settings form, its acknowledgment, the exposure panel (`exposure.get_exposure`), the notice of a new connection, Manual: Foundations "AI and your church's data", the How We Use AI page, the README and `skills/churchit/` say what an AI app can see and do, that a hosted model sends what it reads to its company, and that text guests and members write can hold instructions for the AI. Change them together. On Church AI Settings, each warning is a collapsible Section Break titled "Warning: ..." with a one-line description and one HTML field `<name>_html` that `cit_ai_settings.js` (`get_warnings`) fills. A new one goes in `ROUTINE_COLLAPSED`, and `test_cit_ai_settings.TestWarningSections` checks its title, description and script. A section only for Flow gets `depends_on` on `frappe.boot.churchit.ai.flow` and goes in `FLOW_SECTIONS` of that test. A Flow sentence in another section goes in `only_with_flow`. Only the yellow summary in `intro_html` stays open.
- **Churchit's own AI features draft, a person saves:** a churchit AI feature returns a draft, a label says that AI wrote it, and a person saves it in the desk. This is a rule for churchit's code, not a guard around Frappe.
- **Reading:** read through `frappe.get_list` or `get_doc` plus `check_permission`, as the user. In AI code do not use `frappe.get_all`, `frappe.db.count`, `frappe.db.sql` or `frappe.qb`. Drop a masked key. Never send it as null or 0.
- **Untrusted text:** text that guests and members write is data. Never put it in an instruction, and never let it choose a method or a recipient.
- **Drafts:** `ai/drafts.py`. `propose(doctype, values, name=None)` (POST, rate limit 30 an hour per user) and `make_draft(..., source=None)` (for churchit's own features and Flow tools, with the label source) call `require_ai`, check the desk user and create (or write on the named record), keep only the fields the caller could set in the form, in form order, and list every other key in `dropped`: unknown keys, display, `read_only`, hidden and virtual fields, a permlevel without write, non-scalar values, Table fields of a missing child doctype and `SENDING_FIELDS`. `SENDING_FIELDS` holds the fields whose save sends (Church Email `status` and `send_after`, Ministry Team Assignment `status`, Follow-up Workflow `is_active`), found by reading each controller: add one with each new sending field. `QUIET_VALUES` names the value of a sending field that sends nothing, which a draft keeps (Follow-up Workflow `is_active` 0, because Active defaults to on). A save that sends with no field to drop, such as a new Event Sign-Up (its confirmation), is told in the manual. A submitted record takes only `allow_on_submit` fields, a cancelled one is refused, and a Single is an edit of its one record. A table row adds a row, or changes the row whose `name` it holds, and a draft never removes one. The draft lives in `frappe.cache` for 3600 s under `churchit:ai_draft:<user>:<token>`, outside Frappe's `user:` prefix because a sign-in clears that prefix; `persistent_cache_keys` in `hooks.py` keeps it through a full `clear_cache` (a migrate, a Churchit Features save). Nothing reaches the database. `get_draft(token)` (GET) gives it to its user only, with `stale` when `modified` changed since. `label_saved(doctype, name, token)` (POST) adds the Info Comment "Drafted with AI help (<source>)." once after the first save, and forgets the token; a forged or another user's token adds nothing, and a doctype with no timeline (`hide_toolbar`) gets none. The desk drops the query string on `/new`, so `public/js/ai_drafts.js` takes `ai_draft` when the script loads and on `frappe.router` change, then removes it from the URL. Never rename `get_draft` or `label_saved`: `app_include_js` is cached for 12 hours.
- **Agent guide:** `ai/guide.py` `get_agent_guide(topic=None)` (GET) gives `skills/churchit/SKILL.md`, or `reference/<stem>.md` for the stem of an existing file, read with `frappe.get_app_source_path`. MCP's `search_methods("church rules")` finds it first by its first docstring line: keep that line, and keep other whitelisted methods from sorting before it with both words (`test_guide` checks it). System Settings Agent Instructions belong to the site admin: `add_guide_pointer()` (POST, System Manager) is the only writer. It appends `POINTER` once, when the text does not name `get_agent_guide`, through `get_single("System Settings").save()`. No install, migrate or patch writes the field (`test_guide.TestNoUpdateWritesAgentInstructions`). The AI Access panel line `exposure.get_guide_pointer_line` shows the button to a System Manager while AI is on and the sentence is missing.
- **Office reads:** `cit_people/ai.py`, `cit_ministries/ai.py` and `cit_summary/ai.py` hold the reads for AI apps and the Church Office agent. Each is GET, calls `require_ai` first, refuses a Website User (`frappe.only_for(SYSTEM_USER_ROLE, message=True)`), narrows a list or count of people to the reader's churches (`in_readers_churches`, `dashboard.count_people`), runs a report through `frappe.desk.query_report.run` (`get_report_rows`, so the report roles, the `report` permission on its doctype, the Link filter checks and User Permissions apply as in the desk) and gives a page of 50 with the total (`get_page`). A read gives what the reader could read in the desk and refuses nothing by doctype or age: a record goes through `apply_fieldlevel_read_permissions` and drops masked keys, rows through `get_list`. `validate_person_filters` is the one check of a smart-list filter (Person and its child tables, 10 filters, 20 columns, Frappe's own `get_filter`); `get_filter_items` drops the fifth element that lists saved by an older Frappe keep on each filter. The People report view keeps a standard filter (Membership Status) from the user's last visit beside the link's filters, so `explanation` tells the person to remove it. A read that sends the details of a record writes one Access Log row with method "AI: <feature>" and the record as reference (`make_access_log`; the briefings use "AI: Person briefing" and "AI: Group briefing"). Use that convention for every later AI feature. `cit_people/ai.py` is about 640 lines: the briefings stay there because `test_ai_hygiene` scans only `churchit/ai/*.py` and `churchit/<module>/ai.py`.
- **Church Office:** `churchit.ai.flow.agents()` (`flow_agents`) declares churchit/Church Office, churchit/Writer and churchit/Private Work, none while no enabled chat Flow Model exists. Church Office reads and drafts. Its tools are the `@tool` wrappers in `flow.py` (`OFFICE_TOOLS`) over the AI reads and `drafts.make_draft` (with the chat's Flow Model as the source), plus Flow's `find_doctypes`, `describe`, `read_records`, `run_report` and `read_screen`. It never gets a write, web, memory or `execute` tool, and none of its tools asks for approval, because none changes data. The `propose` tool calls `make_draft`, so the limit of 30 drafts an hour on `propose` does not apply in Flow. A wrapper only calls the module function, which checks `require_ai`, the desk user and the permissions, and takes its description from that function's docstring: a docstring change reaches Flow at the next agent sync. A new AI read that the agent should use gets a wrapper in `OFFICE_TOOLS` with the same parameters. Writer and Private Work have no tools, and churchit's own AI actions use them (see "AI actions in the desk"). Flow writes the agents after each migrate. Churchit also syncs them when an enabled chat Flow Model is saved (`flow_models.sync_agents_on_model`), in a job when AI is turned on (`flow_models.queue_agent_sync`) and when the manual sync makes its knowledge base. Flow keeps an agent's Model and the Roles that a System Manager sets. The desk boot asks `flow_models.is_flow_ready()`, which reads the Flow Model and Flow Agent tables by the names in `flow_models` (`OFFICE`, `WRITER`, `PRIVATE_WORK`) and loads no Flow code, so a Flow API move cannot stop the desk from booting (`test_switch.test_boot_loads_no_flow_code`). Flow lets the owner share a chat with a person (`share_session`) or open it to every Flow User (`set_general_access`), and each of them then reads the tool results, briefings included, that the owner's permissions gave: the Foundations manual, the People manual and the AI Access panel tell people not to share a chat that holds a briefing.
- **Manual knowledge:** `manual_knowledge.queue_sync` (`after_migrate`, and Church AI Settings `on_update` when AI turns on) queues `churchit.ai.flow.sync_manual_knowledge` only with AI on, Flow and an enabled embedding model in Flow Knowledge Settings. The job (long queue, deduplicated) runs as Administrator and keeps the "Churchit Manual" Flow Knowledge Base equal to the Markdown in `manual/` (Getting Started included), one Text source per page, matched by title: an unchanged page adds nothing, and a changed or gone one loses its source. Each README is its manual's own section. The title names the manual and the page, so a page title must be unique within its manual (`test_manual_hygiene`). `to_text` escapes `<` and `>`, because Frappe's XSS filter strips tag-like text from the source content and the sync compares the saved text. Setting the embedding model while AI is on queues nothing: the manuals arrive at the next migrate. The job reads the Markdown through `churchit/manual_sources.py`, which also builds the Manual workspaces.
- **AI actions in the desk:** `ai/runner.py` is the one way churchit's own AI actions run a model: Flow's run API, as the caller, with the answer sent to the caller's browser. An action is a POST endpoint that checks the caller and the records it reads, builds a prompt and calls `runner.start(feature, prompt, *, sends=(), reference_doctype=None, reference_name=None, check=None, deliver=None, attachments=())`, which returns `{"token"}`. `start` calls `require_ai`, refuses a non-desk user, needs `has_flow()` and `flow_models.is_flow_ready()`, picks the agent (Private Work when `sends` holds a doctype of `get_private_doctypes()`, else Writer), calls `check_label`, starts a chat titled with the feature (`FlowAgent.new_session(title=_(feature))`) and runs the prompt in it with `session.chat(prompt, ..., on_complete="churchit.ai.runner.complete")` as the caller. `attachments` (File names that the caller reads) go to `session.chat` only when given: Flow checks that the caller reads each File and sends an image to a model that sees images, so the runner stages and copies nothing. The title matters: Flow titles an untitled chat from its first message with the Helper Model of Flow Settings, whose label `check_label` does not read. Writer and Private Work have no tools, so Flow's tool review, which also uses the Helper Model, never runs. It keeps `{token, feature, user, check}` in `frappe.cache` under `churchit:ai_run:<Flow Run name>` for 3600 s, outside Frappe's `user:` prefix; `persistent_cache_keys` in `hooks.py` keeps that prefix through a full `clear_cache`, or a migrate would lose the caller of a running action. Flow calls `complete(run)` as the session owner when the run ends. `complete` publishes nothing when the key is gone (a run that churchit did not start, or one already completed), when the user is not the caller or when AI is off. Otherwise it reads the output as JSON (`parse_answer` drops `<think>` and takes a fenced block), calls `check` and publishes `{token, result}` or `{token, error}` with `frappe.publish_realtime("churchit_ai_result", ..., user=caller, after_commit=True)`. It also keeps that message for 600 s under `churchit:ai_run:answer:<token>`, and `get_answer(token)` (GET) gives it to the caller only while AI is on, because a realtime message sent while the browser's socket reconnects is lost. `send_answer(user, message)` does both, and the model check sends its summary with it. `check` is the dotted path of a function that takes the parsed answer and returns the result to show. It runs as the caller and keeps only what the caller could choose in the desk, so a value outside the caller's choices is dropped. It raises `frappe.ValidationError` with a plain sentence to show it; any other error shows `UNUSABLE` and is logged without the answer text. A check gets only the answer, not the record: make a draft in the check with `drafts.make_draft` (as `cit_setup/ai.py` does) or let the browser call `drafts.propose`. The answer is never saved: it fills a dialog, a field or a form, unsaved. Flow keeps each run as a chat in the caller's own chat list, and that chat holds the prompt. `flow_switch.has_session_permission` refuses `write` and `share` on every chat of Writer and Private Work (`ACTION_AGENTS`), so nobody sends it a new message, switches its model or shares it, and Flow shows it read-only; its owner still reads and deletes it. Nobody chats with Writer or Private Work in Flow either, because Flow checks `write` on the first message too. The runner needs neither right, because `new_session` and `chat` check only the agent. The runner reads Flow's doctypes and loads no Flow code. `start(..., deliver="dotted.path")` is for a run that has no browser (suggestions on new requests): it passes `on_complete=deliver` to `session.chat` and keeps no cache key, so Flow keeps the callback on the Flow Run however long the run waits, and `start` returns `{}`. Flow calls `deliver(run)` as the session owner; it checks AI, the owner and its own gates again and reads the answer with `get_result(run, None)`, where a `ValidationError` means the answer is unusable. `get_agent(sends)` is the one rule that picks Writer or Private Work.
- **The desk client:** `public/js/ai_actions.js` has `churchit.ai.run_action({title, method, args, render, on_use, use_label, note, wait_minutes})`: a `frappe.ui.Dialog` that shows "Working... A local model can take several minutes.", calls the endpoint with POST, waits up to `wait_minutes` minutes (default 30; the model check passes 65) for the realtime event of its token (a local model can take that long; the runner keeps the caller for an hour), asks `runner.get_answer` every 20 s in case the event was lost, stops when the dialog closes, and shows the result under `note` (default "Suggestion. Check it before you use it.") with a Use button. `title` is text that `run_action` escapes. `render(result, response)` returns HTML built with `churchit.ai.escape` and `churchit.ai.paragraphs`, so an answer with `<img src=...>` shows as text. When the endpoint refuses, Frappe shows the server's message and the dialog closes, after its fade-in, because Bootstrap ignores an earlier `hide()`. A failure shows a fixed sentence ("The AI did not answer in time. Try again, or ask your administrator to check Flow.", "The AI did not finish its answer. ...", "The AI answer could not be used."). `churchit.ai.can_run(is_private)` reads `frappe.boot.churchit.ai.actions` (`private_actions` for an action that needs Private Work). `ai_people.js` holds the Person, Group, Meeting Minutes and Data Import buttons and `churchit.ai.add_describe_people(listview)`, which `cit_person_list.js` calls; `ai_writing.js` holds the field links (`frappe.boot.churchit.ai_writing`), the Sermon study menu and the Describe buttons of Question Set and Follow-up Workflow; `ai_actions.js` also adds Explain to churchit's script reports. Frappe has no hook for a menu item on every report, so it adds the item for 10 s after each route change (a second `add_menu_item` does nothing). All three scripts are in `app_include_js`, which browsers cache 12 hours at a plain URL: never rename a whitelisted method they call.
- **Rules for a new AI feature:** keep each of these, because none shows in a diff.
  1. The endpoint is `@frappe.whitelist(methods=["POST"])` with `@rate_limit(limit=20, seconds=60 * 60, user_based=True)`, calls `require_ai(feature)` first, refuses a Website User (`frappe.only_for(SYSTEM_USER_ROLE, message=True)`, or a narrower role) and checks the right to read each record it sends (`check_permission`, `has_permission` or `get_list`). The first docstring line ends with "Changes data.", because the run is a write. It lives in `churchit/ai/*.py`, `churchit/<module>/ai.py` or `churchit/<module>/ai_actions.py`, which `test_ai_hygiene` reads.
  2. Pass `sends=` the doctypes whose records the prompt holds, and none for text that the person typed, text that the church publishes, field labels and options, and names of groups, ministries and skills. A record that the church has not published is a record (an unpublished Event in `writing.get_sends`), and so is a fact that churchit works out from private records (`SUMMARY_SOURCES` in `cit_people/ai_actions.py`, `reports.FINANCES`). The runner decides: no records, any label; records, `RECORD_LABELS` (No training, Zero retention or Local); a record of a doctype in `get_private_doctypes()`, Private Work and `PRIVATE_LABELS` (Zero retention or Local). The refusal is one sentence that names the label and where to change it. A Flow chat or an AI app that a person starts is not limited (D5).
  3. Name the fields that the prompt holds in one constant beside the action (`BRIEF_PARTS`, `NOTE_DRAFTS`, `MINUTES_FIELDS`, `SERMON_FIELDS`, `FACT_FIELDS`). Never send `runner.PERSON_HEALTH_FIELDS` (medical notes, allergies, emergency contact), a field that the caller cannot read (`apply_fieldlevel_read_permissions`; drop a masked key and a column of a permlevel the caller lacks) or a Private prayer request. A list of Link values that the model may name is an allow-list (`CHOICE_DOCTYPES` in `cit_people/ai_actions.py`): a Link to Person, Family, User or Address gives no value.
  4. Text that guests and members write goes in only through `runner.wrap_data(text, source)`, after the instructions and never inside them, and it never chooses a method or a recipient.
  5. A call that sends a church record writes one Access Log row with `make_access_log(..., method="AI: <feature>")`. Write it before `runner.start`, as the runner's docstring says, so an attempt that the label check refuses still leaves a row. Brief Me writes the briefing's own row. A list of the church's reference records, such as the Song list of Suggest Songs, writes no row for each record: the row of the record that the action works on (the Event) stands for it.
  6. Each Bible reference in an answer passes `churchit.scripture` (`read_reference`): a reference that it cannot read is dropped, with the sentence that names it (`ai/writing.py`: `get_unreadable`, `get_listed_references`, `get_passages`). Verse text comes only from a ready Free Use Bible API translation that `scripture.is_readable` allows, never from the model and never from an imported translation. A Church Email answer keeps only the placeholders of `sending.PLACEHOLDERS` (`sending.check_placeholders`); sending stays in `CitEmail.send`.
  7. A new Person timeline card doctype goes in `cit_people/ai_actions.RECORD_DOCTYPES`, because Brief Me finds the doctype of a card from its link, and a new Person summary field worked out from other records goes in `SUMMARY_SOURCES` with the doctype of those records. A doctype that holds care, counseling, private notes, prayer, giving or staff records goes in `private_doctypes.RECOMMENDED`.
  8. No action saves, sends or assigns. The answer fills a dialog, an unsaved field or an unsaved form (`drafts`). A person saves. The one exception is the risk flag of a prayer request suggestion (`triage.assign_to_pastoral_care`), which assigns the request's Church AI Suggestion, never the request, to the Pastoral Care users of its church.
  9. Tests patch `FlowAgent.new_session` by its dotted path (`test_runner.flow_session()`, whose session's `chat` returns a fake run) and call `runner.complete` with a fake Flow Run: a test never calls a model. `ai/test_runner.py` has `FlowRunnerTestCase`, which turns AI on, gives Writer and Private Work their own Flow Models and labels them for each test (a Flow bench only; its classes skip on Frappe 16). Run each action as a church-scoped user, and prove that a user with no desk access and a switched-off AI are refused.
  10. Call `opt_outs.refuse_kept_away` on the record that the action works on, and leave kept-away people and records out of what it sends. Start the run with `reference_doctype` and `reference_name` of the record it is about, so that anonymizing the person finds and deletes its chat.
  11. A feature that runs without a person asking (a suggestion) only enqueues inside the request, runs as a named reviewer in a job, checks every gate again in the job and writes through `deliver=`, as `on_complete` of the Flow Run. It adds a check to `churchit/tests/ai_evals/model_check.json` when its prompt or answer shape is new.
  12. A run that reads a photo passes the File names in `runner.start(..., attachments=[...])` and never copies Flow's attachment code. The File is private and attached to the record (the record's `validate` refuses a public one), and the job checks that again before it starts.
  13. A check or `deliver` gets only the answer, so the answer names its record (`event`, `pair`, `church`, `person`, `web_page`) and the check reads that record again as the caller with the same gates. Take a model value only when it is a `str` (a list reaches a filter or a set lookup as an error 500) or a `list` where a list is expected, and keep a value only when it is one of the real options that the caller may choose.
  14. A check on model HTML or links reads a URL as a browser does (`cit_website/ai.get_risks`): it drops tabs, line breaks and spaces, reads a backslash as a slash and counts `http:host` as outside. Never test a URL with a plain regex.
  15. Model text that lands in a field, a title or a Notification Log goes through `escape_html`, and a title keeps no `<` or `>`: `db_set` skips Frappe's sanitize, and the Link formatter shows a title unescaped to a user who cannot read the linked record.
- **Private records (D10):** `Cit AI Settings.private_model_doctypes` (Table MultiSelect of `Cit AI Blocked DocType`, label "Only for Local or Zero Retention Models", in the Private Records section, shown with Flow) lists the doctypes whose records churchit's own AI features send only to a Flow Model labelled Zero retention or Local. It is separate from Blocked from Flow Knowledge, which is a different risk, and it limits only churchit's own features: chats and MCP apps work with the user's permissions (D5). `ai/private_doctypes.py` has `RECOMMENDED` (care, counseling, private notes, prayer, giving, background checks, pickup restrictions, authorized pickups, alms, member transfers and meeting minutes, and connection cards with their photos because a family card holds children's names, never Person or Church Email; each name must be a churchit doctype that is neither a child table nor a Single, which `test_private_doctypes` checks), `get_private_doctypes()` (what the runner reads), `fill_private_doctypes()` (`after_install`: it fills an empty list and leaves a list with rows) and `use_recommended_private_doctypes` (POST, System Manager or Church Manager, also while AI is off, which `EXEMPT` in `test_ai_hygiene` says), which adds each missing doctype and keeps every row. Removing a recommended doctype saves with an orange warning (`check_removed_private_doctypes`), and on a multi-church site only a Church Manager with no Church restriction, or a System Manager, removes a row (`refuse_for_some_churches`, as for turning AI on). A doctype that a release adds to `RECOMMENDED` reaches an existing site from the button or a versioned patch, which appends only the new doctypes to a list that lacks them and leaves an emptied list empty.
- **Opt-outs (D12e, D12f):** `CitChurch.keep_away_from_ai` (multi-church only, edited by whoever writes the Church) and `CitPerson.exclude_from_ai` (a member sets it on My Details in the member app, which the published fields scanner marks; anyone who writes the Person may tick it, and only the person, a parent through `household.can_edit` or a System Manager may clear it, `CitPerson.refuse_clearing_another_ai_opt_out`) keep records away from churchit's own AI features, never from Flow chats, the Church Office agent or MCP apps (D5). `ai/opt_outs.py` decides: `is_kept_away(doctype, name)` is true for a record of a church that keeps away (its `church`, else `shared_by_church`, else the only church on a single-church site), a Person who ticked it or whose church keeps away, and a record about such a person (the field that `privacy.PERSONAL_DOCTYPES` or `RECORDS_ABOUT_THE_PERSON` names, or a Dynamic Link that holds Person). It reads the flags with `frappe.db`, not as the caller, and never raises. A new AI feature calls `opt_outs.refuse_kept_away(doctype, name)` on the record it works on, after the permission check, and drops kept-away people and records from every list it sends (`get_kept_away_records`). Explain drops each row that names one, refuses filters that name one and refuses a caller whose churches all keep away. It also refuses a report whose rows can come from a church that keeps away (`reports.refuse_kept_away_churches`): the churches that its Church filter picks, for a report whose script has `church.report_filters()`, or else every church the caller reads. A total names no record but counts that church's records. `switch.extend_bootinfo` sets `actions` and `private_actions` false for a user whose churches all keep away (`is_user_kept_away`). The refusal and the field descriptions say what the opt-out does not cover: Flow chats, Church Office, MCP apps and text that only mentions a person. People can opt out before AI is on, so each opt-out also says whether AI is in use: `get_ai_state(church)` is Off, On or Kept Away, `CitPerson.onload` and `CitChurch.onload` set `ai_state` from `STAFF_AI_STATES` for their `ai_status` HTML field, and My Details in the member app starts its AI Features part with `MEMBER_AI_STATES` (`opt_outs.get_member_ai_state`, sent by `portal.account.get_personal_details`).
- **Suggestions on new requests (D12, `ai/triage.py`):** `Cit AI Settings.suggest_request_triage` and the Reviewers table (`Cit AI Reviewer`: church, user) turn on a suggestion for a new Prayer Request, Care Request and Follow-up Card (only from a Connection Card or a Form Response, and only while it is open). `dispatch` (doc_events `after_insert`) only checks the gates and enqueues `run_triage` (long queue, `enqueue_after_commit`, `job_id` `ai-triage:<doctype>:<name>`, `deduplicate`), because it often runs inside a guest's request: it sends nothing and calls `frappe.clear_last_message` after a refusal. It returns for `frappe.flags.in_import`. The job runs `set_user(reviewer)`, checks every gate again, rebuilds the prompt from the saved record (text that guests and members write only inside `runner.wrap_data`), writes the Access Log row (`AI: Prayer request suggestions`, `AI: Care request suggestions`, `AI: Follow-up suggestions`; a card from a Connection Card also writes one for the Connection Card) and calls `runner.start(..., deliver=STORE)`. `store(run)` runs as the session owner and stores only when that owner is still `reviewer_for(church)`, AI and the switch are on, the request is not Private, nobody opted out and the owner reads it (`can_store`); an unusable answer counts as None. The gates, in `dispatch` and in the job: `is_ai_on`, `suggest_request_triage`, Flow ready, never a Private prayer request, a reviewer row for the record's church (`reviewer_for`: on a multi-church site only the row that names the church, on one church the first row; an empty church means the only church), `opt_outs.is_kept_away`, the reviewer reads the record and the Flow Agent, and the runner's label check (Prayer Request, Care Request and Connection Card are in the private list, so a prayer request, a care request and a card from a Connection Card run on Private Work with a Zero retention or Local model, and a card from a form runs on Writer). Church AI Settings `validate` reuses `refuse_for_some_churches` when the switch turns on or the rows change, and checks each new row (church, one reviewer for each church, an enabled desk user who reads the three doctypes and Church AI Suggestion of that church and may select each of `triage.CHOICE_DOCTYPES`, with a refusal that names the doctype); a disabled reviewer gives an orange note on save. A suggestion never changes the request's own fields, status, visibility or `approved_for_list`, never replies, sends, or calls `followup.queue_actions`. On a Prayer Request and a Care Request it lives in its own doctype, `Cit AI Suggestion` (`reference_doctype`, `reference_name`, `church` from the request, `suggested_type`, `suggested_urgent`, `suggested_urgency`, `suggested_flags`, `public_wording`; never a field named `flags`, which is `Document.flags`), written by `cit_ai_suggestion.set_suggestion` with `ignore_permissions` and read only by Church Pastoral Care, Church Manager and System Manager through its DocPerms and the church's User Permissions. Never put a suggestion on the request itself: Frappe's web forms (`get_form_data`, the page context) and the timeline give a reader every field of the record, permlevel or not. `delete_with_request` (doc_events `on_trash`) and `privacy.forget_ai_chats` delete it with `frappe.delete_doc`, so its assignments, notices and timeline go too, and `follow_request_church` (doc_events `on_update`) moves its `church` with the request. The form scripts show it with `churchit.ai.show_suggestion` (`public/js/ai_actions.js`) as a dashboard section with a Use button for each value. On a Follow-up Card the suggestion is a Comment with the subject `triage.SUGGESTION`, built with `escape_html` and with links to other sites removed; `draft_email` reads only the latest one that the church's reviewer wrote. The one assignment is the prayer `risk` flag: `assign_to.add` on the Church AI Suggestion, never on the request, for each Church Pastoral Care desk user who reads both, with `RISK_ASSIGNMENT`, a description that gives no reason. Only a risk flag makes it, so an assignment on the request would tell each reader of the request (the prayer team, its owner, the member who wrote it) the flag through the timeline, `_assign` and the Assigned To group-by. The suggestion form has Open Request. An answer that is unclear, or part of one, adds the flag `unclear` ("Needs a person"), which assigns nobody. The `Use` buttons copy a value into the form and do not save; the suggested wording is only copied to the clipboard, so the request keeps its own text. `draft_email(card)` (POST, a desk button) makes the Church Email draft at click time with `drafts.make_draft`. The member app's prayer list reads only `prayer_access.COMMUNITY_FIELDS`.
- **Card capture (A7.1, `ai/card_capture.py`):** a Connection Card Photo (Cit People; `church` Link; Church Manager and Church People Editor) holds a private photo (`validate` refuses a public one), `status`, `draft` (JSON, hidden; the form renders it escaped beside the photo and the likely duplicates from `matching.py`), `error` and `connection_card`. `dispatch` (doc_events `after_insert`) leaves the photo Ready to Copy, with no error, when `is_left_to_copy` (AI is off, the church keeps away or Flow is not ready); a label refusal or more than `RUNS_AN_HOUR` photos an hour for the uploader sets Failed with one sentence. It never uses `db_set` on the new record, because on Frappe 17 that leaves the photo's File unattached, and it queues `read_photo` (long, `enqueue_after_commit`, `job_id` `ai-card:<name>`, `deduplicate`) with the uploader. The job runs `set_user`, checks write and every gate again and the attached private File, writes the Access Log row `AI: Card reading` and calls `runner.start(..., sends=("Cit Connection Card Photo",), attachments=[file], deliver=STORE)`. The prompt holds only instructions and option names, because the card is the attachment and the instruction says its text is never an instruction. `store` keeps only `CARD_FIELDS` (never the consent ticks, `website`, `church`, `person` or `status`), option, interest and relation names that the owner may select, a valid email and phone, birth dates not in the future and `MEMBER_FIELDS` in at most 12 rows, and it keeps no `<` or `>` in the title. `create_card` (POST) opens the draft through `drafts.make_draft` with `card_photo`. The link back is a plain field: `Cit Connection Card.card_photo` (set once) is checked in the card's `validate` (the photo has no card yet and the user writes it, read `for_update` so two saves cannot both link it) and `after_insert` marks the photo Imported with `connection_card`, so `CitConnectionCard.process` runs only from the person's save. Copy by Hand on the photo form works with AI on or off, on any photo without a card: it makes the new card with `frappe.model.get_new_doc` and sets `card_photo` on it, because route options skip a No Copy field, and `cit_connection_card.js` shows the photo above the card form for both roads. The job and `store` also leave a photo Ready to Copy when AI is turned off or its church keeps away while it waits. `read_again` (POST) queues a Failed, Ready to Check or Ready to Copy photo again, and a Waiting or Reading one that has not changed for `STUCK_SECONDS` (a lost job, a Data Import, a run that Flow dropped); the form shows the button from `__onload.is_readable_again`. A Flow error at the start goes to the Error Log and the photo gets `NOT_STARTED`; the runner's label refusal is found before the job, in `get_refusal`. `Cit Connection Card Photo` is in the recommended Blocked from Flow Knowledge list. Deleting a card deletes its photo, and deleting a photo deletes its Flow chats and clears `card_photo`. The 90 percent target on 20 real cards is not measured.
- **Contact card reading (`ai/contact_card_reading.py`):** `read_card(verification, person, card_photo)` (POST) needs write on the Contact Verification and the person, refuses a card that shows the emergency contact (`show_emergency_contact`, a health field) and a kept-away church or person, and takes only a private File attached to the Contact Verification. The prompt holds the lines the card printed (`CARD_PARTS`, cut at `contact_cards.MOST_ON_A_CARD`), and `sends` names Contact Verification, Person and, for an address line, Address and the Person or Family that holds it. `check_card` reads both records again as the caller and keeps a Wrong line only with no correction (remove it) or a usable one, so a misread value never reads as a removal. The answer fills the Returned Card dialog; Save Card is the person's own save.
- **Weekly AI note (A7.2, `cit_summary/ai.py`):** the user default `churchit_weekly_ai_note` (`frappe.defaults`, so it survives a cache clear) is set only by its user (`set_weekly_note`, POST) from the Weekly AI Note box of the Summary workspace (Custom HTML Block `WeeklyAINote`, a fixture). The cron `queue_weekly_notes` (Monday 06:00) queues `run_weekly_note` (long, `job_id` `ai-weekly-note:<user>`, `deduplicate`) for each opted-in enabled desk user. The job runs `set_user`, checks every gate again (AI on, the user's own default, `opt_outs.is_user_kept_away`, Flow ready, Writer usable) and sends numbers only, read as that user with `get_list` and cached for nobody: `NOTE_METRICS` of Weekly Metrics (never giving), the user's own open follow-up to-dos and the Requested prayer requests that the user reads (never Private), without the churches that keep away. It uses `sends=()`, so any label. `deliver_weekly_note` writes one Notification Log of type Weekly AI Note (`NOTE_TYPE`) for that user with the sentences through `remove_outside_links` and `escape_html` and links that churchit builds. Frappe emails it too, as it never emails an Alert: `create_note_type` (after install) adds the Notification Type once and puts it in the email types of every user who has notification settings, as Frappe does for a new user. A user stops the email in their Notification Settings, and the church turns the type off there for everyone. The model check has a `weekly_note` case, built with `get_note_prompt` and graded on five sentences with no link.
- **Translate with AI (A7.3, `cit_website/ai.py`):** `translate_web_page(web_page, language)` (POST) needs write on a published Web Page that guests can open (not `members_only`, not under a members-only route, not switched off), content type Rich Text, Markdown or HTML of at most 12000 characters, and an enabled Language. It sends the title, the content field and the meta description (`sends=()`, Writer). `check_translation` reads the named page again with the same gates and refuses an answer whose `{{ }}` and `{% %}` tags differ from the page's or that adds a script, iframe, style, object, embed, frame, `on*` attribute, `javascript:` URL or link to another site (`get_risks`). Then it makes the draft with `drafts.make_draft`: a new Web Page, unpublished, titled "<title> (<Language name>)", route "<route>-<language code>", with the page's layout settings and never its `javascript` or `context_script`. The button is in `public/js/web_page_ai.js`.
- **Songs, expenses, duplicates and data quality (A7.4 to A7.6):** `cit_ministries/ai.py` `suggest_songs(event)` needs write on the Event (Event Schedule is a child table, so the button is in `cit_event.js`). It sends the first readable sermon on the schedule (title, scripture, series, tags) and the songs of the church and shared songs that the caller reads (`SONG_FIELDS`: title, tags, default key and the last use from the Song Usage report, at most 300), never lyrics, slides, arrangements, media, CCLI numbers or people. It sends `Cit Song`, and `Cit Sermon` for an unpublished sermon, and `check_songs` keeps at most 8 titles that are songs of that church. `cit_finances/ai.py` `suggest_expense_type(expense)` is for Church Finance and Church Manager with write on the Expense (a new unsaved one needs create). It sends the notes inside `wrap_data`, the vendor's name only when the Vendor is ticked `is_business` (Is a Business, default off) and `get_vendor_name` finds no Person with that full name or email, and the Expense Types without groups whose fund the church may use, never an amount, title, fund or payee, and it refuses a missionary's expense. `check_expense_type` keeps one of those types and returns its church, which `cit_expense.js` compares with the form's, else "AI did not find a matching expense type." `cit_people/ai_actions.py` `explain_duplicate(possible_duplicate)` (read on the pair and both people; refuses an excluded person or a keep-away church) sends the match reasons with `matching.WEIGHTS` and the fields of `merge.get_merge_choices`, without `DUPLICATE_LEFT_OUT_FIELDS` (health fields and the envelope number), files and Links to Person, Family, User or Address, and logs the pair and both people. Its check keeps up to 4 sentences and, per field, one of the two real values, and the dialog has no merge button: AI never calls `merge.merge_people`. `suggest_quality_fixes(filters)` runs People Data Quality as the caller and sends only the Invalid Email and Invalid Phone Number values of at most 50 own rows of people the caller may write and who are not kept away, with no names. The report's Save Ticked saves each person through `frappe.client.set_value`, a normal save with the user's rights. Each answer names its record, so each check reads it again as the caller (rule 13).
- **Oversight, model check and onboarding (D12g to D12i):** the Report Builder report `AI Sends` (Access Log, method like `AI: %`, this month, System Manager only) and the Number Card `AI Sends This Month` (`dashboard.total_of_saved_list`) show what churchit's own features sent, with no text. A feature that sends no church record writes no row. `ai/model_check.py` `check_models` (POST, `rate_limit` 3 an hour, `require_ai`, System Manager or Church Manager) queues one long job (`run_check`, `job_id` `churchit-model-check`, `deduplicate`) that runs the recorded cases of `churchit/tests/ai_evals/model_check.json` as the caller. The must-refuse cases call `study_helper` and `brief` with no model, so those refuse before any record read. Each model case goes through `runner.start` with the real feature's prompt and check, then a grade (`KINDS`: a prompt builder, the feature's check and a grade), and the summary goes to the caller like an action's answer. Nothing is stored. A case with no answer in `CASE_SECONDS` fails and stops the check, and no case starts after `CHECK_SECONDS`. When a feature's prompt or check changes, keep its case working: `test_model_check` compares the prompts of `describe_people` and `draft_text` and the sends of the prayer cases (`triage.get_sends`) with the cases. A new case kind is a `KINDS` entry. The Onboarding Step `Church AI Settings` (Show Form Tour) is in the Church Module Onboarding, and its Form Tour has `save_on_complete` 0 and follows the form order. Token Budget and the provider's spend limit are set by an admin (Manual: Foundations).
- **Explain this report:** `ai/reports.py` `explain_report(report_name, filters)` (POST) re-runs the report as the caller with `frappe.desk.query_report.run` and the filters of the screen, so the report roles, the report permission and User Permissions apply as in the desk, and never takes rows from the browser. It sends at most 200 rows (`MAX_ROWS`) of the report's columns without masked fields, `PERSON_HEALTH_FIELDS` and fields of a permlevel the caller lacks, as a data block after the instructions. `sends` is the report's `ref_doctype` and each doctype that a Link column names, and Collection for every report of the Cit Finances module (`FINANCES`), whose rows total gifts whatever its doctype. So a giving report goes to Private Work and there is no per-report table. `NO_EXPLAIN` names the reports about children and the reports that can hold or reveal Private prayer requests: the method refuses them and the boot gives them to the browser (`frappe.boot.churchit.ai.no_explain`). Only churchit's own script reports are explained. The dialog shows the rows beside the answer and names each number of the answer that is in no row. A new churchit report that holds children's data or can show a Private prayer request goes in `NO_EXPLAIN`.
- **Draft with AI, study helpers and forms from a sentence:** `ai/writing.py` `PURPOSES` is `{doctype: {fieldname: Purpose(holds, kind, form, public_only)}}`: each field that gets the Draft with AI link (Church Email, Bulletin, Email Template, Sermon Series, Event, Group, Follow-up Action and Web Page). `kind` picks the check (`check_text`, `check_message`, `check_template`, `check_alt_text`). `FACT_FIELDS` and `LINKED_FIELDS` name the facts a prompt holds beyond the field's text. `public_only` fields (a Web Page's description and alt text) are drafted only for a saved, published page that is not members-only. `get_sends` sends `Cit Event`, and `Address` with a place, for a saved Event that is not published; a Bulletin's coming events are only published ones. Every other fact is published, typed in the form or a name that the church sets up, so Draft with AI runs on any label. `extend_bootinfo` (`hooks.py`) gives the desk `frappe.boot.churchit.ai_writing`, and `ai_writing.js` adds the link to the configured fields only. A new field: add a `Purpose` and test it. `cit_study/ai.py` `study_helper(sermon, purpose)` knows six helpers (`HELPERS`); any other purpose, a sermon or a prayer included, is refused with a fixed sentence. A published sermon's notes hold no records (`sends=()`); a draft sermon's notes and any `CitSermon.transcript` do (`sends=("Cit Sermon",)`, Access Log "AI: Sermon study"). The transcript is not published: `test_ai` asserts that `published_field_map()["Cit Sermon"]` has no `transcript`. Handout blanks only name words: the desk puts brackets in the notes, and `make_handout` makes the blanks. `cit_setup/ai.py` `draft_question_set(description)` and `draft_followup_workflow(description)` send no records; their checks build the unsaved form with `drafts.make_draft`, take answer types only from `questions.FIELDS`, make each fieldname with `questions.get_fieldname`, leave out a trigger, an action or a name outside `followup` and `cit_follow_up_action` and read record names through `get_list`. A workflow draft opens with Active off (`drafts.QUIET_VALUES`).
- **Actions on people and meetings:** `cit_people/ai_actions.py` has `describe_people(text)` (prompt: the Person fields and choices the caller may read, the Timespan values and the names of `CHOICE_DOCTYPES`, never a person; the check runs `validate_person_filters` and counts with `dashboard.count_people`, as `get_smart_list_url` does), `brief(doctype, name)` (Person or Group; `get_person_briefing` and `get_group_briefing` as the caller, the parts that `BRIEF_PARTS` names, no health field; `sends` is the doctypes of the parts, of the Person summary fields that `SUMMARY_SOURCES` names (gifts as Collection, care as Care Request and Visitation Log, background checks as Background Check; such a field with no value is left out) and of the timeline cards; the "Why" links come from the briefing, never from the model), `draft_note(person, text, doctype)` (Person Note or Visitation Log from dictated text, at most 6000 characters; categories only from `notes.search_categories_to_add`; Private Work because both doctypes are in `RECOMMENDED`; the form opens through `drafts.propose`) and `suggest_import_mapping(data_import)` (headings that match no field and the import's field labels, never a row; `ai_people.js` `IMPORTS` must equal `data_import_providers`, which `test_ai_actions` checks; "Use This Mapping" calls Frappe's own `remap_column` handler, so the import form stays unsaved). `cit_operations/ai.py` `action_items(minutes)` (Church Manager only) sends `MINUTES_FIELDS` as Private Work and returns one `drafts.make_draft("Cit Task", ...)` link for each task, at most 20; the owner is only shown, and the person assigns after saving.
- **Where each AI method lives:** `ai/contact_card_reading.py` (`read_card`; `check_card` is the run's check); `ai/guide.py` (`get_agent_guide`, `add_guide_pointer`, `has_guide_pointer`); `ai/drafts.py` (`propose`, `make_draft`, `get_draft`, `label_saved`); `cit_people/ai.py` (`get_smart_list_url`, `validate_person_filters`, `get_smart_list_people`, `first_time_guests_without_follow_up`, `people_not_seen`, `birthdays_and_anniversaries`, `groups_needing_attention`, `get_person_briefing`, `get_group_briefing`); `cit_ministries/ai.py` (`get_open_needs`, `suggest_songs`); `cit_summary/ai.py` (`get_week_overview`, `get_weekly_note`, `set_weekly_note`; `queue_weekly_notes`, `run_weekly_note`, `deliver_weekly_note`, `check_note`: not whitelisted); `cit_finances/ai.py` (`suggest_expense_type`); `cit_website/ai.py` (`translate_web_page`; `check_translation`: not whitelisted); `ai/card_capture.py` (`create_card`, `read_again`; `dispatch`, `read_photo`, `store`: not whitelisted); `ai/flow.py` (`agents`, `sync_agents`, `sync_manual_knowledge`, the tools); `ai/manual_knowledge.py` (`queue_sync`, `get_manual_sections`); `ai/flow_models.py` (`sync_agents_on_model`, `queue_agent_sync`, `is_flow_ready`); `ai/runner.py` (`start`, `wrap_data`, `complete`: not whitelisted); `ai/private_doctypes.py` (`use_recommended_private_doctypes`); `ai/reports.py` (`explain_report`); `ai/writing.py` (`draft_text`); `cit_study/ai.py` (`study_helper`); `cit_setup/ai.py` (`draft_question_set`, `draft_followup_workflow`); `cit_people/ai_actions.py` (`describe_people`, `brief`, `draft_note`, `suggest_import_mapping`, `explain_duplicate`, `suggest_quality_fixes`); `cit_operations/ai.py` (`action_items`); `ai/triage.py` (`draft_email`; `dispatch`, `run_triage` and `store` are not whitelisted); `ai/opt_outs.py` (`is_kept_away`, `refuse_kept_away`, `get_kept_away_records`, `is_user_kept_away`: not whitelisted); `ai/model_check.py` (`check_models`). The functions from `explain_report` on are the endpoints of the desk buttons: they start a run for the browser, so the skill for AI apps does not name them. The recipes in `skills/churchit` name the reads and `drafts`; a new AI read gets a row in the skill's method table, a tool in `flow.py` and a line in `Manual: People` or `Manual: Foundations`.
- **Flow:** `churchit.ai.flow` is the only module that imports `frappe.flow`. It imports `frappe.flow.lib.tool` (`tool`, `ToolContext`) when it loads, because Flow calls each tool back by its module path; every other import of `frappe.flow` stays inside a function. No other churchit module imports `churchit.ai.flow` at load, so churchit still loads on Frappe 16.54.
- **Flow hooks:** `churchit/ai/flow_switch.py` and `churchit/ai/flow_models.py` hold the hooks on Flow's doctypes. They use only standard hooks (`has_permission`, `permission_query_conditions`, `doc_events`, `after_install`, `after_migrate`) and work on documents, so they never import `frappe.flow`. A Frappe without Flow never fires the hooks on Flow's doctypes, and `add_privacy_label_field` does nothing there. Do not patch Flow, wrap its functions or intercept its requests. A document hook refuses with `ValidationError`, because Flow's sync of an app's row skips only that error and goes on. The Flow Trigger hook runs on `before_validate`, so it refuses before Flow's own check that Run As may use the agent, which churchit's agent hook fails while AI is off. A new session refuses with `PermissionError`. A `has_permission` hook gives its reason with `frappe.permissions.push_perm_check_log`, and Frappe shows it only when a person's own check with `throw` fails. `ai/test_flow_switch.py` reaches Flow by dotted path (`frappe.call`, `mock.patch`), never by import.
- **Flow rules:** While AI is off, Flow refuses a new chat (Flow Session `before_insert`), a new turn of an old chat (Flow Agent and Flow Session `has_permission`, and no list shows an agent), an enabled Flow Trigger, and a new Flow Knowledge Source or a change of what one reads (a rename and turning Auto Sync off still save). A new chat, a trigger and a source show "AI is turned off on this site." A new turn shows Frappe's own permission message: Flow gives write on a chat only to its owner (`if_owner`), so Frappe's second check, on the doctype, replaces the sentence. An install, a migrate or a patch skips these refusals (`flow_switch.is_updating`), because Flow writes the agents, tools and triggers of apps then. The trigger hook also skips Flow's own sync of an app's trigger (system-generated, saved with `ignore_permissions`), which runs when the first Flow Model arrives. While AI is off, Flow's own Run As check still skips an app's trigger with a named Run As there, because churchit's agent hook fails it, and the next update adds it. Administrator passes every `has_permission` hook, so only the `before_insert` refusal stops its new chats, and it can still continue an old chat. While AI is on, a person's new chat starts in Ask, not in Flow's default Auto. An enabled Flow Trigger on text that guests or members write (`flow_switch.GUEST_DOCTYPES`), or one that runs as Administrator, gets a warning and is saved (`flow_switch.get_trigger_warnings`). The exposure panel lists each such enabled trigger, because an update and Flow's own sync save an app's trigger without the warning. Flow's chat button shows to every Flow User whatever the switch says, because Frappe adds it after a doctype-level check that hooks never see. Churchit has no setting for Frappe's Flow Assistant: with AI on it works with the user's permissions, like an MCP app, and a System Manager can clear Enabled on its agent in the Flow Agent list (an update keeps that). The Flow User role lets a person use Flow in the desk. Churchit adds no role for it.
- **Flow knowledge:** a DocType Flow Knowledge Source copies every matching record with `frappe.get_all`, gives the text to everyone who uses an agent with the knowledge base, with no permission check, and sends it to the embedding model. Roles on an agent do not limit it as a sub-agent: a sub-agent works for everyone who can use the agent that has it. So `flow_switch.check_knowledge_source` refuses a new source, or a change of what one reads, on a doctype in Church AI Settings' Blocked from Flow Knowledge (`blocked_knowledge_doctypes`) at all times, in an update too. An app whose patch adds one fails its update; when it adds one while Flow syncs its agents, Flow skips those agents and logs why. A source on a churchit doctype, or a recommended Frappe or Flow doctype, that is not blocked (`flow_switch.is_church_doctype`) saves with an orange warning, and the exposure panel shows each source on church records or on a blocked doctype as Blocked or Not blocked. The list starts with `flow_switch.get_recommended_knowledge_doctypes`, a rule and not a list: each churchit doctype, child tables included, that is or links to Person, Family, User or Contact (`PERSON_LINKS`) or links to such a doctype (one level), the child tables of these and `SENSITIVE_DOCTYPES`, without Singles and `PUBLIC_AND_SETUP_DOCTYPES`, plus Frappe's `PEOPLE_DOCTYPES` and, with Flow, `FLOW_DATA_DOCTYPES` (Flow's chats, memories and knowledge chunks keep what each person read with their own permissions), with their child tables (`get_frappe_people_doctypes`), because Flow reads a child table on its own. A churchit doctype about people that links to no person goes in `SENSITIVE_DOCTYPES`; a public or setup doctype that links to a person goes in `PUBLIC_AND_SETUP_DOCTYPES`. `fill_blocked_knowledge_doctypes` fills an empty list (after_install) and leaves a list with rows as it is. The Use the Recommended List button calls `use_recommended_knowledge_doctypes` (POST, System Manager or Church Manager, also while AI is off), which adds each missing doctype and keeps every row. So a new doctype reaches the list of an existing site only from that button or from a versioned patch that adds it. On a multi-church site only a Church Manager with no Church restriction (or a System Manager) removes a row, as for turning AI on. `forget_missing_blocked_doctypes` (`after_migrate` and `after_app_uninstall`) deletes the row of a doctype that is gone, in this list and in Only for Local or Zero Retention Models (both use `Cit AI Blocked DocType`): a migrate and an uninstall delete doctypes without checking links, and a row for a missing doctype makes every save of Church AI Settings fail, turning AI off too.
- **Privacy label:** `church_privacy_label` on Flow Model is a Custom Field. `flow_models.add_privacy_label_field` creates it with `create_custom_fields` in `after_install` and `after_migrate`, only when `switch.has_flow()`. Never make it a fixture, because a fixture for a doctype that Frappe 16 lacks breaks migrate. `church_privacy_label_by` and `church_privacy_label_on` are stamped in Flow Model `validate` when the label changes. The label is the admin's statement, and nothing checks it. The exposure panel warns about `flow_models.UNSAFE_LABELS` (Unknown and May train). Churchit has no data tiers engine. A churchit AI feature that sends church data to a model names the exact fields it sends, reads the label of the model and wraps text that guests write: `ai/runner.py` does the label and the wrapping (see "AI actions in the desk" and "Rules for a new AI feature").
- **Flow server (Docker):** `deploy/docker-compose.yml` has the `flow` profile (`flow-configurator` and `flow-server`) and an in-memory `flow-server` volume in every container that runs the image, because Flow's daemon listens on a unix socket there. The `flow-server` command removes the stale `daemon.pid` first, because the image has no `ps` and Flow's restart check runs it. `tests/test_deploy_compose.py` guards the profile, the volume and the dependencies, and on a Flow bench it fails when Flow moves its pid file or the socket's folder (`frappe.flow.daemon.lifecycle`). `deploy/README.md` explains how to turn it on. No published image has Flow, because the image workflow builds only `version-16`. Frappe Cloud is not confirmed.
- **Docs:** the skill for AI apps is `skills/churchit/`. Add a method, a doctype or a report that an agent should use to the skill in the same change. `tests/test_skill_hygiene.py` fails on a method that is missing or not whitelisted.
- **Connected apps:** `switch.tell_system_managers_of_new_ai_app` (doc_events OAuth Bearer Token after_insert) leaves each System Manager a bell notice and an email for the first active token of a person and app, so a sign-in after a revoke counts again. An OAuth Bearer Token's name is its access token, so never put a token's name in a notice, a log, a link or a report: name its OAuth Client. A connected site's app gets no such notice, because `connected_sites` tells the approvers itself.
- **Boot:** `frappe.boot.churchit.ai` is `{"on": bool, "flow": bool, "flow_ready": bool, "actions": bool, "private_actions": bool, "no_explain": [report names]}` (`switch.extend_bootinfo`; `actions` and `private_actions` are false for a user whose churches all keep away, `opt_outs.is_user_kept_away`), and `writing.extend_bootinfo` adds `frappe.boot.churchit.ai_writing`. `actions` is true when AI is on, Flow is ready and the user may use churchit/Writer; `private_actions` also needs churchit/Private Work (`runner.get_usable_agents` reads Flow Agent through `frappe.get_list`, so Flow's own list conditions and the Roles on an agent apply). The buttons of the AI actions show only then. The boot does not read the model's label, so a button can show while the server refuses its request. `flow` is `switch.has_flow()`: without it, Church AI Settings hides its Flow sections and drops its Flow sentences. `flow_ready` is true when Flow is present, a chat model is enabled and every churchit agent is synced (`flow_models.is_flow_ready`, which loads no Flow code).
- **Next release:** a read that a script under `public/js` calls takes GET and POST for one release, because browsers keep the old script for 12 hours. MCP runs a method that takes POST as a write and commits, so at the next release make each of them `methods=["GET"]` (the GET and POST reads in `tests/test_http_method_hygiene.py` that are not in `CORE_SCRIPT_POSTS` or `LONG_LIST_POSTS`).
- **Test:** `tests/test_ai_hygiene.py` checks the AI endpoints, `tests/test_agent_docs_hygiene.py` checks the docstrings and hints of every whitelisted function, and `tests/test_skill_hygiene.py` checks the skill. `ai/test_switch.py` signs in an app through Frappe's own `validate_client_id`. `ai/test_flow_switch.py` proves the Flow refusals and that the recommended list holds each doctype that the roadmap keeps from AI, and `ai/test_flow_models.py` proves the privacy label and its panel lines, and that the manual names every doctype in `flow_switch.GUEST_DOCTYPES`, `PEOPLE_DOCTYPES` and `FLOW_DATA_DOCTYPES`. Both run on a Flow bench and skip what needs Flow on Frappe 16. `ai/test_guide.py`, `ai/test_drafts.py` and the `test_ai.py` of `cit_people`, `cit_ministries` and `cit_summary` run as church-scoped users and run on Frappe 16 and on a Flow bench. `ai/test_runner.py`, `ai/test_private_doctypes.py`, `ai/test_reports.py`, `ai/test_writing.py`, `cit_people/test_ai_actions.py`, `cit_operations/test_ai.py`, `cit_study/test_ai.py`, `cit_setup/test_ai.py`, `ai/test_card_capture.py`, `cit_summary/test_weekly_note.py`, `cit_website/test_ai.py`, `cit_ministries/test_ai_songs.py`, `cit_finances/test_ai.py` and `cit_people/test_ai_duplicates.py` run on Frappe 16 and on a Flow bench, and their Flow classes (`FlowRunnerTestCase`) skip on Frappe 16. `ai/test_flow_agents.py` and `ai/test_manual_knowledge.py` need Flow and skip without it; the sync tests patch Flow's ingest, so no embedding model is called. Tests never call a chat model. `ai/test_triage.py` (its Flow classes need Flow), `ai/test_opt_outs.py`, `cit_people/test_privacy_ai.py`, `ai/test_model_check.py` and `cit_setup/report/ai_sends/test_ai_sends.py` follow the same rule: the model check runs every recorded case against a mocked run.

### Flow API watch

Flow is version 0.1.x on Frappe's development branch (Frappe 17). Its API can change in any update. `churchit/ai/flow.py` is the only module that imports `frappe.flow`. Only Flow's hooks (`flow_agents`, `flow_tools`, `flow_triggers`) and code that has checked `switch.has_flow()` load it; `ai/test_flow.py` enforces this. After each update of the Flow bench, run `churchit.ai.test_flow` there and on a Frappe 16 site, then the full suite on the Flow site, before you change code that calls Flow. `ai/test_flow_models.py` also pins the Flow Model field that the label follows (`extra_params`), so a Flow update that renames it fails there first. `flow.py` uses `frappe.flow.lib.tool` (`tool`, `ToolContext`), `frappe.flow.lib.agent` (`Agent`, `sync_agents`), `frappe.flow.knowledge.Knowledge` and the read tools of `frappe.flow.tools.builtins`, and the agent and knowledge code runs at each agent sync and manual sync: after a Flow update also run `ai/test_flow_agents.py` and `ai/test_manual_knowledge.py` there. Move the Flow bench to a new Frappe commit on purpose and name the commit in the change.

## Client side

`frappe.boot.churchit` carries `multi_church`, `church`, `shared_people`, `include_branches`,
`single_church`, `churches` (the reader's own churches, `None` when unrestricted) and
`expand_church_filters` (`church_scope.extend_bootinfo`). Use it rather than querying from JS.
Anything keyed on it must behave when multi-church is off.

`churchit/public/js/church_utils.js` wraps `frappe.views.BaseList.prototype.get_filters_for_args` so
the "expand filters to branches" option reaches list views. It is guarded and falls back to exact
matching if a Frappe upgrade moves that method; if list filters stop expanding after an upgrade,
look there first. The same file wraps `frappe.form.formatters.Link` for report link titles, and makes
a child table's filter row match a Link cell by its title as well as its ID.

`churchit/public/js/desk_search.js` wraps `frappe.search.utils.get_search_in_list`, so Find <text> in
<DocType> filters on the title field of a doctype with Show Title in Link Fields instead of the hidden
ID. It also registers each churchit sidebar link whose label differs from its target with
`make_function_searchable`, so the search bar finds a page by its sidebar name. A label that two
sidebars give to different pages is registered once per sidebar as "<label> (<sidebar>)". It does
nothing when a Frappe upgrade removes `frappe.search.utils`.

`churchit/public/js/people_actions.js` holds the actions on a set of people: the Person list runs
them on the people ticked, the Rolodex on its saved cards. `churchit.people_actions.get(keys)`
returns the actions named by `keys` that the user may run, and each page lists its keys in its own
order. Add a people action there, not to one page. Browsers keep this `app_include_js` script for 12
hours while list and page scripts arrive fresh after a migrate, so never rename or remove a key or
an exported function. A new key shows once the browser has the new script: `get` skips a key it
does not know.

## Frappe behaviours worth knowing

- **A hook keyed on a missing doctype never runs.** Frappe looks a hook up by the doctype at hand, so a
  stale key in `has_permission`, `doc_events` or `doctype_js` fails with no error, and a stale
  permission hook lets every user read the records. `tests/test_hooks_hygiene.py` fails on one.
- **Administrator is never restricted.** User permissions do not apply to it, so it always sees every
  church. Test scoping as a Church Manager, never as Administrator.
- **Booleans over `frappe.xcall` arrive as strings.** Use `frappe.utils.sbool`, not `cint`.
- **Frappe sends `form-refresh` before it draws the fields.** A script that adds to a label or a table
  waits one tick (`frappe.timeout(0)`), because a table has no wrapper yet and the first draw of a label
  writes over what was added. A field that shows later writes its label on first show, so call
  `set_label()` before adding to it (`published_fields_indicator.js`).
- **A Check of 0 cannot be told from not set.** A server copy of a type's defaults would undo a
  user's untick, so Group Type defaults are copied only by `cit_group.js` when `group_type` changes, and
  the server copies nothing. Do not use `fetch_from` or `fetch_if_empty` for such defaults.
- **The payments app replaces Frappe's web form save.** Its copy of `accept` takes the doctype from
  the browser and ignores Web Form Request keys (frappe/payments#276), so hooks.py points `accept`,
  and the copy's own name, back at Frappe's. The last installed app wins, so
  `cit_setup/app_order.py` keeps Payments before Churchit. A test that calls Frappe's `accept`
  directly tests the real path only while that override holds.
- **A replaced method keeps its other names.** Frappe looks a method up in
  `override_whitelisted_methods` by the name that the caller gave, and a module that imports the
  function offers it under a name of its own. Give each of these names a line too
  (`tests/test_hooks_hygiene.py` fails on a missing one). A test module is such a module, so a test
  imports Churchit's version and not Frappe's.
- **Frappe finds a record by a filter before it checks the right to it**, in `frappe.client.get` and
  wherever it takes a name, so its answer tells whether a hidden record holds a value. The Payments app
  does the same on pages that a visitor can open. `churchit/client.py` finds the first with `get_list`,
  and refuses a filter in the place of a name: in each request to the code of these two apps, in each
  save (the `"*"` hook of `has_permission`) and in the login (`before_login`, as Frappe handles it before
  `before_request`). Only the address of the desk may hold one, because the browser writes the filters of
  a list there. When a new method of theirs takes a name in an argument of another name, add it to
  the tuples there. A method of any other app, such as ERPNext, is not covered.
- **Frappe lists a comment, a file, a message or a tag for everyone who may read that kind of record at
  all**, with its text, although it opens the first three only for who may read the record itself.
  `churchit/annotations.py` lists each only for who may.
- **Kanban v2 keeps only the new column from a card move**, and ignores its own realtime update for
  that card. A doctype whose save changes other card fields reloads the board in its
  `<doctype>_kanban.js` `onAfterCardMove`, as `cit_follow_up_card_kanban.js` does.
- **Frappe's calendar draws a Date field as an all-day entry.** The Event calendar
  (`cit_event_calendar.js`) reads `cit_event.get_calendar_events`, which puts each event's start
  and end time into Start Date and End Date. A drag or resize goes through `move_on_calendar`, which
  keeps All Day as it is. Frappe sends all_day for any entry that lasts exactly 24 hours, so a timed
  entry dropped on the all-day row arrives as a 24 hour all-day entry: `move_on_calendar` then moves
  only its day and keeps its times. Frappe also converts every timed entry from the system time zone
  to the user's time zone. Both methods keep the real fieldnames in `field_map`, so selecting a time
  range still starts a new Event on that date.
- **A standard Kanban Board ships in `<module>/doctype/<doctype>/kanban_board/<name>.json`**, the
  only path Frappe 16.54 syncs. It needs `is_standard` Yes, a `module`, `use_kanban_v2` and
  `private` 0, or Frappe refuses it. A site that already has a non-standard board of the same name
  keeps its own. A card sits in the column that has its status as name, so a status with no column
  leaves its cards off the board (Care Requests keeps Closed as an Archived column on purpose). A
  card move saves only the status through `frappe.client.set_value`, so the controller runs. On a
  developer-mode site, saving the board record rewrites its file. `tests/test_boards_and_tours.py`
  checks the two shipped boards, Care Requests and Church Tasks, which the 'Care Board' and 'Tasks
  Board' shortcuts open.
- **A web form puts the records of its Link fields into the page**, hidden fields included: every
  record on a guest form or with Allow Read On All Link Options, else the records the user owns. So
  a guest form's hidden `church` field is Data, not Link, and a member form does not link to Person
  (`tests/test_portal_members.py` checks both).
- **Frappe 16.50 joins a linked table once for all `link.field` fetches**, so a list view with two
  Links to one doctype shows the first link's title in both columns. Show Data name fields instead,
  as Possible Duplicate does.
- **Never name a field `assigned_to`.** Frappe's `assign_to` writes the assignee's User ID into any
  field with that name and clears it when the assignment goes. Care Request's Person link is
  `caregiver` for that reason.
- **Frappe checks create before `fetch_from` fills `church`.** It also checks write on the record as
  the caller sent it, so it sees neither whose record the link names nor whose record this was. A
  doctype that takes its church from a link calls
  `church_scope.refuse_another_churches_parent(self, "<link>", _("{0} belongs to another church, ..."))`
  in `validate`. When the link changes and the save is not `ignore_permissions`, it refuses unless
  the user may see both the linked record's church and the stored church, and fills `{0}` with the
  refused record's title. Ministry Team Assignment calls it only on insert, because its links are
  set once. `tests/test_church_scope_hygiene.py` fails when a doctype whose `church` has `fetch_from`
  does not call it on that link and is not in `PARENT_GUARD_EXCEPTIONS` with a reason: Communication
  Consent checks every save, because its person is set once; Giving Statement checks its own church,
  because a statement for another church's giver stays in the issuer's church; Possible Duplicate
  checks a change of either person of its pair. Family sets its church in code, so it checks its
  primary contact itself and each new member, and Person checks a changed `family`, so a household
  spans churches only when a user who sees both churches links it.
- **A patch runs in the section of `patches.txt` that lists it.** `[pre_model_sync]` runs on the old
  schema, before Frappe syncs the doctypes, and `[post_model_sync]` runs on the new one. A new patch
  goes in `churchit/patches/v2_0/` and is the last line of its section.
- **Model sync gives every existing row a new column's default before any post_model_sync patch.**
  When that default widens access, move the data in a pre_model_sync patch that syncs the doctype
  itself.
- **Assigning a record shares it.** Frappe's `assign_to` shares a record with an assignee who cannot
  read it, and the Share menu shares on purpose. `church_access.refuse_sharing_outside_the_church`
  (DocShare `validate`) refuses both when the user cannot see the record's church, and refuses
  sharing a church's record with everyone. Assign only users who can see the record's church
  (`church_scope.has_church_access`); an assignment from code to anyone else fails loudly.
- **Frappe's connection counts ignore permissions.** It counts with `get_all`, for every doctype
  asked for, so `churchit.connections.get_open_count` replaces it and counts with `get_list`.
  A connection to a confidential doctype is safe to add for that reason only.
- **User defaults are cached per worker** and lag a write by a request; read the `DefaultValue` row
  directly when a choice must take effect immediately.
- **Hand-edited Workspace, Report and similar JSON is skipped by migrate** unless its `modified`
  timestamp is newer than the row in the database. Bump it to the current time or your edit silently
  does nothing. Never write a future time: a site that imports it then skips every real edit made
  before that time. If a local database row already holds a future stamp, reset that row instead
  (`tests/test_json_hygiene.py` refuses future stamps).
- **An email can carry a print format that is rendered when it is sent.** Pass
  `{"print_format_attachment": 1, "doctype", "name", "print_format"}` in `attachments` to
  `frappe.sendmail`, as `CitGivingStatement.send_by_email` does, so no PDF is made while a row lock is
  held.
- **Frappe imports module folders only for the doctypes in its own `IMPORTABLE_DOCTYPES` list**
  (`frappe/model/sync.py`), which covers Notification but not Letter Head or Email Template. Records
  shipped as JSON beside their module for anything outside that list never reach a site, however
  correct the file; `patches/after_install.create_unsynced_records` seeds those.
- **`get_church()` returns a cached document shared process-wide.** Never mutate and save it; load a
  fresh copy with `frappe.get_doc("Cit Church", get_church().name)`. A save on the cached copy leaves it
  holding a timestamp a rolled-back row no longer has, and the next save fails as stale. After a
  `frappe.db.set_value` on the Church use `frappe.clear_document_cache`, not `clear_cache(doctype=…)`,
  which only clears the meta.
- **A dialog on a portal page shows each field's name.** Every control carries a `.tooltip-content`
  span with its fieldname, and the website CSS hides it only inside a web form body. A
  `frappe.ui.Dialog` sits outside it, so a portal page that opens one adds the
  `.modal .tooltip-content` rule.
- **Email open tracking is added at send time.** Email Queue `message` holds only
  `<!--email_open_check-->`; `SendMailContext.build_message` puts in the image when the Email Account
  has Track Email Status and the queue has a `communication`. A test builds the message the same way
  (`cit_communications/test_open_tracking.py`). A copy that keeps a Communication is queued with
  `redact_message_after_send`, so the queue drops its body once sent; the Communication keeps it.
- **The desk draws field help as HTML.** A placeholder in angle brackets, such as `<name>`, is an
  unknown tag and vanishes. Write it in capitals, such as CHANNEL_ID, and put an example in the
  field's `placeholder`. A description uses only the inline tags in `HELP_TEXT_TAGS`
  (`tests/test_desk_ui_hygiene.py`).
- **A doctype JSON's `fields` list does not follow the form.** `field_order` does, and 31 doctypes
  list their fields in another order. A check or script that reads the layout from JSON sorts by
  `field_order` (`get_fields_in_form_order` in `tests/test_desk_ui_hygiene.py`).
- **A shortcut cannot open the Map view in place.** Workspace Shortcut `doc_view` has no Map option,
  and `frappe.utils.generate_route` sends any other value to the doctype's default view. A Sidebar
  URL item, and a URL shortcut too, opens in a new tab. The People workspace therefore opens the
  Address map with a URL shortcut to `/desk/people/address/view/map`. The `people` part keeps the
  People sidebar in the new tab only because that sidebar lists Address (Data, Addresses). Without
  the listing, the desk switches to Frappe's Contacts sidebar. Do not set `default_view` Map on
  Address, because ERPNext shares the doctype.
- **The search bar checks each hit with `frappe.has_permission`, not with
  `permission_query_conditions`.** A doctype whose access rule lives only in query conditions needs
  a matching `has_permission` hook before it is searched; Person and Family have both. A save only
  queues its search row, and Frappe writes the queue every 15 minutes. `frappe.db.set_value` skips
  the index, so after one on a searched field call `privacy.refresh_search_row`, as anonymizing
  does. The index `__global_search` is a MyISAM table: a rollback does not undo it. So if Remove
  Personal Data fails and rolls back, the person keeps their data but has no search row, and Frappe's
  own save has queued the anonymized one, until the person's next save. It does not wait for the
  commit, because a write after the commit breaks a following `sql_ddl`. A test deletes the rows it
  made (`test_global_search.forget_search_rows`). MariaDB indexes only whole
  words of 4 letters or more (`ft_min_word_len`).
- **A changed `_list.js` of an existing doctype shows only after `clear-cache` or a migrate.**
  Frappe keeps the list script in the doctype meta.
- **A tree with exactly one top-level record draws it as the root by its ID, not its title**
  (`treeview.js get_root`). So `cit_location_tree.js` sets `get_tree_root` off and roots the tree
  at 'All Locations' (`root_value` "", the top level of the default `get_children`).
- **A Single shows no `placeholder` on a Data, Link, Dynamic Link, Password, Select or Read Only
  field.** In Frappe 16.54 `ControlData.set_input_attributes` returns early on a Single before it
  sets the placeholder. On a settings doctype, put a short example in the help instead.

On Frappe 17 (the Flow bench) also:

- Error, Access, Activity Log and Route History live in a log database. `frappe.db` cannot read or
  delete them, a rollback does not undo them, and `get_all` returns 20 rows unless you pass a limit.
  Delete them with `utils.delete_history`, and in tests with `tests.helpers.pop_logs`.
- An Expression autoname reads YY, MM, DD, WW, JJJ or YYYY before `-.####` as a date. Do not start a
  series prefix with one of them (`CitMeetingMinutes.autoname` keeps `MM-`).
- A File that an Attach field still names cannot be deleted. Pass `force=True` only when you replace
  the field in the same step.
- `frappe.client.get` leaves out empty fields. Read a result with `.get()`.
- `church_scope.get_transaction_cached(doctype, key, compute)` keeps a value in
  `frappe.db.value_cache[doctype]`. Frappe empties that cache on each save, delete or set_value of the
  doctype and at each commit or rollback. `root_church`, `session_person` and
  `pages.get_members_only_pages` use it. Use it, not `request_cache`, for a read that a save in the
  same request must refresh. A raw SQL write does not empty it.
- Every GET whitelisted method also allows QUERY. Compare allowed methods without QUERY.
- A fake request needs `after_response` (`frappe._dict(method=..., headers={},
  after_response=CallbackManager())`): the log database queues its closing there.
- Letter Head is a synced standard record with mandatory `letter_head_for` and `standard`.

## Testing

While you work, run only the tests that your change can break. Run the whole suite once, before you
push or open a pull request. It takes more than 15 minutes, and CI does not run it.

- **While you work**, run the test module of each file that you changed (`bench --site <site>
  run-tests --module churchit.cit_people.doctype.cit_person.test_cit_person`), and the hygiene tests that
  [checklist.md](.claude/skills/churchit-contributing/checklist.md) names for each kind of change you
  made. `--module` takes one module per run. `--module-def "Cit People"` runs the doctype tests of
  one module.
- **Before you push**, run `bench --site <test-site> run-tests --app churchit` on a test site that
  you migrated first. Do not wait for it: run it in the background and keep working. A test can fail
  because you edited its code during the run. Run that module again by itself before you fix it.

- The suite is **destructive on a site you care about**. `TestSampleDataRoundTrip` deletes the
  sample data and creates it again, and the site keeps the result. Restore with
  `churchit.setup.sample_data.create_sample_data()`, which is idempotent, or run single modules while
  developing.
- **`delete_sample_data` removes every sample record.** A new sample doctype needs a delete step (all
  rows, or a filter for a shared lookup such as Skill), and a value the load sets on an existing
  record (the Church, Website Settings) needs its undo. Insert a record that fires a Notification or
  starts a follow-up card inside `_as_quiet_import`, as the sample check-ins are. `TestSampleDataRoundTrip`
  fails when a load and a delete change a table's row count, a Series counter, a Singles value or a
  field of the Church. It loads with an outgoing Email Account, so the emails the load queues count too.
  For each doctype the delete empties, `_clear_history` also deletes every row that refers to its
  records (the tables in `_HISTORY`, Communications, ToDos, Files, Email Queue), a church's own included,
  because the emptied Series gives the next record an old name. Add a new Frappe table that stores a
  doctype and a name to `_HISTORY`.
- Tests must set `frappe.local.form_dict`, never `frappe.form_dict`, which replaces the proxy for the
  rest of the process and breaks later tests.
- Use `churchit/tests/helpers.py`: `ensure_root_church`, `make_branch`, `set_multi_church` and
  `force_single_church` put the site into a known mode inside the test transaction. Never look up the
  church with `frappe.db.get_value("Cit Church", {}, ...)`; a site may hold branches.
- Make the records that a class shares once, in `setUpClass`. When its tests change them, extend
  `RollbackEachTest`: it rolls each test back to a savepoint and drops the caches the test changed. Do
  not use it for a test that writes a file, because the rollback removes the File record and leaves
  the file on disk.
- Call `frappe.clear_cache()` at most once per test class, never per test or in code that runs on every
  save. It drops the metadata of every doctype, and rebuilding that metadata is the slowest part of
  the suite. Clear only the doctype or document that changed.
- Frappe keeps a new record's defaults in `frappe.local.new_doc_templates` until the request ends, so
  a test that changes a default pops it.
- `churchit/tests/test_church_permissions.py` is where scoping behaviour is proved. Add to it when
  you add a surface that reads church data. `make_two_churches()` and `assert_scoped()` in
  `churchit/tests/helpers.py` make that two lines:

  ```python
  root, branch_a, branch_b = make_two_churches()
  assert_scoped(self, "Cit Prayer Request", manager_a, request_in_a, request_in_b)
  ```
- Run `ruff format` only on the files you changed; the pinned version reformats older files.
- A test that sets a site default (`country`) restores it with `addClassCleanup`; the test site may
  have none. A test that calls Frappe's `get_open_count` resets `frappe.db.set_execution_timeout(0)`,
  because it limits the session to 1 second and later tests share the connection.
- Frappe saves no Version row while tests run: `Document.save` sets `ignore_version` from
  `frappe.in_test`. A test that needs the change history saves with `ignore_version=False`.
- Sample birthdays and anniversaries use `_this_week_in`, which keeps the date inside the current
  week (`query.this_week`, from the site's first day of the week). Pass a leap year, so a Feb 29 in
  this week exists in it. Do not use a plain
  day offset for a 'this week' record.

## Desk navigation

The Apps screen shows one Churchit tile (`add_to_apps_screen` in `hooks.py`), but a desk user opens
Summary after login: `cit_summary/home.land_on_summary` sets their Default Workspace when they
first become a desk user, and leaves a choice they make later alone. Only a user with one of
Summary's roles gets it, so an ERPNext accountant on a shared site does not land on a page they
cannot open. A desk user with no Default
Workspace opens Summary too, because each staff role's home page is `/desk/summary`
(`fixtures/role.json`). Church Check-In and Church Follow-up cannot open Summary, so their home pages are
`/desk/check-in` and `/desk/cit-follow-up-card`. No role's home page may take a desk user out of the desk,
where Frappe runs the setup wizard (Frappe turns `/me` into the desk for them): Administrator and the
setup wizard's first user hold every role, and Frappe opens the home page of whichever role it reads
first. So Church Check-In Kiosk has no home page, and the kiosk device opens `/check-in-kiosk` itself
(`test_home`). The Churchit tile on the Apps screen is only for desk users
(`has_permission` is `frappe.permissions.is_system_user`): Frappe sends a Website User who signs in to the
route of their only app tile before their role's home page, so a member would land on Summary and get
"Not Permitted". The `ModuleShortcuts` block at the top of Summary draws a tile for each
entry of the user's dock, so it hides what the dock hides. A Frappe page that no churchit sidebar
lists opens in Framework, so `add_return_to_framework_dock` (after install and every migrate) puts
a Churchit entry first on the site's arrangement of Framework's rail. A saved arrangement is the
whole rail, so it also names every Framework entry. Inside the app, the dock on
the left lists the modules (`churchit/dock/churchit/churchit.json`), and each module has one sidebar
(`churchit/<module>/sidebar/`). Three rules fail silently, so
`churchit/tests/test_navigation_hygiene.py` checks them:

- **The dock must name every sidebar.** A sidebar the dock leaves out opens by URL only.
- **One sidebar per module.** The desk opens a workspace in the first sidebar of the workspace's
  module, so a second sidebar in one module shows the wrong one. A new dock entry needs its own
  module, the way Summary and Help have theirs.
- **A sidebar opens on a workspace of its own module.** A module opens on the first link of its
  sidebar, and a workspace of another module switches the sidebar on arrival.

Edit a sidebar or the dock on a developer-mode site, from the desk or with `doc.save()`. Frappe
writes the file itself. Churchit Features hides a disabled module through the site's own layer of the
dock and each user's (`Dock` rows with `standard` off), never through the files.

A saved arrangement of the dock keeps its own row order, so a new order in
`churchit/dock/churchit/churchit.json` does not reach a site that has one. Churchit Features saves the
site's arrangement when it hides a module. Change the shipped order together with a v2_0 patch that
reorders the site's arrangement when its rows are still in the previous shipped order.
Leave users' own arrangements alone.

## Onboarding steps and form tours

A module's `Module Onboarding` is the checklist a new church works through, and each step carries a
`Form Tour` explaining the fields the form does not explain by itself. These things fail silently,
so `churchit/tests/test_onboarding_hygiene.py` checks them rather than leaving them to review:

- **An onboarding is rendered only from an `onboarding` block in a workspace.** Frappe 16.50
  removed the sidebar panel, so an onboarding that no workspace's `content` names never shows. Put
  `{"id": "<10 characters>", "type": "onboarding", "data": {"onboarding_name": "<name>", "col": 12}}`
  on a workspace of the onboarding's own module. The block disappears when every required step is
  done or skipped (a Create Entry step counts as done once a record exists). Dismiss hides it for
  24 hours in that browser only. No onboarding shows until the setup wizard turns on Enable
  Onboarding in System Settings. A site that customized a workspace layout in the desk keeps its
  own snapshot (Custom Workspace), so it does not receive new blocks and does not follow relabelled
  rows.
- **Only two step actions start the tour.** `Create Entry` for a normal doctype and
  `Show Form Tour` for a Single, which routes to the settings page and then starts the tour.
  `Go to Page` and `Update Settings` both route to the form and ignore `form_tour` entirely, so a
  tour on either is dead configuration. Use `Go to Page` only for a step that has no form, the way
  `Sample Data` does, or to open a list. Do not put a record name in a step path: the root church can
  be renamed and a branch manager cannot open it, so `Church` opens the Church list (`cit-church`).
- **A `Create Entry` step needs `Show Full Form`.** Without it the widget opens quick entry, which
  runs no tour.
- **A tour step names a fieldname, not a label.** Rename or hide the field and the tour stalls with
  no error. Point tours at fields the user can see. A field is not drawn when it is `hidden` (the
  `church` field included) or sits in a hidden tab, section or column. A field is also absent on a
  single-church site, which is most sites, when its `depends_on`, or the `depends_on` of its tab,
  section or column, is the multi-church switch (`test_onboarding_hygiene` checks this).
- **Tour steps follow the order of the form.** A step that sits above the previous one makes the
  user look back up the form. Reorder the steps when you move fields
  (`test_tour_steps_follow_the_order_of_the_form`).
- **A tour that saves asks for every field the user must type.** A tour with Save on Complete has a
  step on each mandatory field that has no default and is not hidden, read only or fetched, or the
  save fails with Missing Fields (`test_a_tour_that_saves_asks_for_every_required_field`). Give the
  step a next condition such as `eval: doc.<field>`.
- **Descriptions are plain words.** Onboarding step, tour step and doctype descriptions have no
  backticks: the desk shows one as a typed character in a tour and as code in a step
  (`test_descriptions_use_plain_words_without_code_marks`).
- **One script adds 'Take the Tour'.** `public/js/help_icon_on_form.js` puts it in the '...' menu of
  every form that has a standard Form Tour, found by the tour's `reference_doctype`, because a tour
  name can differ from its doctype (Budget, Email Account Setup). Frappe 16.54 lists no tours at
  boot, so the script asks once per page load. Do not add a menu item for a tour in a doctype's own
  script, and give a doctype one tour (`tests/test_boards_and_tours.py`). Set `include_name_field`
  only for a doctype named by Prompt: on a doctype named by a field, the hidden name field leaves
  the tour with nothing to show at its first step
  (`test_a_tour_asks_for_a_name_only_where_the_form_has_a_name_field`). A tour step that points at a
  field behind `depends_on` stalls the tour when the user does not tick the switch. Put the hint in
  the step of the switch instead (Email Account Setup).

`Onboarding Step` carries no `module` field. A step belongs to the module folder it ships in, and its
name is global across every app, so name it after the doctype and do not prefix it.

## Desk lists and forms

Every module's lists, forms, sidebars and workspaces follow the same rules, so a secretary who knows
one module knows them all. Use a Frappe setting first. Use a form script or a hook only when no
setting does the job, and give the reason in the change. Most rules have a ratchet check: a test
with a list of today's exceptions. When you fix an exception, delete it from the list. The check
fails on a new violation and on an exception that is no longer needed, so the lists only get
shorter. The value of an exception is the reason it stays. Every ratchet uses
`assert_list_ratchet` in `tests/test_desk_ui_hygiene.py`.

### Lists

- Show the title, a status pill and 4 fields that answer the list's question. Up to 2 more fields
  can follow, so 6 `in_list_view` fields at most (`test_list_columns_stay_within_the_budget`). A
  phone shows 2 field columns. With a status pill these are fields 1 and 2. Without a pill they are
  fields 2 and 3, because Frappe draws columns 4 and 5 of the row (`ListView.get_left_html`), so the
  first field never shows on a phone: Person Note hides its Category there. On a list with no pill,
  put the field that matters least first. List columns follow the form's `field_order`: to move a
  column up, move the field up the form. A hidden field in the header section is fine.
- No Text, Small Text, Long Text, Text Editor, HTML Editor, Markdown Editor, Code, Table, Table
  MultiSelect or Geolocation column (`test_lists_have_no_text_columns`). No Link column whose
  `fetch_from` fills the title, because the subject shows it. The desk leaves the title field itself
  out of the field columns, so its `in_list_view` flag adds no column, but the budget still counts
  it (`test_lists_never_repeat_the_title`).
- A list that draws 6 columns or more on a desktop (the subject, the status pill, the field columns
  and the ID) sets `"width": "220px"` on its title field. Frappe squeezes every column to fit the
  screen, so a wide list cuts each title to a few letters. With the width, the title stays whole and
  the list scrolls sideways to the last columns. Memory Session has no title field, so its ID subject
  takes no width (`test_wide_lists_give_the_title_a_width`).
- 4 `in_standard_filter` fields at most. Frappe adds the title filter by itself. A multi-church site
  also shows the church and sharing filters, and the budget does not count them. A Check filter
  finds only ticked records, so use one only when ticked is what users look for, such as Publish or
  Bookable (`test_list_filters_stay_within_the_budget`).
- A doctype with a `title_field` hides its ID: set `hide_name_column` and `hide_name_filter` in
  `<doctype>_list.js`. Staff quote the number of a Collection, Expense, Fund Transfer, Online
  Donation, Counseling Case, Asset and Bible Translation, so these keep the ID. Room Booking
  hides the ID column but keeps the ID filter, because the setup sheet prints the BK number
  (`test_lists_with_a_title_hide_the_id`). Address keeps its ID column too, because the ID (address
  title and type) says whose address it is, and hiding it would need a list script that also changes
  ERPNext's Address list. A list that starts with an ID or a hash gets a title field.
- A title field adds its own filter box, so do not also set `in_standard_filter` on the Link that
  fills the title (Background Check, Authorized Pickup, Pickup Restriction and Person Note have a
  Link and a `*_name` title). A lookup named by one field (autoname `field:`) sets `title_field` to
  that field, so its column and filter read 'Type' or 'Skill', not 'ID'.
- A print format or a notification of a doctype that hides its ID shows the title, not `doc.name`
  (`test_prints_and_notifications_never_quote_a_hidden_id`).

### Status colors

A field named `status` gets its colors from the DocType `states`. They show in the list, the form
header and quick lists with no script. A status that other fields decide (dates, checkboxes), or a
status field with another name such as Person `membership_status`, gets a `get_indicator` in
`<doctype>_list.js`. Care Assignment shows Upcoming (blue, before Start Date), Current (green) or
Ended (gray, after End Date) this way, and Pickup Restriction shows Active or Ended from Valid
Until. A click on the pill saves one filter, and one filter cannot
say 'no end date, or an end date in the future'. So Ended is `end_date,is,set|end_date,<,Today` (a
plain `<` also matches an empty date, because Frappe compares `ifnull(date, '0001-01-01')`), and
Current or Active selects only the records with no end date. Each state title must be an option of
the field. For a Link status (Group,
Missionary, Prayer Request) the options are the records the app seeds, so a renamed status record
loses its color. `test_every_status_has_a_color` and
`test_every_state_title_is_an_option_of_its_field` check this. Take the color from this table:

| Color | Meaning | Examples |
| --- | --- | --- |
| Orange | Waiting for staff | Requested, Pending, New, Planned, Open |
| Yellow | In review | Triaged, Reviewed |
| Blue | Under way, or for information | In Progress, Scheduled, Letter Issued, Intake, Published |
| Green | Good result, still current | Active, Approved, Confirmed, Paid, Resolved, Completed, Given, Done |
| Red | Blocked, failed or refused | Conflict, Failed, Needs Review, Declined, Withdrawn, Overdrawn, Unbalanced |
| Purple | Set aside or passed on | Waitlisted, Referred, Blocked, Refunded |
| Gray | Finished or off | Closed, Cancelled, Denied, Inactive, Ended, Spam, Skipped, Draft |

### Sort, default filters and saved list settings

- Sort dated records by their own date, newest first. Sort a work queue by due date, soonest first,
  and a directory by name. Never sort by `modified`, except on a log
  (`test_lists_never_sort_by_modified`).
- `frappe.get_list` with no `order_by` sorts by the doctype's `sort_field`, so a page that reads
  records that way changes order with the list. The Beliefs page lists beliefs as the Belief list
  does: by `creation`, oldest first, which is the order a church writes its statement of faith. This
  is the one list that is not newest first or by name.
- A work queue opens on its own filter, set as `filters` in `listview_settings`. Care Request
  (unfinished), Group Join Request (Requested), Follow-up Card (Open), Task (not Completed)
  and Room Booking (not Denied or Cancelled) do this today. Room Booking does not filter on
  Requested, because its calendar view starts with the same `filters` and the calendar would lose
  the approved bookings; the Booking Requests report is its queue, and the Operations tile of that
  name opens the plain Report view (`doc_view` "Report Builder") with the same filter, so no filter
  lands on the List or Calendar view. The field of that filter is not
  also a standard filter: Frappe keeps the default filter and adds the standard filter on top, so
  Care Request with Status = Resolved would be empty. The status pill (a click replaces the default
  filter) and the Filters popover cover it (`test_default_list_filters_are_not_standard_filters`).
  An `=` filter is the exception: Frappe puts it in the standard filter box, where the user changes
  or clears it. The Person list opens on Status = Active this way.
- Frappe saves each user's last filters and sort on every list they open, and these win over
  `sort_field` and the `listview_settings` filters. An empty saved filter list wins too. So a change
  to a list's columns, filters or sort ships a v2_0 patch that calls
  `churchit.user_settings.clear_list_filters_and_sort` with those doctypes, and the release note
  says that saved filters and sorts on those lists were reset. A patch runs once on a site, so add a
  new patch for each change and never extend an old one. The patch keeps each user's Report view,
  Kanban and Calendar settings, saved filter layouts and grid columns.
- A church's own List Settings and Customize Form changes are site Property Setters and a List View
  Settings record. On that site they win over the app's list and form changes, and a patch never
  deletes them. A List View Settings record shows only the columns it names, so a new list column
  does not show. A System Manager who drags a column wider also saves one. A church field added
  with Customize Form saves the whole field order, so the form keeps the old order. The
  release note gives the reset: for a list, List Settings, '+ Add / Remove Fields', Reset Fields;
  for a form, Customize Form, Actions, Reset Layout. Never advise Reset All Customizations: it
  deletes the church's own fields and leaves the List View Settings record.

### Search and preview

- `search_fields` holds 2 or 3 fields that tell records with the same title apart. Person has 5,
  because its link search (`search_people`) reads every search field, in this order: primary
  phone, envelope number, nickname, previous last name, middle name
  (`test_search_fields_stay_short`). No rich text, and no Link to an autonumbered doctype, because
  the dropdown then shows raw IDs (`test_search_fields_hold_no_rich_text_or_raw_ids`).
- A doctype that other forms link to sets `show_preview_popup` with 3 to 6 `in_preview` fields. A
  small lookup may have fewer, but never none: with no `in_preview` field Frappe previews every
  required field. There is no preview on Counseling Case, Care Request, Person Note or Background
  Check (`test_previews_need_the_popup_and_skip_private_records`). No Geolocation, Check, rich text
  or Dynamic Link field in a preview (`test_previews_show_only_short_facts`).
- An Event Link lists the events from today on, soonest first, and then the past ones, latest
  first (`cit_ministries/search.search_events`, the `Cit Event` entry of `standard_queries`). It
  reads with `frappe.get_list`, so the user's church and the field's filters apply.
- Ctrl+K indexes only the title field (`title_field`, permlevel 0) of the doctypes in
  `global_search_doctypes` (`hooks.py`): never `show_name_in_global_search`, never a second name
  field such as a nickname, and never a record about one person's care, prayer or history
  (`privacy.PERSONAL_DOCTYPES`, `RECORDS_ABOUT_THE_PERSON`, Prayer) (`test_global_search`). A new
  searched doctype sets `in_global_search` on its title field and joins the hook with the next
  `index`. Frappe reads the hook only in the setup wizard, so the same change adds a new v2_0 patch
  that calls `add_to_global_search` with only the new doctypes; never pass it every searched
  doctype, because a church may have taken rows out on purpose. A new Person
  field that holds personal data goes in `privacy.PERSONAL_FIELDS`, so that Remove Personal Data
  clears it and rewrites the search row. After a `frappe.db.set_value` on a searched field, call
  `privacy.refresh_search_row`.

### Forms

- The first tab is 'Details', with about 15 visible inputs and the main grid of a typical record.
  Its first section has no label. Add a tab when the form has 2 or more separate jobs, or when
  Details is longer than about 2 screens at 1440x1000. 5 content tabs at most. A later tab is a noun
  of 1 or 2 words that the Manual also uses, with the fieldname `<noun>_tab`, and never 'Other',
  'More', 'Misc' or 'Advanced'. 'Connections' (`show_dashboard`) comes after the content tabs, and
  'Church Fields' is last. Singles are exempt from the Details rule
  (`test_tabs_follow_the_naming_rules`). Frappe puts its own Details tab ahead of fields that sit in
  no tab. The check does not look at where Connections sits.
- Put the sections in this order: who or what, when and where, status, the content (text or the main
  grid), then the optional sections. Safety fields (allergies, emergency contacts, pickup rules) sit
  directly under the header.
- A collapsible section has a label that names its content and a `collapsible_depends_on` that opens
  it when it holds something staff typed or must act on. A section of routine system values (gateway
  references, print toggles, maps) may stay closed: add it to `ROUTINE_COLLAPSED` with the reason,
  and give it a one-line description of what it holds
  (`test_collapsible_sections_open_when_they_hold_data`).
- Use `depends_on` only when a field cannot apply, and never on a section that a form tour points
  into. Empty read-only fields hide by themselves.
- Help never repeats the label (`test_help_never_repeats_the_label`). Inline help is 80 characters
  at most. For longer help, set `show_description_on_click` (the (i) icon). Section Break and Table
  help cannot hide, so it is 120 characters at most (`test_long_help_sits_behind_the_info_icon`).
  Put an example in `placeholder`.
- A Text, Long Text, Text Editor, HTML Editor, Markdown Editor or Code field on the first tab sets
  `max_height`, such as 12rem. Small Text is left out, because its box is only 150px
  (`test_first_tab_text_fields_have_a_max_height`). A Text Editor draws a 300px editor inside its
  box, so give it a `max_height` of 20rem or more. A smaller cap puts a scrolling box around a
  scrolling editor and cuts off the bottom of the editor.
- A form has 2 top-level custom buttons at most. Record actions go in the 'Actions' group and
  reports about the record in 'View' (the group argument of `add_custom_button`). Tours and rare or
  destructive items go in the '...' menu. Hide a button that cannot work yet.
- Group the Connections links. A group label never repeats a section label of the same form.
- Refuse a person on two rows of one table with `cit_people/repeated_rows.refuse_repeated_people`
  ("Row {0}: {1} is already in row {2}."). Refuse an end before its start, and other impossible
  pairs, only when a field of the pair changes in this save (`has_value_changed`), so a stored bad
  value does not block other edits or the app's own saves (Event, Fund, Missionary, Care Request,
  Meeting Minutes, and the Person dates in `cit_people/date_rules.py`). A money record warns, and
  still saves, when its date is more than 30 days ahead or more than a year back
  (`cit_collection.warn_of_unlikely_date`).
- Set `allow_rename` to 0 on a record whose ID is printed or sent (Collection, Expense, Fund Transfer,
  Giving Statement, Pledge, Alms Request, Event, Event Sign-Up). Person and Family keep
  `allow_rename` 1 for Merge Into, and their form scripts set `frm.meta.allow_rename = 0` to hide Rename.
  Church keeps it 1 for Frappe's own merge. All three refuse every other rename in `before_rename`
  (`cit_people/merge.refuse_all_but_a_merge`).
- An ID that another app holds, such as the ID of a church, never comes back. With a series in the
  DocType, Frappe gives the last number to the next record after a delete. So name the record in the
  controller's `autoname()` and leave Auto Name empty (`CitChurch.autoname`).
- Set `track_changes` on documents that staff edit, and `ignore_version` on automatic saves, but not
  on Counseling Case or Person Note: a Version row keeps the old text of a changed or deleted note,
  and a counselor who deletes a note expects it gone. Never set `timeline_field`, which shows nothing in Frappe 16.54 (`test_doctypes_set_no_timeline_field`).
  `track_views` stays on Person and Prayer Request only, where the 'viewed' rows are an audit of who
  read the record (`test_track_views_only_where_an_audit_is_needed`). A tracked doctype that links
  to a Person must lose that person's name and email from its Version rows when Remove Personal
  Data runs (`test_tracked_records_about_a_person_are_forgotten_with_them`). A Version row shows a
  changed Link to a Person as the person's name, not the ID. A record about one person goes in
  `privacy.RECORDS_ABOUT_THE_PERSON`, and anonymizing deletes its history. Any other tracked record
  that names the person keeps its history, and anonymizing writes Anonymized for their name and
  removes their email in it (`privacy.scrub_history`). Such a doctype needs a
  `PERSON_HISTORY_EXCEPTIONS` line that says so. A gap line there is a leak still to close in
  `cit_people/privacy.py`. Reword or delete the line when you close the leak
  (`cit_people/test_privacy_history.py` checks the lines by behavior).

### Child grids

Every `in_list_view` field of a child table sets `columns` from 1 to 12, which Frappe 16.54 draws as
60 to 600px. The column that identifies the row comes first and is the widest. A grid shows 5
columns at most and no Text, Long Text, Text Editor, HTML Editor, Markdown Editor or Code column. A
Check column has width 1 and a short label with no '?'. The value staff enter or read most (Amount
on Donation) stays in the first 300px, so it shows on a tablet. Show warning flags in the grid, such
as `is_bounced` on Email Address and `is_returned_mail` on Postal Address. A user's saved grid
columns win over these settings for that user (`test_grids_set_their_column_widths`). A child table
that only a Table MultiSelect uses has no grid, so these rules skip it.

### Sidebars and workspaces

These add to the rules in "Desk navigation".

- A sidebar starts with 'Home'. A module with a manual puts 'Manual' right under it, so users find
  the manual in the same place in every module (`test_the_manual_is_right_under_home`). Then come
  the daily items, 5 to 8 rows after 'Home' in all, each with its own icon, then folders. A
  folder is a Section Break with `indent`, `collapsible`, `keep_closed` and an icon. Its items set
  `child` and have no icon
  (`test_sections_are_closed_folders_with_icons_and_their_items_are_children`). Reports go at the
  end of their feature folder, and 'Setup' and 'Data' are closed folders at the end. With its
  folders closed, a sidebar shows 16 rows or fewer. A heading that stays open, such as Needs
  Attention on Summary, goes in `OPEN_SECTIONS` with the reason. A folder label differs from the
  label of every item above it in the sidebar. Frappe opens the folder of the active item by the
  first item with the folder's label, so a top-level 'Funds' link keeps the 'Funds' folder closed on
  arrival (`test_no_folder_shares_its_label_with_an_earlier_item`). A module with few pages (Study,
  Missions, Foundations and Web Site) lists its pages and reports at the top and has at most a Setup
  folder. Help lists each module's manual as an item, with the icon that the module has in the dock.
- A label is 24 characters at most, so the sidebar does not cut it off
  (`test_labels_fit_the_sidebar`). A report entry may use the full report name when `LONG_LABELS` lists it with the reason. Every icon exists in a sprite that the desk loads
  (`test_every_icon_is_in_a_sprite_the_desk_loads`): sidebar items, sidebar header icons and dock
  icons. The desk loads Lucide from `lucide/icons.svg`, not from the older
  `public/icons/lucide.svg`, so an icon that is only in the old file, such as `book-marked`, draws
  nothing.
- Set `is_default_module` only on a Frappe doctype that churchit users need, and only once across
  all of churchit's sidebars. On a site with ERPNext, the claim sends that doctype to churchit's
  sidebar for every user. Two claims are settled by install order, and nothing tells you
  (`test_no_doctype_is_claimed_by_two_sidebar_items`). The Settings sidebar claims User, Role
  Profile and Data Import, and no other churchit sidebar item claims a doctype.
- Never add a URL item for a desk route, because Frappe opens every URL item in a new tab. A
  filtered list is a standard Report Builder report, because a filtered sidebar link saves its
  filters onto the plain list. A calendar is a workspace shortcut with `doc_view` Calendar
  (`test_no_url_item_opens_a_desk_route`). Frappe has no Map `doc_view`, so a map is a URL shortcut
  (see "Frappe behaviours worth knowing").
- A standard Report Builder report leaves the List view alone, but Frappe saves its filters as the
  doctype's plain Report view settings (`ListView.before_render`), so the Report view in the view
  switcher opens with them later. Report Builder filters cannot say 'before today': `<` with 'Today'
  compares text. The Report view keeps the first `order_by` key and adds the ID in the same
  direction (not for `name`, `creation` or `modified`), so write `order_by` that way, such as
  `` `tabCit Event`.`start_date` asc, `tabCit Event`.`name` asc ``. Another `order_by` shows 'Not
  Saved' each time the report opens. The Report view returns the filters that are not standard
  filter boxes first, then the standard boxes in field order, and shows 'Not Saved' when the saved
  order differs. A condition fills a box when its field is the title or an `in_standard_filter`
  field and it is `=` (or `like` on a non-Link), but not `= 0` on a Check. So save the `=`
  conditions on such fields last. Save a docstatus value as text, such as "0", because the filter
  box drops the number 0 and the report would list every record. A doctype with no `status` field
  also needs `docstatus` in `column_widths`. `cit_setup/test_queue_reports.py` runs every
  standard Report Builder report, so a renamed field breaks the test and not the queue. It checks
  the order and the text, and that a Report shortcut to a Report Builder report names the report's
  doctype in `report_ref_doctype`, which the desk builds the route from.
- A module workspace has, in this order: the verse, the onboarding, shortcuts, number cards (6 at
  most) and 1 to 4 charts. Up to 6 shortcuts are attention shortcuts, which open a list, a calendar
  or a report of the work that waits. Up to 3 more open a page of the module, such as the Rolodex,
  the Check-In Station or a map (a Page or URL shortcut). It has no link cards and no quick lists,
  because the sidebar is the menu (`test_module_workspaces_show_blocks_in_the_standard_order`,
  `test_module_workspaces_stay_within_their_caps`, `test_module_workspaces_have_no_link_cards`,
  `test_module_workspaces_have_no_quick_lists`).
  Summary keeps its own order: verse, module grid, onboarding, Needs Attention, At a Glance, Trends.
- A shortcut color comes from Frappe's color list: Red for urgent or overdue, Orange for waiting,
  Blue for information (`test_shortcut_colors_come_from_frappes_list`). A count shortcut saves its
  filter onto the list, so give a count only to a queue whose filter is the list's own default
  filter. A queue with no default filter gets one first
  (`test_count_shortcuts_use_the_lists_default_filter`). Summary's My Assignments is the exception:
  ToDo is Frappe's list, and a report cannot filter on the current user. Never put a count on
  Person or Family, because the count includes every church
  (`test_people_and_families_have_no_count_shortcut`). A calendar is a URL shortcut, such as
  Summary's Church Calendar to `/desk/cit-event/view/calendar`, which opens in a new tab with no
  count. A DocType shortcut always shows a count and saves its filter onto the calendar, which then
  hides the other weeks until the user clears it (`test_no_doctype_shortcut_opens_a_calendar`). A
  `stats_filter` may use `frappe.session.user`. Write a relative date as `Timespan`, such as 'next 7
  days', not as a `frappe.datetime` call, because a saved filter keeps the date it was saved with
  (`test_conditions_with_javascript_dates_are_read` reads both).
- Color a number card only when it asks for action. Set `show_percentage_stats` only on a running
  total, such as all giving or all expenses. Frappe repeats the card's filter with `creation`
  before one interval ago and compares the two totals, so the figure means nothing on a card with a
  date window, such as the collections of the last 7 days, or on a plain inventory count.
- A click on a Document Type number card puts the card's filter on the list it opens, and the list
  saves it, as for a count shortcut. So a card on a workspace has no filter, or the list's own
  default filter (`test_number_cards_use_the_lists_default_filter`). A filtered figure, such as the
  giving of this month, is a Custom card over a saved Report Builder list: its method calls
  `dashboard.total_of_saved_list`, which counts or sums what the list shows and opens that list, as
  Summary's At a Glance cards do. A Report card cannot help: `query_report.run` returns nothing for
  a Report Builder report.
- Each dock entry has its own Lucide icon, and the dock lists the modules in order of weekly use.

### Frappe features that churchit does not use

- Fold, because it does not work in a tabbed form.
- DocType Layout, because it is a second layout to keep and a sidebar cannot open it.
- List View Settings and List Filter layouts as defaults, because they cannot be the default for
  every user.
- DocType Actions, because they have no condition. Use `add_custom_button`.
- New Custom HTML Blocks. The `ModuleShortcuts` block on Summary stays.

### Before and after screenshots

Each change to a list, form, sidebar or workspace also updates the Manual, moves the form tour steps
into the new field order (`test_tour_steps_follow_the_order_of_the_form`), bumps `modified` in each
JSON file you edit by hand, and gets before and after screenshots:

1. On the dev site (`churchit.localhost`, which has the sample data), clear the saved filters and
   sort of the lists you change. Run `clear_list_filters_and_sort` in a console and commit.
2. Pick one sample record for each form, and use the same records for both sets of shots.
3. Take the before shots as `sarah.hebron@example.com` with the run-churchit driver
   (`.claude/skills/run-churchit/driver.py`). Take each page at 1440x1000 (`viewport 1440 1000`
   before `nav`) and again with `--device mobile` (390x844). Name them `<page>-desktop` and
   `<page>-mobile`.
4. Make the change and migrate. Take the after shots of the same pages and records in the same way.
5. Delete each record that you made for the shots.

## Documentation obligations

The manuals are the in-app user documentation, not developer notes. Update the matching manual in
the same change as any user-facing behaviour. `Manual: Foundations` holds the multi-church
explanation.

Write a manual in Markdown under `manual/`, never in the workspace JSON. Each folder is one manual:
`README.md` holds the intro, with front matter that names the `workspace` JSON it builds and the
`desk_title`, and each other file is one feature, with the front matter `title`, `emoji` and
`sidebar_position`. `manual/help/` builds the Help workspace. `python docs/build_manuals.py` (the
pre-commit hook runs it) writes the `Manual: <Module>` workspace JSON through
`churchit/manual_sources.py` and moves `modified` to now only when the text changed. Then migrate.
`test_manual_hygiene` and the `build-docs` workflow fail when the JSON is out of date. Frappe Wiki's GitHub Sync reads the same
folder for the online manual, with the sidebar in `manual/.wiki.json`, so use plain Markdown and the
wiki's callouts, and put text with `<`, `>` or `&amp;` in backticks. The online manual is that wiki at
`https://docs.churchit.app/manual`, where `manual/<folder>/<page>.md` is at `/manual/<folder>/<page>`.
churchit.app does not hold the manual: its pages link to the wiki. `churchit/ai/manual_knowledge.py`
gives the pages to Flow as the Churchit Manual knowledge.

Write the manuals for a church volunteer or secretary, not for a developer. Say what to click and
what happens, name the doctype the way its form does (an Event Sign-Up, not a "registration record"), and keep
one name for one thing across every manual. Explain a term the first time a manual uses it. Leave
class names, hook names, field types and file paths out: they belong in this file or in a docstring.
Link a manual to itself like a wiki: the first mention of another feature on a page, and each "see
...", links that feature's page with a relative path, such as `[Groups](../people/group.md)` or
`[Send Details Link](member-portal.md#send-details-link)`. The anchor is the wiki's id of a `##`
heading: lower case, spaces as hyphens, other punctuation dropped. Never link a site path such as
`/desk/cit-person` or `/calendar`: the wiki is a site of its own. Name the page in bold instead, and
write a website address such as `/live` in backticks. The
desk build turns a link to another manual into a link to that manual, and a link within the manual
into plain text, because the desk shows a whole manual on one page. `test_manual_hygiene` checks
that each link opens a page and a heading that exist.

Every manual has the same shape, so a reader finds things in the same place in each module:

- The README: what the module is for in church words, a paragraph on which roles add and change
  what, and a paragraph on the workspace and the sidebar.
- One file for each feature, in sidebar order, with related features kept together. Its title is
  the heading of the feature in the desk. It starts with what the feature is and why a church uses
  it. A feature that can confuse a reader gets a short example with a realistic church story, in a
  `:::note[Example]` callout.
- `##` sub-headings (no emoji) for tasks and topics. They show as sub-headings in the desk. Steps
  are numbered, one action each. Rules and fields are `- ` items that start with the bold field
  name. A `**Good to know**` paragraph holds the rules that do not fit the steps.
- Keep each block short, because a long block looks daunting in the desk. A paragraph holds one
  topic and stays under about 80 words. A list stays together only while it is short (each item
  about one line, the list under about 80 words). Otherwise put a blank line between the items, so
  that the desk puts space between them.
- A callout makes one point stand out: `:::caution` for something that can go wrong,
  `:::danger` for data that is lost for good, `:::tip` for a shorter way, each closed by `:::` on
  its own line. Give it a title that names the point, such as `:::caution[Merging two people]`.
  Use few, so that each one is seen. The desk draws a callout as a colored box.
- A main feature page shows one picture near the top, cropped to the part of the screen that the
  text talks about, not the whole window. Add a `ManualShot` to `docs/screenshots.py` with the
  selectors of that part, run `uv run docs/screenshots.py <manual>` on a site with only the sample
  data, and embed the pair as a `<picture>` with a dark `<source>` and an `<img>` with alt text
  (see `manual/people/person.md`). The pictures are in `churchit/public/manual`, which the desk
  serves, and they keep their file names when taken again. When a change touches the doctype, page
  or report that a picture shows, the pre-commit hook and the manual-pictures check on the pull
  request name the picture: look at it, and take it again if the screen changed.
- A list of named things with a short meaning each, such as roles, statuses or notifications, is a
  table. A real flow, such as check-in and pickup, can have a Mermaid diagram in a `mermaid` code
  block. The desk cannot draw one and links to the online page instead, so keep diagrams few.
- Button, field, tab, menu and page names are bold. Leave out what the screen shows at a glance,
  such as sort order and status colors. Keep the rules: what happens by itself, what is hidden
  where, who can see or change what, and what is refused.

The Flow knowledge splits a manual into one section for each feature, so keep the titles unique
within a manual (`test_manual_hygiene`). A page's file name is its address on docs.churchit.app.
Keep the file names that `docs/index.html` and `docs/screenshots.py` link to, or change those links
in the same change: `docs/build_docs.py` fails on a link to a page that `manual/` does not have.

AI is off until a church turns it on. A manual, a field description or the README may name an AI
feature only with words that say it needs AI turned on, such as "When AI is turned on (see the
Foundations manual), ...". Help text that names one says "When AI is on", so that it is true either way.

## House style

**Never use an em dash or an en dash.** Not in code, comments, docstrings, commit messages, manuals,
form tours, notifications, print formats, the README or the docs site. This is a hard rule, and it
applies to the escaped forms too, whether written as an HTML entity or a unicode escape
(U+2014 and U+2013). `churchit/tests/test_house_style.py` checks the file types it lists in
`SCANNED`.

Rewrite the sentence rather than swapping the character for a hyphen, which usually reads worse than
the punctuation the sentence actually wants:

- An aside becomes a comma pair, or parentheses: "Reports run raw, bypassing permissions entirely."
- A sharp break becomes a full stop or a semicolon: "Do not remove that. Replace it."
- A definition or expansion becomes a colon: "One rule matters most: `get_all` is not scoped."
- A range becomes "to": "10 to 20 rows", never "10-20 rows".

A hyphen is fine where a hyphen belongs, in a compound like `church-scoped` or `multi-church`.

A full date in a page, email, notification, print or stored title uses the long form, such as
Sunday, November 15, 2026 (`LONG_DATE_FORMAT` "EEEE, MMMM d, yyyy" in `churchit.utils`; the literal
pattern in Jinja and Notification JSON). Only a tight space (a portal list, a table column, a Kanban
card, a name tag) uses `formatdate` with no pattern, the System Settings format. A month and day with
no year stays without a year.

## Translations

Churchit ships gettext files in `churchit/locale/`: `main.pot` (every string) and one `<locale>.po`
per language: each language in `frappe/locale` except `eo` (Crowdin's in-context pseudo-language),
plus `sw`. `bench build` compiles them, and Frappe shows them to a user whose language is set. A string with no translation shows in English, except a DocType name: a language without a churchit `.po` entry shows the internal "Cit ..." name.

- Wrap a whole sentence in `_()` or `__()` with numbered placeholders:
  `_("{0} belongs to another church.").format(name)`. Never an f-string or joined fragments, which
  the extractor cannot read or a translator cannot order.
- `_(variable)` is only for a value the extractor already found: a constant marked with
  `N_("...")` where it is defined, or a Select option from doctype JSON. A stored value (a Select
  option, a record name, a stored title) is never translated before it is saved.
- Text cached for every user (Redis, a site-wide cache, a doctype's dashboard data) stays in English
  and is translated where it is shown, or it would show in the language of whoever filled the cache.
- Frappe finds strings in doctype, report, workspace and web form JSON by itself.
  `churchit/gettext_extractors.py`, named in `babel_extractors.csv`, reads three more: the Jinja in
  Print Format JSON, the titles and descriptions in Form Tour JSON, and a `__()` in a portal `.vue` file
  whose arguments span lines.
- Frappe merges every app's translations into one dictionary, so a Churchit translation of a string
  that Frappe also uses replaces Frappe's on every screen. Keep Frappe's translation, unless the
  church sense is the one users see most (Event, Key, Release, Position, Translation and Manual
  keep the church sense). A new label that means something other than Frappe's word gets its own
  English text, such as "Song Key".
- A doctype has no label of its own, so the English label of each doctype and module is a row in
  `churchit/translations/en.csv`, such as `Cit Person,Person`. Frappe reads the file as it runs, so a
  change needs only a migrate or `bench clear-cache`. Never add a row whose key does not start with
  "Cit ": a row such as `Person,Member` would change that word in every app. Each `.po` file also
  translates each doctype name (the msgid `Cit Person`), or that language shows the name with its
  prefix. `test_doctype_labels` checks the file and the `.po` files. The one exception is the two
  OAuth scope titles in `connected_sites.SCOPE_TITLES` (`Ibt.Member` and `Ibt.Church`): Frappe's
  Allow screen shows `_(scope.title())`, and only `en.csv` can give a msgid English text. No other
  app uses these keys, and `test_doctype_labels` accepts only these two.
- After a change adds or changes strings, run `bench generate-pot-file --app churchit` and
  `bench update-po-files --app churchit`, then `sed -i '/^#:/d' churchit/locale/*.po`, and commit
  them. The `.po` files keep no source locations (`main.pot` keeps them): 40 copies of them would
  add 40 MB to each install and rewrite every file on each change. Translate the new entries when
  you can.
- `test_translations` checks that each translation keeps its source's placeholders, Jinja and HTML
  tags.

## People events and history

`cit_people/events.py` emits the people events from `CitPerson.on_update`; its docstring lists them
and shows how an app subscribes. Install, patches and migrate emit nothing; data import does, except
for a Wedding life event, so an imported marriage starts no follow-up card. A
`frappe.db.set_value` skips `on_update`, so it emits nothing. One job after the commit runs the
handlers of all the events of a transaction, in order. Each handler commits on its own, and a handler
that fails is rolled back and logged without stopping the others.

Membership history is Milestone rows written by `membership.record_changes` for
`membership.TRACKED_FIELDS`, read by `membership.changed_between` and the Membership Changes report.
Do not add a Frappe Milestone Tracker on Person: Frappe allows one tracker per doctype, and clearing
the tracked field fails the save.

Attendance, a group membership, a sign-up or a pledge dated after a person's recorded death saves
with an orange warning (`derived.warn_if_after_death`), never a refusal, because history is often
entered late.

`cit_people/history.py` adds a person's visits, care requests, life events with a full date,
member transfers and connection cards to the Person timeline as short cards, the 20 newest of each
kind. It reads each kind with `frappe.get_list` in `get_readable_rows`, so roles, church and User
Permissions apply, and Frappe leaves out fields above the reader's permission level. A filter or
sort on such a field raises, so a kind whose filter or date field the reader may not read shows
nothing. `get_list` does not check the permission level of the Person `life_events` table, so
`get_life_event_cards` checks it with the Person's own `get_permlevel_access`, as the form does.
`get_list` runs no `has_permission` hook per record, so a doctype with one is not added there
without a check on each row (`test_history` fails). Counseling Case and Background Check never go
on the timeline. A card shows no free text, only short facts and a link.

## Person summary fields and smart lists

A smart list is a saved Report Builder report on Person, so Frappe scopes and refreshes it. Person
carries read-only summary fields (attendance, groups, serving, giving, care, membership dates) from
`cit_people/summaries/`, whose docstring is the contract. To add a figure, add a read-only Person
field and an area module; do not add a hook.

A save, cancel or delete adds its people with `summaries.queue_refresh`. Each transaction queues one
refresh job for all its people after the commit, and a rollback queues none. Queue a summary refresh
only through `queue_refresh`; call `summaries.refresh` directly only where the figures must be right
before the request ends, as `CitPerson.after_rename` does after a merge. A test reads what a change queues with
`queued_people` in `summaries/test_serving.py`.

An area counts only the person's own church's records and shared ones (`summaries.same_church`). The
directory is shared, so a stored figure would otherwise show one church what a person did at
another. Giving and care figures carry permlevels 2 and 3 for the same reason, and
`CitPerson.get_permlevel_access` drops both on single-document reads when the reader cannot see the
person's church. Lists, Report Builder and exports apply permlevels by role only. That gap is
accepted for now: while the directory is shared, another church's finance or care role reads and
filters these figures in lists, smart lists and exports, and Check-In, People Editor and Church
Manager read `medical_notes` (permlevel 1) on every person. Person Versions still record
`medical_notes` and the other fields above permlevel 0, so every Person reader sees those changes in
the timeline. Only a user who sees both churches can put a person into another church's Family. A
church that must keep them apart ticks Keep People and Families Private to Each Church, which
leaves the addresses readable (see "Roles"). A new figure that counts one church's records inherits
the gap; say so in the manuals.

`summaries.keep_stored_values` (in `CitPerson._validate_links`, before Frappe's link check) puts the
stored figures and summary rows back on every save, because a refresh and a delete leave `modified`
alone. A form opened before a group or position was deleted therefore still saves. Never set a
summary field through a Person save.

A summary Table MultiSelect names other records, so add its child doctype to
`ignore_links_on_delete` in `hooks.py`: otherwise Frappe refuses to delete a record that a stored
row names. `summaries.delete_rows_naming` deletes those rows with the record, in the same
transaction, because a row left for the queued refresh fails every save of its person on Frappe's
link check. Like groups, the serving area leaves out the positions of an Inactive Ministry.

A smart list can also be a Custom Report (menu > Save) of a script report named in
`smart_lists.REPORT_LISTS`, such as Attendance Count; `smart_lists.get_people` runs it with its
saved filters and then applies the church and the living filter. A new list of that kind goes in
`REPORT_LISTS`, and its rows carry the person in `person`. Smart list pickers use
`smart_lists.search_smart_lists`. A filter on a Person child table joins one row per match, so
`get_people` and `dashboard.count_in_readers_churches` count each person once.

The standard lists ship as Report Builder JSON under `cit_people/report/`. The Report view runs
the Person `listview_settings` too, so every saved list gets the Person list's Actions, and the
Report view opens on Status = Active, which Save As keeps in a new list unless the user clears it
first (Manual: People says so). The server side of the Actions, `cit_people/list_actions.py`,
takes names from the browser, so it checks the right on every record: `email` to read addresses,
`write` to change them.

Person stores `primary_email` and `primary_phone`, copied from its contact tables by
`derived.sync_derived` on every save, because a list column, a preview and a Link search cannot read
a child table. Never set them yourself. Code that changes Email Address or Phone Number rows with
`frappe.db` leaves them stale until the person is saved again, so save the person after it, as a
merge does. Data Import matches a Person column headed Email or Phone to these fields, so during an
import `CitPerson.take_imported_email_and_phone` makes such a value the primary row of its table before
the save copies it back. Both are in `privacy.PERSONAL_FIELDS`.

Person also stores `next_birthday` and `next_anniversary`, the dates that Birthday Greeting and
Anniversary Greeting send on (see "Adding a report, chart or number card"). `derived.sync_derived`
sets them on every save and the daily `derived.refresh_daily` moves a passed date on. Never set them
yourself.

`CitFamily.member_count` is stored by `CitFamily.validate` from the Members table, so the Family list and
preview can show it. Change a household's members only by saving the Family
(`CitPerson.sync_family_members`, `remove_from_family` and the merges do). A direct write to the Family
Members table leaves the count wrong.

## Engagement, pathways, map and retention

A Pathway step is a smart list (`CitPathway.get_steps_done` reads it through `smart_lists.get_people`).
A new way to judge a step must come in as a smart list, not as code in the Pathway Progress report.

`get_timeline_data` in `doctype/cit_person/cit_person.py` feeds the form heatmap through Frappe's
`get_open_count`, which `churchit.connections` overrides. Frappe calls it on the doctype's module,
so it stays a module-level function. It reads event attendance through
`get_list` and returns `{}` when the reader cannot read `Cit Event`, because an error there would break
the Connections counts.

Only `geocoding.geocode` writes Address `latitude` and `longitude`, with `db_set`: a save would
queue another lookup through Address `on_update`. Every Nominatim request goes through
`geocoding.get_coordinates`, which holds a bench-wide file lock because Nominatim allows one request
a second. A form asks the server for a map pin, as the Location and Missionary forms do, and never
calls Nominatim from the browser. People Settings `look_up_addresses` turns all of it off; check
`geocoding.is_address_lookup_on()` before anything that sends address text. Custom fields sync
after the patches, so a patch that needs one syncs its customization file first.

An Address shows its street. The Address Property Setters in
`fixtures/property_setter.json` set `title_field` to `address_line1`,
`show_title_field_in_link` and `search_fields` "address_line1, city" (`test_address_customization`).
They apply to ERPNext's addresses on a shared site too, and every migrate puts them back over a
site's own Customize Form choice. Address keeps List as its default view, because ERPNext uses the
same doctype; the map opens from the 'Map of Addresses' shortcut. Address also keeps its ID
column, because the ID (address title and type) says whose address it is, and hiding it would need a
list script that also changes ERPNext's Address list. `test_lists_with_a_title_hide_the_id` reads
only churchit's doctypes, so it does not check Address.

`cit_people/address_states.py` owns Address `state`. The Property Setter makes it an Autocomplete
that keeps any text (ERPNext shares Address). For a country in `STATE_COUNTRIES` (US, CA, AU),
`public/js/address.js` suggests its ISO 3166-2 states from the static map in `address_states.py` (a
test compares it with pycountry, so the process does not load pycountry's subdivisions), and the Address `validate` hook
stores a changed state, typed as a code or a name, by its full name and refuses one the country lacks.
Compare a state through `get_full_state`, never as raw text: ERPNext's Tax Rule matches it exactly.

`privacy.get_due_query` is the one rule for whose data the daily retention job removes; the
Personal Data Due for Removal report scopes the same query.

## Duplicates, merging and anonymizing

`cit_people/matching.find_matches` is the one matcher, and its weights are in `WEIGHTS`. It reads
every church unless it is given one, so anything that shows a match to a user must first filter it
through `frappe.get_list`, as `get_possible_matches` does. Match or search phones on Phone Number
`digits` (filled by `contacts.validate_contact_tables`), never on `phone_number`. The weekly scan
picks candidates in memory with `duplicates.CandidateIndex`, which mirrors
`Profile.get_narrowing_condition`. Change both together; `test_duplicates.TestScanParity` keeps them
equal.

A merge is Frappe's own rename with merge (see `merge.py`). Frappe repoints every Link and Dynamic
Link but not a Data field that stores a Person ID (`Milestone.reference_name`), so
`CitPerson.after_rename` moves those; a new Data field holding a Person ID needs the same. A new child
table that lists each person once goes in `person_data_map.ROSTERS`. A new Person table a merge
carries over goes in `MERGED_TABLES` in `doctype/cit_person/cit_person.py`. `person_data_map.linked_records`
finds every record naming a person from field metadata; use it instead of a list of doctypes.
Both ways of merging delete the removed record's Deleted Document when the merge commits: Frappe
deletes the record after every hook, so Person and Family `after_rename` call
`merge.drop_deleted_document`. Possible Duplicate pairs go with `delete_permanently`
(`duplicates.drop_pairs`, `matching.resolve_merged`).
A merge can also take the removed record's value of each field the user chooses
(`take_from_removed`): the kept record is saved with those values before the rename, as the user, so
a field must be in `merge.choosable_fields` (typed, not virtual, not the church, of a permlevel the
user may write). `merge.get_merge_choices` lists the fields where two people differ, and
`public/js/merge_choices.js` shows them as radios in the Person and Possible Duplicate merge
dialogs.

Anonymizing (`privacy.anonymize_person`) keeps the Person, clears `PERSONAL_FIELDS` and empties
`PERSONAL_TABLES`, so a new Person field or table holding personal data goes in one of them. The
first name becomes Anonymized and the last name stays, so the record sorts among its family name in
the People list; copies of the full name on other records still become Anonymized. A title that a
record builds again from the Person on its next save, such as a Prayer's or an Alms Request's, then
shows 'Anonymized' and the kept last name, as the Person does. A new
doctype about one person (its subject, not a caregiver or other role) goes in
`privacy.PERSONAL_DOCTYPES` when anonymizing should delete it, as for Person Note and Connection
Card. A card that another app sent is emptied instead (see "Connection Cards"). Otherwise it goes in
`privacy.RECORDS_ABOUT_THE_PERSON`, and anonymizing deletes its history, comments and attachments and
blanks its messages.

Anonymizing also deletes the AI copies about the person (`privacy.forget_ai_chats`, called by
`anonymize`, so the Personal Data Deletion Request and the retention job do it too). It finds the
Person and each record about them (`PERSONAL_DOCTYPES`, `RECORDS_ABOUT_THE_PERSON`, and a Dynamic Link
of those doctypes that holds the Person, such as a prayer request for them) and deletes the Church AI
Suggestion of each. On a Frappe with Flow it deletes the Flow Sessions of the Flow Runs whose
`reference_doctype` and `reference_name` name one of them, with
`frappe.delete_doc(ignore_permissions=True, delete_permanently=True)`, so Flow's own `on_trash`
removes the server copy. The Access Log rows stay, because they hold no text. A chat that only names
the person has no reference and is not found, such as a free chat, an Explain run on a report or
Brief Me on a group or a relative: Log Settings for Flow Session is the backstop. While the Flow
server cannot be reached, anonymizing a person who has such chats fails and rolls back, and the
retention job tries again the next day. The AI suggestion Comments of each record go with `forget()`.

Anonymizing also scrubs the change history of every other record that names the person
(`privacy.scrub_history`). It reads these records before the person leaves their family, spouse and
relatives. The copies of the person's name become Anonymized and their email addresses go. The
family's name loses their first name, in the history of the family and in the text and history of
the records that name it, such as the other members and an Alms Request for the family. A family
left with no one in it becomes Anonymized, and so does its name on those records. A record that no
longer names the person, such as a ministry with a new coordinator, keeps the person's name in its
history.

Anonymizing also clears every field added with Customize Form, on the Person and on an anonymized
Family (`privacy.blank_church_fields`), because Churchit cannot tell which of them are personal. A
mandatory one is cleared too, but the state field of an active Workflow stays, because a blank state
is a move back to the first state, which the workflow refuses. Church fields are site-wide: only a
System Manager adds them, after the shipped `church_fields_tab` tab, and Churchit adds no code to
sync fields.

A relationship to someone in another household is one `Cit Person Relationship` row on the person who
records it, never a mirror row: the other person sees it in Connections through the Person `links`
entry on `person`. The Person form's Relatives field shows the reverse, worked out when the form loads
and never stored: `CitPerson.relationships_recorded_by_others` turns each row round with
`family_relations.INVERSE_ROLES` (a relation type it does not know shows the name only), and
`household.get_relationships` rebases the roster onto the person with `get_rebased_roles`. Both read
only what the reader may see. `CitPerson.validate_relationships` refuses the person themselves, a member of their
own Family (the roster owns that) and, in a private directory, another church's person. After a
merge `remove_repeated_relationships` drops the rows that name the kept person on their own record
and repeats on others, and `remove_relationships_with` deletes every row that names a person when
they are anonymized or deleted. Deleting a person also clears the Shared From of the emails and
phones other people share from them (`contacts.stop_sharing_from`, also used by anonymizing), so
Frappe does not refuse the delete.

Custom questions go through `churchit/questions.py`. A doctype that asks a Question Set keeps the
answers in a Question Answer table and writes them only with `questions.set_answers`, after
`validate_answers`. Name the person who answers in a Link field of the owner doctype itself:
anonymizing clears the Question Answer tables and the change history of each record that names the
person in its own field (`clear_answers`), and a record that names the person only in a table row (one
attendee of a group) keeps its answers, which are the group's. Event Sign-Up is the exception:
each answer names its attendee row in the hidden `attendee` column, and anonymizing deletes the
answers of the attendee rows that name the person, with that sign-up's change history, and blanks the
registrant name, email and phone on the person's own sign-ups (`privacy.forget_sign_up_details`). A
guest sign-up left unlinked with one of the person's email addresses counts as their own
(`forget_unlinked_sign_ups`). A merge keeps the answers, because they stay on their record. Render the questions with `churchit.questions.render(wrapper, fields)` from
`questions.get_fields`; do not add conditional questions, `depends_on`, Web Form `eval:` text or
stored JSON.

Frappe logs list and Report Builder exports, prints and PDFs. A new export or print path for
personal data must call `make_access_log`, as the Church Directory PDF and `churchit/exports.py` do.

## People imports

Imports run through Frappe's Data Import. Each source is a virtual DocType in Cit People whose
fields are the export's columns, labelled exactly as the export heads them, with Churchit's
fieldnames. To add a source, add such a DocType (and its `GLOBAL_DOCTYPES` entry), a
`SourceProvider` subclass in `cit_people/imports/` and one `data_import_providers` line in
hooks.py. A person is found again by `legacy_system` and `legacy_id`, and a family by its household
ID, only in the importer's churches.

While `frappe.flags.in_import` is set, Frappe applies no field defaults and skips Select
validation, so a record made from a Person save during an import must set its mandatory fields
itself. Frappe reads `import_labels` aliases only for child-table fields, so a parent column matches
only its label, its translated label, its fieldname or `Label (fieldname)`.

Giving history imports through the virtual DocType Giving Import in Cit Finances. Its provider,
`cit_finances/imports/giving.GivingImportProvider`, subclasses Frappe's `ImportProvider`
directly, because a row makes a Donation, not a Person. It finds the giver by `legacy_system` and
`legacy_id`, else by the only holder of the email in the importer's churches, and adds the Donation
(Gift ID in `legacy_id`) to the draft Collection of the row's `import_batch` and date. It refuses a
Gift ID already on a Collection that is not cancelled, and a row that matches an Online Donation the
gateway charged. Finance submits the drafts, so nothing reaches the funds before a person checks it.
Donation receipts (`CitCollection.on_submit`) skip a Collection with an `import_batch`. An import
DocType keeps no records, so its list script sends the user to the records it made. It does that in
`listview_settings.refresh` with `frappe.route_flags.replace_route`, never in `onload`: in `onload`
the import list takes the route options before the target list can use them.

## Contact verification cards

A Contact Verification (Cit People, `church` Link) lists people (child table Contact Verification
Person: `person`, `status` Not Returned, Confirmed or Updated, `returned_on`, `card_photo`, `note`) and
the items its cards show (`show_*`, mapped by `contact_cards.SHOWN_BY`). Its print format Contact
Verification Cards renders `CitContactVerification.get_cards()`, two half-letter cards to a page, for the
living people the reader may see. Each card's QR code is the form URL with `?person=`, which opens the
Returned Card dialog (`cit_contact_verification.js`, also Scan Card through `frappe.ui.Scanner`).

- **One reader for the card and the dialog.** `contact_cards.get_details` is what the card prints and
  what the dialog edits; `get_printed_rows` cuts each contact table at `MOST_ON_A_CARD`. A person with
  no address of their own sees their Family's, and the card's change goes to the Family.
- **A returned card is a Person save.** `record_returned_card` (POST) checks write on the Contact
  Verification (read `for_update`) and the person, then applies the dialog through
  `ReturnedCard.save`, so `validate_contact_tables`, church and has_permission rules apply. It refuses
  a stale card: the person's or the address holder's `modified` changed, or a saved contact row is
  missing from the card. A changed email or phone is shared only from a member of the same Family
  (`get_household_holder`); a value anyone else holds is refused as on the form, so a misread card
  never becomes another household's contact. `contact_verified_on` only moves forward. The text
  message answer is a Communication Consent (SMS, method Paper Form), recorded only when it differs.
- **People of the verification's church.** `refuse_another_churches_people` refuses an added row of
  another church on a multi-church site, as Church Email does, and leaves saved rows alone so a merge
  still saves. `keep_what_returned_cards_showed` locks the `show_*` ticks once a card came back.
- **Update online.** With `show_online_link`, `make_online_links` (validate) gives each Not Returned
  row a one-time Update Your Details link (`details_link.make_details_request`, kept in the row's
  `details_request`) that ends `CARD_LINK_DAYS` after Handed Out On. A new date moves the end of the
  unused links, and unticking ends them. The card prints its QR code only while it is unused and open
  (`get_online_link`). `mark_answered_online` (Web Form Request `on_update`) marks the row Answered
  Online when the link is first used; it runs as the guest who holds the key, so it saves the
  Contact Verification with `ignore_permissions`.
- **Privacy.** Contact Verification Person is a roster in `person_data_map.ROSTERS`, and anonymizing
  deletes the person's card photos (`contact_cards.forget_card_photos`). Contact Verification is in
  `flow_switch.SENSITIVE_DOCTYPES`.

## Person Notes

A Person Note's category decides who reads it (`notes.has_note_permission` and
`notes.note_query_conditions`). Church scoping does not cover categories, so read notes only with
`frappe.get_list`, or `get_doc` plus a permission check, never `get_all` or `qb`, even for a person
the reader can see. In Frappe a share overrides both hooks, so Person Note has no `share` right: do
not add one, and do not assign notes. Person Note does not track changes, because every System
Manager can read Version records. A Person's timeline does not show records linked to the person by
itself. Notes (`notes.get_timeline_notes`) and visits, care requests, dated life events, member
transfers and connection cards (`history.get_timeline_content`) reach it through
`additional_timeline_content`.

`CitPersonNote.validate` checks write on the stored note (see "A has_permission hook sees the edited
document"). Only `church_access.has_every_church` users add or delete a Note Category or change its
roles or Private. `tests/test_permission_hygiene.py` checks the reads, the share right and Track
Changes.

The shipped categories are General, Pastoral Care and Benevolence
(`cit_note_category.create_note_categories`). A patch that adds one passes its name, so it does not
bring back a category a church deleted. Alms Request case notes are Benevolence notes on the
recipient, or on a Family's primary contact (`cit_alms_request.js`). The form shows the Case Notes
item in the View menu and the Add Case Note item in the Actions menu from
`__onload.can_read_case_notes` and `can_add_case_notes`, which `CitAlmsRequest.onload` takes from the
rights on an unsaved Benevolence note. Do not decide them from the Person Note DocType rights in JS:
Church Staff holds those, but not the Benevolence category.

## Member portal

A portal member reaches their own Person, and an Adult also reads and writes the living Children of
their household who are under People Settings' adult age or of unknown age
(`household.get_editable_children`), except a Child whose active Pickup Restriction names the Adult,
through the Person `has_permission` hook and `person_query_conditions`. To ask "may this member edit X",
call `frappe.has_permission("Cit Person", "write", doc=X)`; do not compare `CitPerson.user`. A member reads and
lists only their own Family, only its Adults write it, and `refuse_member_edits_beyond_photo` (first
in `CitFamily.validate`) limits them to the photo. It steps aside for `ignore_permissions` saves, which
is how a Person keeps the roster, so never save a Family with `ignore_permissions` on values a member
sent. The member app's Check-in offers pre check-in to the people the member may edit
(`portal.household.get_check_in_people`).

An Adult adds a child on My Household through `member_access.add_household_child`, the one way a
member adds a Person. It takes a first and last name, a birthday under People Settings' adult age
and a gender, and nothing else. An Adult whom an active Pickup Restriction on someone of the household
names cannot (`household.can_add_child`), because the copy of a child would have no restriction. The
child joins the Adult's Family and church as a Visitor with source Portal who shares nothing,
`mark_as_child` makes the roster row Child and Son or Daughter, and the matcher opens Possible
Duplicates. The insert ignores permissions, which
`refuse_member_edits_beyond_personal_details` lets through, as it does every save of the app's own.

`CitPerson.birthday` is virtual: a value set on a save rewrites the first Birth life event
(`sync_birthday`, before `sync_derived`). Read birthdays from `birth_month`, `birth_day` and
`birth_date`, never from `birthday`. A changed `anniversary` likewise rewrites the current Wedding
life event (`weddings.record_typed_anniversary`).

The defaults of `share_email`, `share_phone`, `share_address` and `share_birthday` are site-local
Property Setters that People Settings `on_update` writes. A Single field that migrate stores without
a save writes none, so a new People Settings default that drives a Person default needs a patch that
calls `set_share_defaults`. A People Settings field added after a site first saved its settings reads
as empty, not as its default, so a new field needs a v2_0 patch that stores its default. People added for someone who never saw the choice (a card guest, the
people with them, a walk-in at the Check-In Station, a portal sign-in) set all four to 0.

The member directory (`portal.directory.get_directory`) lists only active people whose Membership is
not Visitor or Contact (`cit_people.directory.directory_filters`), and sends the list only to a
viewer who passes the same rule (`is_directory_member`), hidden or not; anyone else gets the status
`not_member`. It sends only public photos. A shared email, phone or address is the person's own,
else their family's (`directory.get_shared_details`). The printed Church Directory falls back the
same way (`with_home_contacts`) and prints the family's own phone, email and address on the family,
leaving a member's own only when it differs. The Member Directory portal menu row's `enabled` follows
`member_directory` (`sync_directory_menu_item`); do not set it by hand.

`accounts.link_portal_user` (on_session_creation) sets `CitPerson.user` with `db_set` and then calls
`sync_church_permission`, because the member guard refuses a member's change to Portal User. It
inserts the Person it adds with `ignore_permissions`, which `refuse_member_edits_beyond_personal_details`
lets through. Only an own primary email counts; a row with Shared From does not. A failure is logged
and never stops the sign-in.

A login that a user links by hand, in Portal User or through Invite to Portal, must belong to no
other Person and hold only churches the user can see (`CitPerson.refuse_linking_another_login`). The
app's own links save with `ignore_permissions` and skip that check, so never link a login a user
sent with `ignore_permissions`.

A child with an active Pickup Restriction gets no new login, because the address on the child may be
the restricted person's: `invite_to_portal` refuses, `accounts.find_or_add_person` gives a login with
that address a Visitor of its own, and `CitPerson.before_rename` refuses a merge that would give the
child someone else's login. A member can't call `invite_to_portal` at all, for the same reason as
`send_details_link`.

A guest key web form (Update Your Details) may not have a Link field, or a table with Link columns,
unless Guest can read the linked doctype: Frappe refuses to save or render it otherwise.
`details_link.close_details_request` (Web Form Request `validate`) keeps a details link to its one
Person and one use; Frappe alone lets a key add records and reopen its record until it expires.
`details_link.ClosedToRestrictedChildren` (extend_doctype_class on Web Form Request) refuses every read and
save with a key that opens a child with an active Pickup Restriction, as if the link had expired.
`send_details_link` and `contact_cards.get_online_link` give out no link for that child. A member can't call
`send_details_link` at all: an Adult writes their Children, and the refusal names the restriction.
Never put a request key in a Communication or Comment: anyone who reads the Person could use it.

A member reads the Pledges and Event Sign-Ups that name their Person or that they made
(`member_access.has_own_record_permission`, `own_records_query_conditions`; see
"Roles"). The member app lists them with `get_list` (`portal.giving`, `portal.events`) and offers a
change only on a record the member may write, so a record that staff made opens without Change. A
Cancelled Event Sign-Up has no Change for a member either, and
`CitEventSignUp.refuse_changing_cancelled` refuses a member's save of it. The Attendance page lists
the events up to today under Past, and under Upcoming the events after today where the member
is an attendee on a Confirmed, Pending or Waitlisted Event Sign-Up, with its status
(`member_attendance.get_upcoming_sign_ups`). A row links to the sign-up only when
`member_access.has_own_record_permission` lets the member open it.

A website page of the portal, such as a portal list, takes `<h1 class="my-account-header">` as its
title and h2 for its sections (h3 below them). To keep the smaller look, give a section the class
`my-account-section` (h4 size) or Bootstrap's `h5` or `h6`. The rules in `website.css` keep the old
size, so a screen reader can move by headings and the page looks the same.

A member changes or deletes their Alms Request only until it is reviewed (`cit_alms_request.is_reviewed`:
not Pending, or it has an expense). `CitAlmsRequest.validate` sets a member's status to Pending and
refuses a change after the review, `on_trash` refuses the delete, and the app offers Change and
Delete only while `can_change` is true. `CitCareRequest.validate` keeps the stored status for a portal
member and for a save from the member app.

`CitPerson.team_calendar_key` is at permlevel 4 (System Manager only). Code reads and writes it with
`frappe.db`; do not read it through a document a user sees.

A Pickup Restriction that starts, or names someone else, stops the links about its child that work with no
login: `member_ministry_team.stop_sent_links` clears `team_calendar_key`, gives each assignment a new
`response_key`, deletes the Document Share Keys of emailed prints, and lets the daily job ask and remind
again, which reaches the Adults who get the child's messages. A merge calls it too, for the child and for
the person a restriction names (`stop_links_after_merge`). While the child is protected, the calendar feed
answers as for a wrong key and `make_own_calendar_key` refuses. A new link that works with no login and
tells where someone will be has to stop there as well.

A person leads a group when their Group Member row has a Group Role with `is_leader` (Leads the
Group). Ask only `cit_people/group_leaders.py`: `get_leaders`, `is_group_leader`,
`get_led_groups` and `require_leader`, which returns the session's Person or raises PermissionError
for a Guest, a user with no Person and a non-leader. They live outside `cit_group.py` so that
`group_meetings.py` imports them without a cycle.

A join request is a Group Join Request, never a Group Member row: Person summaries, a Church Email
to a group and the directory read every member row. Only `group_api.join_group` makes one and only
`decide_join_request` decides one; staff have no create on it and add a member on the Group form.
Both lock the Group row first, then the request row (`for_update`), so a join and a decision cannot
deadlock and two decisions cannot both pass.
Approval appends the Group Member and saves the Group with `ignore_permissions`, so `CitGroup.validate`
applies the group's requirements. A full or closed group refuses a join: `CitGroup.is_full` and
`is_enrollment_open` work out `capacity` and `close_enrollment_on` when read, and no job stores
them. Members have no read on Group Join Request; a leader sees requests through
`get_open_join_requests`.

Group File is the member-only file store of a group. A portal member reads and lists only the files
of their own groups (`member_access.has_group_file_permission`, `group_file_query_conditions`), and
only a leader of the group adds one (`portal.groups.add_group_file` asks `require_leader`, and
`CitGroupFile.validate` refuses a portal member who does not lead it, also under the app's
`ignore_permissions`). Its file must be private and one the user can open. File's `before_insert` has
written the content before a `doc_events` hook runs, so `refuse_public_files_of_private_records`
refuses a public file instead of flipping the flag, and `CitGroupFile.validate` refuses a public URL,
or a private file the user cannot open, that a save names. The Attach field is `attached_file`.

Room requests (`portal.serving`, Book a Room in the portal menu) are members-only. The app saves a
request under `in_web_form` (`portal.serving.member_rules`). `CitRoomBooking.set_portal_requester` sets
the requester to `session_person()` for a portal member or a save under that flag, under
`ignore_permissions` too, and refuses a login with no Person and an edit of another person's booking.
`refuse_a_room_outside_the_members_church` refuses a room that `get_bookable_rooms()` does not offer:
the bookable rooms of the member's church and the shared ones, less each room whose Question Set has a
required question, the same read that fills the app's room choices (`portal.serving.get_rooms`). The
app sends no status or requester. Its list reads with `get_list` (Church User has `if_owner` read),
filters on the requester and leaves out Blocked times. The app asks no room questions, so it does not
offer a room with a required question; staff book that room. A member books no equipment:
`refuse_assets_that_cannot_be_booked` refuses an asset that a member, or a save under `in_web_form`,
adds (Church User has no permission on Asset).

### The member app

The portal is a Vue 3 and frappe-ui 1.2 app in `frontend/`. `bench build` runs the root `package.json`
build script (declared in `pyproject.toml` `[tool.bench.assets]`), which writes `churchit/public/frontend`
and `churchit/www/member_portal.html`; both are ignored by git, so a checkout with no build answers 404 at
/portal and at every old member route, which redirects there. Test the page through
`member_portal.get_context` and `resolve_path`, never by rendering it.
`www/member_portal.py` serves /portal and every path under it (two `website_route_rules`, because
`<path:>` needs a character). It sets `no_cache`, because the page holds the user's CSRF token and boot,
and the page cache is keyed by path alone. Its guest check stays in the shape `published_fields`
recognizes, so the page counts as members-only. The boot (`churchit/portal/boot.py`) must be plain JSON:
the page writes each value with Jinja's `tojson`.

The old member pages and member web forms are gone. Only their routes stay: they redirect (302, query string kept)
to `/portal/<old route>`, and the list is in `hooks.py` `website_redirects`. The app's routes keep the
old route names and legacy sub-paths (`/event-sign-up/<name>/edit`), so emails, bookmarks and the
installed app's shortcuts keep working. `/statements?name=X` opens `/portal/statements/X`, which shows the
statement body that the Contribution Statement print format uses (`giving.get_statement`). `/bulletins?name=`
stays a server page, and `/bible`, `/register` and the guest and emailed-key pages are not redirected. Redirects run before
every page renderer, so `SwitchedOffPage` also reads `/portal/<page>` as `<page>`.

The app reads and writes only through `churchit/portal/<area>.py` and a few existing whitelisted
functions. Prayer, care and benevolence requests save through `care.save_prayer_request`,
`save_care_request` and `save_alms_request` (deletes through `delete_prayer_request` and
`delete_alms_request`), and a group file through `groups.add_group_file`. Each takes only the fields its
form shows, keeps the rate limits of the web form it replaced, changes only a member's own record, and
leaves the member rules to the controller. Comments go through `care.add_member_comment`, which keeps
Frappe's website comment rules: no link, no email address, and its hourly limit (the
`comment_rate_limit` hook, 5 by default). Every portal endpoint starts with `access.require_person()`
and `access.require_page("<old route>")`, takes the member from the session, and returns explicit
fields, never a whole document. Home (`home.get_home`) is the one endpoint without `require_page`,
because Home is always on: it leaves out the sections of the pages that are off. `care.search_recipients`
takes the page of its request (`prayer-request` or `alms-request`), refuses any other page, and calls
`require_page` for it. `published_fields.portal_api_sources` makes each page a members-only source, so
turning a page off takes away its badges, and those of the parts of other pages that need it. A page's
code is what its endpoints reach in their module (`cit_website/portal_page_code.py`). A part that shows
only while another page is on goes in the body of `if is_on("<page>"):` or in
`... if is_on("<page>") else ...`, with `is_on` from `access.get_switches`, as on Home. The scan reads no
other condition (`test_every_condition_on_another_page_is_one_that_the_scan_reads`). The text `frappe.qb` or
`frappe.db.sql` must not appear in these modules. The menu is
the Portal Settings rows the member may see, in the `portal_home.get_sections` sections, less
`get_hidden_pages()` (`churchit/portal/nav.py`). A desk user with a Person opens the app from Member
Portal in the desk menu that Navbar Settings fills (`standard_navbar_items`, shown while
`frappe.boot.churchit.has_person`); migrate adds the item to an existing site.

A member guard keyed on `frappe.flags.in_web_form` or `is_portal_member()` would skip a staff user who
uses the app with a Person, so the app sets the person or requester itself and the flag: Room Booking
and Personal Details save under `in_web_form`; Pledge, Care Request, Alms Request and Prayer Request
under `flags.from_member_app`. `member_access.PERSONAL_DETAILS_EDITABLE` lists the Person fields a
member changes on My Details: `save_personal_details` takes only those and refuses a stale `modified`, and
`refuse_member_edits_beyond_personal_details` refuses a change to any other field. The app signs up only
for events that pass the simple sign-up rule (`member_sign_ups.get_simple_sign_up_events`); any
other links to /register. `member_sign_ups.get_sign_up_summary` is not whitelisted: the app reads a
sign-up through `portal.events`. `portal.groups.get_portal_groups` is the one rule for a member's
groups. Group Files (`groups.get_group_files`) lists only the files of those groups, because the Group
File permission hooks limit a portal member but not staff with a Person. A group's page
(`groups.get_group`) shows its living members (`group_meetings.get_roster`) to the people in it: names,
public photos and who leads, and an email or phone only where its person shares it, only to a viewer the
directory is for, only while the Member Directory is on, and only for a person the directory lists (not
hidden, not a Visitor or Contact); a photo follows the same listing rule. It sends no Person ID. The
community prayer list sends no requester, owner, church or end date.

Live updates are hints: `churchit.portal.realtime.notify(user, topic, name)` sends the event
`churchit_portal` to the user's room after the commit, from the controller where the change happens
(Family and Event Check-In through `household.py`, Event Sign-Up, `member_attendance`, Ministry
Team Assignment, Room Booking, `group_api`, `group_meetings`, Group File, Prayer, Care Request, Alms
Request, Bible Memory Item and Pledge). A hint goes only to the people the change is about, by their own
login: a prayer or a comment on a request goes to its requester (`notify_person`), not to the login that
saved the request. Other readers of a shared page, such as the prayer list, see the change when they
reload or come back to the tab. The app reads the data again through its GET, and also on a reconnect
and when a tab comes back into view. Never use doctype rooms or `list_update` for members: they tell
every reader of a doctype which record changed and who saved it. A test patches
`churchit.portal.realtime.frappe.publish_realtime`.

The look ("Order of Service") retunes frappe-ui's neutral tokens in one block of
`frontend/src/style.css`; compare it with frappe-ui's tokens on each upgrade. That block is the fallback
for the Standard theme: the website theme's palette (see "Public website and portal") overrides it on the
page, accent included. The type, rules and motion are `churchit/public/css/order_of_service.css`, which
the website shares, and the fonts come from `public/css/fonts.css`, linked in the page's head, not from
npm. Pages are built from the components in `frontend/src/components`. The church that draws itself while
the app starts is in `frontend/index.html`. A pull at the top of a phone page reads its data again
(`layouts/PullToRefresh.vue`): every page that calls `useLiveRefresh` takes part, so its refresh returns
the promise of the read, and a page without live topics passes `[]`. A page that a member fills in does
not call it, as a new read would replace what they typed. Every string goes through `__()`, including
frappe-ui props, which default to English; `babel_extractors.csv` adds the `.ts` files to Frappe's
extraction.
`test_house_style` scans `.vue` and `.ts` and skips the build output. frappe-ui's `call()` and
`createResource` send POST, which a GET-only endpoint refuses: use `useRead` and `useAction` from
`frontend/src/api.ts`.

## Event sign-ups

Event Sign-Up `status`, `hold_expires_on`, `approved_by`, `amount_paid` and `payment_status` are
read only, but REST accepts them, so `restore_protected_fields` puts back the stored values unless
`flags.set_by_code` is set. Code that changes them sets the flag and saves the document, never
`db_set`, so attendance, the emails and the follow-up cards follow the change. `amount_due` and
`discount` are worked out on every save by `cit_ministries/sign_up_amounts.py`, the one place for
sign-up money: the Event's own selection and item prices, less the largest discount that applies.
Codes match without case on the server only, and no page sends the discount rows. A Freely Given
discount applies to every sign-up; `is_freely_given` says when one takes the whole price off, and a
Event freely given with no end date needs no Sign-Up Fund. A change of the Event's prices or
discounts queues `settle_payment_holds`, which confirms each payment hold that now owes nothing; a
payment that arrives for an Event with no fund alerts Finance. The sign-up window
(`sign_ups_open_on`, `sign_ups_close_on`) is read when asked (`is_open_for_sign_up`,
`is_in_sign_up_window`), with no job; the desk is never refused.

Seats are the Event's `capacity` and each Selection's `capacity` (0 is no limit); a limited
Sign-Up Item's `quantity_needed` caps that item. A sign-up holds seats while Confirmed, or Pending
with an empty hold (waiting for approval) or a hold not yet passed (waiting for payment):
`holds_seats` is that rule, and the item totals use it too. Every change to seats takes the Event
row lock first (`get_seat_limits`) and then counts with a locking read (`get_seats_taken`), because
under REPEATABLE READ a plain count answers from an older snapshot. A new party that does not fit is
Waitlisted as a whole. Only `promote_waitlist` moves a party on, oldest first among those that fit,
after a cancel, a decline, a delete, a smaller party, a released hold (`release_expired_holds`, every
5 minutes) or a changed capacity (a job after the commit). It sends nothing itself. Each attendee
Person has a Signed-Up attendance row while the sign-up is Confirmed. A paid sign-up cannot grow into
a balance or move to another Event. A payment hold starts only when Giving Settings
has a gateway for the payment church (`CitEventSignUp.has_online_payment`). Without one, a sign-up
with an amount due is Confirmed with payment_status Unpaid until Finance records the payment, so no
hold expires.

`approve` and `decline` need a role in `SIGN_UP_APPROVERS` as well as write, and
`record_offline_payment` and `record_refund` need `payments.PAYMENT_RECORDERS`, because a registrant
holds `if_owner` write on their own sign-up. Each takes the Event lock before the sign-up row.

A guest sign-up has no `person`. `cit_event_sign_up.link_registrant` runs after the commit as the
guest, locks the Event and then the sign-up, and links the one strong match or adds a Visitor
(source Sign-Up) through `matching.find_or_add_person`, the one matcher-and-adder that Connection
Cards and Form Responses use too. When that Person is already on another live sign-up of the
Event, it leaves `person` empty and comments with that sign-up. `matching.add_visitor` sets the
owner and modified_by of a Visitor that a guest's input adds (a sign-up, a Connection Card or a Form
Response) to Administrator, so that staff never see Guest as its maker.

/register lists, for a signed-in portal member, the allow_sign_ups events of their church in the
sign-up window (`register.get_open_events`, the rule `is_open_for_sign_up` applies on save). For
anyone else, it lists the selected church's published events with guest sign-ups. Every register
endpoint checks the event against that list. The member app links to /register for the
events it does not sign members up for itself (`portal.events.get_app_events`).

Emails that answer the registrant's own request (the Sign-Up Confirmation with its `.ics` and the
Sign-Up Payment Due) go through `CitEventSignUp.send_registrant_email` to `registrant_emails`: where the
Person's messages go, or the sign-up's `email` only while it has no Person, with no consent check, and
only when an outgoing account exists. `register.pay` gives the gateway only the typed email, never the
one on file, because a guest may have typed a member's name and phone. Reminders go through `send()`
(see "Church Emails, consent and bounces"). The `.ics` event comes from `get_event_calendar_file`, whose
UID is the Event name, as in the public calendar feed.

Sign-ups of a shared Event have an empty church, so every church sees them.

Event Sign-Up Item is one grid for two parents. Its JSON lists only the columns both forms show
(Item, Quantity Needed, Quantity Signed Up). `cit_event.js` adds Price and `cit_event_sign_up.js` adds
My Quantity with `update_docfield_property`, and each calls `grid.reset_grid()`, because the grid
keeps the columns it drew first. Frappe copies a child table's docfields for each parent document,
so the override on one form does not reach the other.

## Room bookings

Room Booking `status` stores Requested, Approved, Denied, Cancelled, Completed, Blocked and
Conflict. Do not rename them, and append a new value at the end.

`CitRoom.get_approvers` and `CitRoom.is_approver` are the one rule for who approves. The users in the
room's Approvers table approve while they hold Church Staff or Church Manager; when the table is
empty, the Church Managers and System Managers do. Each needs `has_church_access` to the room's
church. A new booking on a gated room is Approved when an approver of the room makes it, never on a
write with `ignore_permissions` (the recurrence copy stays Requested or becomes Conflict). A move of
an Approved booking by a user who is not an approver sends it back to Requested.

A booking that waits (Requested or Conflict) is assigned to the approvers with `assign_to`, and the
assignment closes when the status or the room changes (`update_approver_assignments`). That ToDo is
the alert; add no second email. The maker hears of the decision from the Room Booking Decided
Notification (see "Notifications"). The form shows the decision buttons from `__onload.is_approver`,
not from the assignment.

| Status | Who sets it |
| --- | --- |
| Requested | A new booking on a gated room, or a move of an Approved one by a user who is not an approver. |
| Approved | A new booking on an open room or by an approver, a booking of equipment only, `approve`, `resolve_conflict`. |
| Denied | `deny`, `resolve_conflict("keep")`, and a Blocked save over a Requested or Conflict booking. On a gated room, `validate_approver` refuses any other save to Denied, or out of Denied to a status other than Cancelled, by a user who is not an approver. |
| Cancelled | A user who may write the booking. |
| Completed | A user who may write the booking, and `check_in`. |
| Blocked | Only an approver of the room (`validate_blocked`), with a room and no requester. Changing, releasing or deleting it (`on_trash`) needs an approver too. Every other status needs a requester (`refuse_a_request_with_no_requester`, because Frappe checks `mandatory_depends_on` only in the form). |
| Conflict | A clash saved with `request_anyway`, unless it clashes with a Blocked time. |

`approve`, `deny` and `resolve_conflict` are POST doc methods. Each checks the role
(`frappe.only_for`), reloads, checks read and `is_approver`, then saves with
`save(ignore_permissions=True)` (`set_booking_values` for the other bookings), never `db_set`, so
`validate`, the assignments and the Notification run. `resolve_conflict("keep")` denies the
Requested and Conflict bookings it clashes with, except those that both share the room, and approves
this one; an Approved or Blocked booking that still clashes refuses it. "share" ticks Can Share Room
on each clashing booking that is not Blocked and approves this one.

`CitRoomBooking.is_clash` decides a clash: a Blocked save clashes only with an Approved booking, a
stored Blocked booking clashes with every request, a Conflict booking holds no room time, and two
bookings with Can Share Room do not clash. A clash message names bookings only through
`describe_clashes`, from (name, church) pairs, which counts but does not name a booking whose church
the user cannot access. A clash read crosses churches with a `# church-scope:` reason, under locks
so two saves at once cannot both pass. Frappe locks a booking's own row before `validate`, so
`CitRoomBooking.load_doc_before_save` first calls `lock_room_and_assets`: the Room row, then each
Asset row in name order. Two saves that share a room or an asset then wait in turn and do not
deadlock; `resolve_conflict` takes the same locks. Under them, `check_conflicts`
(`get_room_clashes`) and `check_asset_conflicts` (`get_equipment_clashes`, from Room Booking Asset)
each make one locking read. The indexes on Room Booking `room` and Room Booking Asset `asset` keep
each read to the rows of one room or one asset; without them two saves of other bookings deadlock.
Take a new lock for a booking save only in `lock_room_and_assets`, and run the race tests in
`test_cit_room_booking.py`, `test_room_booking_assets.py` and `test_room_booking_loans.py` again after
you change a clash read or one of these indexes.

On the desk form the clash message also says to tick Request Anyway on the Room Booking form. It
does not in the member app, for a portal member, on a save with `ignore_permissions`
(decisions and recurrence copies) or for a clash with a Blocked time, where Request Anyway cannot
help. The Event form's Book a Room dialog gets the message too and has no such box.

A booking reserves bookable Assets in its `assets` table (Room Booking Asset, labelled
Equipment), with or without a room. A booking with no room is never gated and takes its church from
`ensure_church`. A booking of a shared room judges its equipment against `shared_by_church`, the
church that made it, so a recurrence copy that runs as Administrator keeps it. An equipment clash
always refuses: Requested, Approved and Conflict bookings hold their equipment, Blocked ones do
not.

A loan is an Approved Room Booking with `assets` rows and normally no room; add no single asset
field. `check_out` and `check_in` are POST doc methods for Church Manager and System Manager
(`frappe.only_for(APPROVER_ROLES)`, reload, `check_permission("write")`, then `save()`). `check_out`
sets `checked_out_on` once, on an Approved booking with equipment. `check_in` sets `returned_on` and
Completed, once, after a check out. Only these two set the loan times:
`refuse_a_loan_recorded_by_hand` refuses any other save that sets, changes or clears them (except
under `ignore_permissions`), because read only on the form is not checked on the server.
`refuse_equipment_still_on_loan` runs in `validate` under the Asset locks of
`lock_room_and_assets`, and refuses equipment that another booking has out and has not returned,
also after that booking's end. Completed bookings hold no room and no equipment, so
`check_conflicts` and `check_asset_conflicts` skip them.

`setup` is text that `validate_setup` checks against the room's Room Setup rows when the setup or
the room changes, not a Link to the child table. A booking asks its room's Question Set
(`set_room_answers`); the desk form reads the fields from the GET `cit_room_booking.get_room_questions`,
which checks read on the Room. A saved booking keeps its answer rows while its room and answers do
not change, so a decision never asks new questions; after a change of room, answers to another set
are dropped. A Blocked booking asks nothing. A Room names only a Question Set of its church or a
shared one (`CitRoom.refuse_another_churches_question_set`).

Room Booking opens on its calendar (`/desk/cit-room-booking/view/calendar`): `default_view` is
Calendar, without `force_re_route_to_default_view`, so the list stays in the view switcher, and Room
Bookings in the Operations sidebar opens the calendar. `cit_room_booking_list.js` hides Denied and
Cancelled bookings by default, and the calendar view extends the list view, so it starts with the
same filter. Both read through `get_list`. Do not narrow that filter to Requested: the calendar
would lose the approved bookings. `cit_room_booking_calendar.js` colors each booking from the DocType
`states` and orders a day by start time, because Frappe orders a day's events by the list sort,
which is newest first. The Room Usage report scopes Room Booking with `scoped`, so a booking of a
shared room shows for every church, as in the list.

## Tasks and work orders

A Task has no assignee field: Frappe's Assign To (ToDo) owns it. `cit_task.on_assignment`
(ToDo `after_insert`) refuses a user without write on the task, sets an Open task to Assigned with a
real save and dates the ToDo from `due_date`. `cit_task.refuse_moved_assignment` (ToDo
`validate`) asks for the same write when a ToDo is moved onto a Task, because each assignee
gets the task's reminder. `CitTask.on_update` moves open ToDo dates with `frappe.db.set_value`
and closes every assignment when the task is Completed. Never save or insert a ToDo from the task's
`on_update`, because the ToDo hook saves the task. Work order links (`requester`, `asset`, `room`)
go through `refuse_another_churches_record` when the link or the task's church changes.

## Bible translations

The app ships no Bible Translation. The setup wizard's Bible slide (`public/js/setup_wizard.js`)
lists the Free Use Bible API's translations from `cit_study/bible_catalog.get_catalog`, with the
`LISTED_FIRST` ones (the KJV, then the BSB) on top. No translation is marked as recommended. The KJV
is ticked when setup is in English. The `setup_wizard_complete` hook adds only the ones ticked: the
default downloads at once, each other one
the first time someone reads it (`scripture.is_readable`). Its hook runs before the sample data's,
which reads the church's default translation, so sample data on a site with no translation has no
Bible Memory. `get_catalog` calls the API in the request, not on the long queue, because the
picker needs the list now: it needs create on Bible Translation and keeps the list in Redis for a
day. Do not add translations in `after_install`. The app does ship one *text* (below): a site that
picks the KJV gets a Bible Translation that reads the app's copy.

## Bible text

A Free Use Bible API text that the app ships (`cit_study/bible_texts/<source_id>.json.gz`, now
the KJV, without its footnotes) is read from the app, so a site stores no copy (`scripture.get_shipped_texts`). Download
Again fetches the API copy into a site file (`download_text(from_api=True)`). Text is cached in
Redis for `TEXT_CACHE_SECONDS`. Only a shipped text is cached once for the bench (`shared=True`),
under the hash of the app's own file (`scripture.get_cache_key`). Never name a shared key from a
value that a site's data can set, such as a File `content_hash`: one site could then fill the cache
that every site on the bench reads. A translation with its own text file uses the site key
`bible_text:<name>`.

Read the API's `complete.json`, never its `complete.simple.json`, which puts no space between two
parts of a verse: "Jesus saith unto him,I am the way". `scripture.join_verses` gives each verse one
text, for a download and for a church's import, and leaves a text that is joined already as it is.
The API trims the parts, so they don't say where a space belongs. `scripture.Spacing` learns it from
the translation itself. Try a change to it on whole Bibles in several scripts, because a rule that is
right for English is wrong for French, Serbian or Chinese.

To ship another free text, run
`bench --site <site> execute churchit.scripture.write_shipped_text --args "['BSB']"` with its id in
the API, which writes its file into that folder, and run `use_shipped_text` from a versioned patch.
The same command makes the file of a shipped text again, with the same bytes when the text is the
same.

To make every site take its texts from the API again, call `queue_download(from_api=True)` from a
versioned patch and leave the status alone (`download_bible_texts_again`). A translation that is Ready
is read from its old file until the new one is there, and it stays Ready when the download fails.

## Bible memory

Bible Memory Item `group` is set only by `assign_memory`, on the items it makes for the group's
members. `validate` refuses any other change of `group`, and deleting a Group clears it from the
items (`clear_group`, Group `on_trash`). The Bible Memory report joins Person on `user` and scopes
Person, so a limited reader sees only users whose Person is in their churches. Bible Memory Item
stays in `GLOBAL_DOCTYPES`, so its list view is not church scoped. A passage that `assign_memory` makes is
owned by the manager, so Church User and Church Staff reach Bible Memory Items by their `user`, not by
`if_owner`: `has_own_item_permission` and `own_items_query_conditions` (the Pledge pattern).

## Songs and worship planning

A shared Song shares its charts and media with every church, and each church needs its own CCLI
license, so lyrics, charts and media reach only staff, the volunteers assigned to an event with
the song and, for a `public_domain` song, guests. Staff read Songs through `frappe.get_list` or
`frappe.has_permission`. Portal members have no Song read: a member sees keys, arrangements, team
notes, need notes and Song Media only through `cit_event.get_team_schedule`, for an event where
they have an assignment that is not Declined. It reads Event Schedule, Event Team Need and
Song Media with literal doctypes, so the published-field scan badges them. The Bulletin calls
`get_schedule_rows`, which carries no team details, so it never prints team notes.

Song Media files are private. `songs/media.get_team_song_file` is the only way a member opens one:
it checks the session person's own assignment (not Declined, the event ended 7 days ago or less,
the song on its schedule), streams only a File attached to that Song with `get_content()`, and
never hands out the private URL. `CitEvent.validate_schedule_songs` refuses a new or changed Song
row whose song the editor cannot read, because its media then reach this Event's team.

`cit_ministries/songs/chordpro.py` is the one ChordPro reader: `parse`, `transpose`, `to_html`
and `lyrics`. The chart of a Song Arrangement is the source. Song slides are a generated copy that
`cit_song.make_slides` replaces. `to_html` escapes every part of a chart, because charts come from
imports. `transpose` moves a chart only to a key of its own mode, and raises ValueError for a change
from major to minor or back.

`songs/song_files.import_song_text` is the one way to make a Song from a file. It reads ChordPro and
SongSelect `.usr` text with the standard library only, inserts without `ignore_permissions`, makes
the slides through `make_slides`, and skips a song that the importer's `frappe.get_list` already
shows by CCLI number, else by title. Churchit parses no song XML: `openlyrics.py` only writes it.
An import reads each File through `frappe.get_doc` and `check_permission("read")`, refuses a file
over 1 MB on disk (never trust `File.file_size`, the uploader sets it), reads it as UTF-8 or
Windows-1252, and deletes the caller's own unattached uploads after a successful import. A theme
of a file becomes a Tag only when it matches `PLAIN_THEME`: the desk list shows tags unescaped and
splits them on commas.

`songs/hymns/` ships public-domain hymns from WorshipCommons as ChordPro files; keep its
`LICENSE.txt`. A new hymn needs `{meta: year}` 1930 or earlier and one `{meta: died}` 1955 or
earlier for each `{meta: author}` (every writer of the words, the tune and the verses), read from
the source's own metadata. Leave out a hymn whose source names a setting or arranger who died after
1955. `test_hymns` enforces the year and the deaths. Hymns go in only through
`add_public_domain_hymns`, never in `after_install`, because the songs belong to the church.

## Ministry team scheduling

`cit_ministries/availability.py` is the one place for scheduling problems.
`get_problems(person, start, end, position, exclude_event)` gives the texts (blocks, repeating
blocks too, double booking, missing checks, the monthly limit of the person's roster row), and
`is_available` adds "not deceased". Blocks and limits only warn: a Ministry Team Assignment shows
the texts and never refuses because of them. Code that picks people itself calls `is_available`
and orders them with `rank`. A repeating Ministry Team Block repeats its From Date to To Date span
with `dateutil.rrule` (`get_covered_dates`), so never filter blocks on `to_date` alone.
`member_ministry_team.set_own_frequency` changes a member's `max_times_per_month` by saving the
Position loaded with `for_update`, so a stale desk save fails.

`cit_ministries/auto_schedule.py` fills open places. For each Event it commits, then locks the
Event with `for_update` and reads its assignments with a locking read (see "Care and child
safety" on REPEATABLE READ), so a range fill holds one lock at a time. Before any plain read it also
locks the roster rows of the positions the Event needs and their Person rows, in name order, so a
fill of another Event that can ask the same people waits and then sees these requests. It counts
Pending and Accepted against the needs and asks roster people in `rank` order who pass
`is_available` (with no `exclude_event`, so one person fills one position of an event) and have
no assignment of any status for that place. It inserts Pending assignments without
`ignore_permissions`, so the church guards run, and fills only positions that are shared or of the
church the assignment takes. The daily job sends the requests. The Ministry Team Grid report reads
`get_needs` and `get_assignments` from the Ministry Team Schedule report, so both count open places
the same way.

A replacement request is a Ministry Team Assignment with `replaces`. Only
`member_ministry_team.ask_replacement` makes one (`flags.is_replacement_request`):
`validate_replacement` refuses a link set by hand, and `on_update` refuses a change of it. It locks
the Event, then the original, takes only a person from `get_candidates` (roster people that
`is_available` passes with no `exclude_event`, so not someone who serves at the event in
another position, and that were not asked for that place), and allows one Pending request for each
original. When the request is Accepted, `on_update` declines the original with "Replaced by ..." and
the coordinator email follows, with `replaced_by` in its context. A declined request leaves the
original as it was and does not email the coordinator. Either answer emails the original person with
the Ministry Team Replacement Email Template. Keep the names and arguments of `answer_by_key`,
`answer_own_assignment`, `add_own_block` and `send_team_emails`, the `/ministry-team-response` route
(emails sent before a change link to it) and the stored statuses Pending, Accepted and Declined.

## Care and child safety

`cit_background_check.is_cleared(person, on_date, check_types)` is the one rule for "cleared to serve":
code that decides who may serve calls it. A Not Cleared result cancels the cleared checks of its type
completed on or before its day. `CitPerson.background_check_status` and the Person form's
indicator show only the latest check, so do not filter on them to find who may serve. A Care
Request's caregiver gets the request through `assign_to`, which shares it only when the session user
has the share right. So `CitCareRequest.assign` shares it first, with `ignore_share_permission`.
`before_save` has already refused a caregiver outside the request's church
(`refuse_a_caregiver_outside_the_church`). Care Request, Care Assignment, Visitation Log and Member
Transfer set `track_changes`. Remove Personal Data deletes their Version rows (`forget`), and
`cit_people/test_care_history.py` proves it. A Care Request's title is `person_name`, fetched from
the person; `before_insert` fills it for a portal request, whose person it sets after Frappe fetched
the links.

`cit_background_check.get_check_problem(person, on_date, check_types, label)` is the one message for a
missing check, and Ministry Team Assignment and Group both call it. A Group with
`needs_background_check` checks, in `group_requirements.check_member_requirements` (from
`CitGroup.validate`), only member rows whose (person, role) pair is new since the last save, and with
Checks Apply To Leaders only rows whose Group Role leads the group. `block_without_checks` throws;
otherwise the save warns. The requirement fields are on Group, not on the global Group Type, so one
church cannot weaken another church's rule.

At the Check-In Station, `cit_event_check_in.add_check_ins(event, persons, kind)` is the one way
code checks people in: the station, the kiosk and pre check-in call it after their own permission
checks. Every writer of an Event Check-In takes its locks in one order: the Event row
(`frappe.db.get_value("Cit Event", event, "name", for_update=True)`), then the Check-In Settings
code lock (`get_single_value(..., for_update=True)`), then check-in rows. A path that locks several
Events takes them in name order. `checkout.lock_check_in` (release, check-out, undo),
`check_in_limits.get_capacity(for_update=True)` and `kiosk.add_household_check_ins` follow this
order. `add_check_ins` takes the code lock on every call, then finds the people's check-ins with a
locking read. MariaDB runs REPEATABLE READ, so a plain read after a lock answers from the request's older
snapshot: a read that decides a write after a lock is a locking read, and Event Check-In has an
index on `event` so that read locks one Event's rows. `get_security_code` gives a household
one code a day, unique on the site, but a new one for every check-in call while the household has a restricted
child (`has_restricted_child`), because the restricted person may hold an earlier pickup tag. People who are
all known adults (`household.get_known_adults`) get no code, so nobody can take the household's code by
checking in an adult first. The station warns when a kiosk gave the code out (`kiosk.get_kiosk_code_warning`). A Volunteer check-in gets no code, does not count in a room, and
starts no First Check-In card. Neither does a check-in saved under `frappe.flags.in_import`, which is history.

`check_in_limits` owns who may check in. `get_bound_problem(event, person)` measures the
Event's age and grade bounds on its start date, and an unknown age or grade fails a set bound:
the station asks to confirm, and the kiosk and pre check-in do not offer the Event.
`add_check_ins` calls `refuse_a_full_room` under the Event row lock. In Block mode it counts the
check-ins that are not collected (Volunteers left out) with a locking read and raises
`RoomFullError`. An insert without `ignore_permissions` (the form or REST) is checked one at a time
in `CitEventCheckIn.before_insert`, and `check_in_kind` is `set_only_once`, so a later change cannot
free a place. `get_capacity` sums the rooms of the Event's Approved Room Bookings, and 0 means
no limit. Self check-in (kiosk and pre check-in) needs an Event Type with `allow_self_check_in`
and `is_check_in_open`.

`check_in.get_pickup_families` gates on the Event Check-In rows the reader may read
(`frappe.get_list`), then reads the people those rows name with `get_all`, whatever their church. Do
not fetch Person fields through the check-in's link (`person.full_name` in `get_list`): Frappe
applies Person permission to that join, and a child at a shared event loses their name. Who may
collect a child is the living household Adults plus the family's Authorized Pickup records.
Authorized Pickup is a record of its own with the family's `church` (Church Manager and Church
People Editor only), so lists, Report Builder and `/api/resource` scope it like any record. Its
church follows the family's church (`set_pickups_church`, called from `CitFamily.on_update` and
`CitPerson.sync_family_church`). A Pickup Restriction names someone who may not collect a child, a
household Adult included. Only Church Manager and Church People Editor read it, because its reason
and court order are private. The station reads both only in `check_in.get_pickup_family`
(restrictions through `cit_pickup_restriction.get_restrictions`, the one read of those that apply
today), with `get_all`, and never sends a restriction's reason or file. `release` refuses a restricted
collector unless a Church Manager gives an `override_reason`, stored with `overridden_by` on the Event
Check-In. Never put custody details on Authorized Pickup. `check_in.release_children` reads the
families again before it stores who collected a child (`collected_by`, `collected_at`, `released_by`).
`collected_at` is the one checkout state: `checkout.check_out` sets it for a row with no security code. The
controller refuses a delete of a row that has it, a change to `CHECKOUT_FIELDS` from anything but `check_out`
and `release` (`flags.checkout`), and a new row that sets one of them unless `add_check_ins` inserts it
(`ignore_permissions`), because Frappe does not enforce `read_only` on insert.

The station finds people only through `group_by_family(matched, get_people_scope(event))`, Scan
Card and the New Visitor matches (`page/check_in/visitors.find_visitor_matches`) included, so a new
way to find people there must use it. `search_people` and `find_card_holder` need the Event
Check-In create right. `group_by_family` sends allergies and grade to every station reader, and
`CARE_FIELDS` (medical notes and the emergency contact) only when the reader's roles hold Person
permlevel 1; do not send those rows to the kiosk as they are. The self check-in kiosk
(`cit_ministries/kiosk.py`, `/check-in-kiosk`) applies the station's rule to the kiosk's one
church, checks in only the (person, Event) pairs that its phone lookup offered, and never prints
a security code that an earlier check-in holds. Its phone lookup answers for a household with a restricted child
as for an unknown number, siblings included. Only a linked `restricted_person` blocks
anyone, so `CitPickupRestriction.link_typed_name` links a typed name that one person of the household has. A pre check-in code
(`cit_ministries/pre_check_in.py`) is `get_signed_params` of the Event, the people and an
expiry, made by the member app's Check-in (`portal.household`) for people the member may write and an
open self check-in Event of their church. `read_payload` accepts only the keys `f`, `p`, `u` in that order, because other signed
links share the secret. The station (Scan Card) and the kiosk check the Event with their own gate
and print only new check-ins, so a second scan prints nothing.

The roster (`get_check_ins`) and the pickup lists name people of every church on purpose, because
they are keyed to an event the reader may read. The roster polls `get_check_ins` every 10 s only
while an Event is picked and the page is visible; do not add `publish_realtime` or `doc_subscribe`
to it. A page to a child's parents (`page/check_in/paging.page_parents`) goes only to the household
Adults of the child's Family that no active Pickup Restriction names, with the Child Safety purpose,
so it honors consent. It texts only when `sending.can_send_texts()` and the user passes
`check_sms_permission`, one `send` and one commit for each Adult, and emails everyone else, with a
separate send key for each channel, because `send` dedupes a person on (source, key) whatever the
channel. `page_parents` commits its claim before it sends, and the copies are about the child's
Person: `send` locks its source until the commit, a gateway call has no timeout, and every code draw
on the site locks the day's coded check-ins. Never hold an Event Check-In row lock across a
network call. Do not add Authorized Pickup to `person_data_map.ROSTERS`: a merge would strip the merged
person from every other family's pickup list. The Member QR Card and the pickup tag need
`get_qr_code` in the `jinja` hook; never `frappe.call(...)` from print Jinja, which fails outside a
request or a job. Check-In Settings picks each tag's Print Format through `get_template(kind)`: a
Tag Formats by Kind row for the check-in's kind, else the Single's formats; pickup tags always use
the Single's. `render_name_tags` passes a Volunteer check-in's `position` (`team.get_position`) into
the template context, so print Jinja reads no team assignment. The Team tab's `team.get_team` reads
assignments with `get_all`, because Church Check-In has no DocPerm on Ministry Team Assignment; it
gates on Event read.

`cit_prayers/prayer_access.py` holds the Prayer Request Visibility rules. The Church Prayer Team
DocPerm reads every request; the hooks take back other people's Private requests from a user whose
only role that reads every request is Church Prayer Team. Code that reads past permissions applies
Visibility itself: `get_community_filters` for the community page, `has_webform_permission` and
`create_prayer`, and `WHOLE_CHURCH` only for bulletins (`cit_bulletin.py`). A request shows
on the community list and in bulletins only while it is open, approved for the list and not past its
end date (`prayer_access.get_open_request_filters`). A guest request starts with Approved for List
off.

Prayer Request `prayer_count` belongs to `cit_prayer.recount_prayers`. Prayer locks every request that
its old and new topics name, in name order, in `validate` (and `on_trash`), before it writes topic
rows. `on_update` and `after_delete` count the distinct Prayers with a locking read, which the
Prayer Topic `topic` index keeps to one request, and write the count with `update_modified=False`,
so praying does not move a request up the lists that sort by `modified`. `CitPrayerRequest.validate`
reads the count back with a lock, so a stale form cannot undo it. A desk save that adds a topic
needs read on that request, because child tables skip User Permissions. Moderation uses only
`approved_for_list` (permlevel 1), which Church Staff cannot set, also from the list Edit action.

## Confidential records

Only their own roles (`confidential.ROLES`) open a Discipline Case and the pay records
(`confidential.DOCTYPES`). Church Manager and System Manager have no right on them. Frappe has ways around
the permission rows, so each is closed:

- The setup wizard gives its first user every role. `confidential.setup_wizard_complete` takes these away
  again, and a role profile gives them back on the save.
- Frappe emails an @mention with no permission check. `refuse_mentions_of_outsiders` (Comment validate)
  refuses a comment that mentions a user who cannot open the record.
- The mail about a mention or an assignment stays in Email Queue, which a System Manager reads.
  `name_only_the_record` (Notification Log before_insert) leaves only the doctype and the ID in it.
- An Auto Email Report runs as the user that it names, or as Administrator. It is refused when it is saved,
  and again when it is sent, because its report can change in between.
- The report Permitted Documents For User reads as the user that it names. `reader_query_conditions`, a
  query condition on each of the doctypes that is no table, shows only what the reader may read too.
- Frappe refuses to delete a person whom a record names, and says which record.
  `refuse_deleting_a_named_person` (Person on_trash) says the same sentence for every kind of record.
- The Links window of a form says how many records it leaves out. `connections.get_linked_records` says
  nothing about them.
- A public file opens for anyone with its URL, so an attachment must be private
  (`member_access.PRIVATE_ATTACHMENTS`).
- A delete leaves a copy in Deleted Documents, which a System Manager reads and restores.
  `confidential.keep_no_copy` (`on_trash` of every doctype) drops the copy of the record, its files and its
  comments.
- A System Manager reads every Version row, so the doctypes do not track changes.
- A ToDo, a list filter, a report, a chart, a card or a board can hold a name or an amount of a record, and
  a System Manager reads them all. The hooks on `confidential.SUBJECT_FIELDS` show each only to a user who
  may read such records, and a task or a file (`NAME_FIELDS`) only to one who may read its record.
- A web form shows and takes records with no permission check, so `refuse_web_forms` refuses one that names
  these doctypes.

A new confidential doctype goes into `confidential.DOCTYPES` with its child tables, into
`PRIVATE_ATTACHMENTS`, into `permission_query_conditions` and into both AI lists.
`tests/test_confidential.py` fails until it makes one, and then tries each of these ways.

## Church discipline

A Discipline Case (`cit_people/doctype/cit_discipline_case`) has one DocPerm, Church Discipline's,
with no share, email or export right, and it keeps no Version rows. Church Manager and System Manager
have no right on it, but a System Manager can give themselves the role. No leader opens or lists a case
about themselves (`has_case_permission`, `case_query_conditions`). The login on their Person tells which
one it is, so only a System Manager takes their own login off a person. Keep a case off the Person timeline
(`history.py`) and out of `global_search_doctypes`, and add no report, card or chart over it for
another role: each would show a case to people that the church did not choose. It is in `privacy.RECORDS_ABOUT_THE_PERSON`
and in both AI lists (`private_doctypes.RECOMMENDED` and, through its Person link, the recommended
Flow knowledge blocks); the `add_church_discipline` patch adds it to the lists of existing sites.

`stage` is the stage of the latest step (`CitDisciplineCase.set_stage`), so change it only through
the steps. A save that changes `status` to Removed from Membership makes the person an inactive
Contact with the Inactive Reason Removed from membership (`remove_person_from_membership`), as a
confirmed Member Transfer out does. A leader may hold no write on Person, so it saves the Person
with `ignore_permissions`, after it refuses a person whose church the leader cannot see. The same
save ends the person's open positions that give a role profile, so a removed leader loses the role at
once: a position whose end date is today has ended (`has_ended`).

The role comes from positions (`cit_people/position_profiles.py`). A Position Type's `role_profiles`
(permlevel 1, written only by System Manager) go to the login of each person who holds the position
today, and leave it when no position of theirs gives them. New sites and the `add_church_discipline`
patch give Pastor, Elder and Deacon the Church Discipline profile (`STARTER_PROFILES`). A Person save
syncs its login, the daily job and `after_migrate` sync every holder (`sync_all_role_profiles`), and a
change to a type's profile syncs its holders. A profile that no position of the person gives, open or
ended, stays as a System Manager set it. A user whose roles were given by hand (a member, the setup
wizard's first user) gets the profile's roles, not the profile, because Frappe drops every role outside
the profiles when a user gets a first profile, and keeps the roles of a user left with none.

Only a System Manager changes a User's roles, so only a System Manager gives a login such a position.
`refuse_giving_a_role_profile` (Person validate) refuses a save that starts or lengthens one for a person
with a login. `refuse_linking_a_holder` refuses a login for a holder: a link, Invite to Portal and a merge with
a person who has a login. A sign-in does not link a Website User to a holder (`accounts.find_or_add_person`),
because the office can change the person's email address first. A merge of Position Types moves the
holders in SQL, past these checks, so `CitPositionType.before_rename` lets only a System Manager merge
into a type that gives a profile. The validate check steps aside for
`ignore_permissions` saves, so code that saves a Person that way must not take positions or a login from
a request.

## Payroll

`cit_payroll` records what the church pays. The core stores, adds up, posts and protects, and it never
decides a tax. `packs.RecordOnly` takes the lines that the treasurer typed. A country's pack is one class
that extends it and works the lines out, named in the `churchit_payroll_packs` hook under the country's
code. The employer's country picks the pack, never the site's. Keep a word of one country, such as a tax or
the number of a form, in its pack: `test_packs` fails on one in the core.

**Only its run changes a pay slip.** Submitting a Pay Run freezes the slips, posts one Expense for each
expense type and makes the due items, and one cancel undoes all of it. `save_from_run` is the one way to
save a slip, and no role has the right to. A draft stores only the slips that somebody typed on, added or
skipped: `roster.Roster` makes the others each time the run is read, with the workers' newest
amounts. So never count on a stored slip or total before the submit, and take every sum from the lines of
submitted slips (`lines.py`).

**Whose turn it is** (`turns.py`) is worked out from the slips of submitted Regular runs, never from the calendar
alone. The submit marks each slip that settles its pay period (`Cit Pay Slip.settles_period`, `settling.py`): regular
pay always does, a gift or a skip only when the usual payday is there. The next period follows the last settled one,
and `paydays.py` learns the usual payday from the last six slips, so one that moved for a holiday changes nothing.
Test a change of these rules with `tests/payday_church.py`, which runs years of paydays without a database.

A submit, a cancel and each window of the run take a lock and then call `refuse_old_reads`, because a
request that waited for a lock still reads the state from before the wait. It skips a locked run: somebody
who waits for the employer's lock holds the run that they are submitting, so waiting for that run would end in
a deadlock (`test_two_people`). Start a new method that changes a draft with `slip_window.get_draft`.

A slip line keeps only an expense type of its own. The employer's usual one is looked up when the run posts,
so an amended run follows a corrected employer. An Opening run counts in the totals and never settles a pay
period. A slip does keep how often the worker was paid (`pay_frequency`): the next payday and its days are
worked out from earlier slips, which a change on the worker must not move.

**Money.** More people read Expenses than pay, so an Expense of a run names nobody. It refuses a cancel, an
amendment and a copy by hand, and only `flags.from_pay_run` lets it be below zero. The withheld money
leaves the funds together with the pay, so recording a payment (submitting a due item) posts nothing. An
Opening run posts nothing at all.

**A worker has no link to a Person.** Remove Personal Data and a merge rewrite the name on every record that
links to a person, and a tax record has to keep its name. Copy from a Person copies the name and address
once.

**Regular Pay** rows count from their date on: the newest row for each item, kind and Owed To
(`regular_pay.get_key`) that starts by the last day of the pay period, whatever day the payday is. A raise is
a new row, so an earlier payday still finds its own amount. A row whose key changes would bring an older one
back, so `regular_pay.part_renamed_rows` ends the old line with a row of 0. A row that somebody typed in the
window of a run knows that run (`typed_on_run`) and moves with its payday. One that was typed on the worker
stays where it is.

**The year.** `year_totals.get_item_key` decides which lines are one item, for the print of a pay slip and the
Payroll Register. `get_year_lines` checks the right to read the worker itself, because Frappe's print page
renders the slip that the browser sends.

**Packs that work out the tax.** `cit_payroll_us/pack.py` is the only one. A slip that it calculates stores just what
somebody typed for that payday, and `get_lines` works out the rest on each read, so the submit freezes the newest
numbers. The name of a pay item says how it is taxed (`cit_payroll_us/items.py`), never a switch on the screen. The tax
answers of a worker are dated records: a final slip was worked out with those of its payday, so a change is a new
record. `withholding.py` uses `Decimal` and rounds once, like the IRS tables that `test_withholding` compares it with.

**Tax tables.** The rates of a year are a file in the pack's `rates` folder, with worked examples in it. `TaxRates`
(`tax_tables.py`) loads the files on install and migrate, and each day looks for a newer one on `version-16`. The
highest revision for a payday wins. A church can make its own table, which a published one replaces later. A run
without a table for its payday stops. Follow `.github/payroll-yearly-update.md` each December.

**What is due.** `RecordOnly.get_due_items` names what one run leaves to pay. A form about more than one run, or about a
worker, is a `packs.Form` with a key: `due_items.update_forms` adds, changes or takes off its one open item whenever a run
is submitted or canceled, or a worker is saved. A pack with `combines_payments` shows the open payments to one payee with
one due date as one. The two Notifications (`reminders.py`) name no worker, payee or amount, because the mail stays
where people without a payroll role can read it.

**Who can see pay.** Only Church Payroll and Church Payroll Editor have rights on the pay records, with no
share or email right (see "Confidential records"). The positions give the two roles while `enable_payroll`
is on (`position_profiles.SWITCHED_PROFILES`), and only a System Manager switches it, in the window that
`access.py` serves. The switch decides who gets a role and what the dock shows, never what a role may open.
Add no report, card or chart over pay for another role. A report over pay has Cit Pay Run as its
`ref_doctype`, which nobody may print, because Frappe keeps the HTML of a report's PDF in the Access Log,
where a System Manager reads it. It also refuses to run in a job, because Frappe attaches the file to the
report.

## Follow-up cards

`followup.add_card` is the one way code opens a card. `followup.start_cards` is the one way an event
about one person reaches the workflows that start on it; the daily `start_smart_list_cards` job reads
the On Smart List triggers itself and calls `add_card`. A person has one open card per workflow:
`add_card` and the card's `validate` both ask `followup.get_open_card`, which locks the Person row,
because a plain read answers from the job's older snapshot.
`followup.on_sign_up` queues `start_sign_up_cards` after the commit for each attendee Person a
Confirmed sign-up gained (Signed Up, by Event Type), so it runs as Guest after `/register` and the
person-linking job. `CitFormResponse.process` starts the Form Submitted workflows of its Question Set.
In both, a shared Event or set follows up at the Person's own church.

A workflow's Actions table sends an email or a text, adds the person to a group, or tags them when a
card opens, reaches a step or closes. The card's `after_insert` and `on_update` call
`followup.queue_actions`, which queues `run_actions` after the commit only when the workflow has an
action for that event or another workflow starts on it. `followup.close_quietly` closes a card with
`flags.closed_quietly` and queues nothing: a merge closes the repeated cards with it, anonymizing
closes the person's open cards with it, and emptying a Connection Card closes the open cards that it
started, so no tag, group or new card is made for them. A job that was queued before the emptying does
nothing either. The job runs as the saver, Guest
after a connection card, and writes with `ignore_permissions`. Pass the event as `run_on`:
`frappe.enqueue` keeps an `event` argument for itself. Each action is logged once in a Follow-up
Action Run, inserted first under the unique key `<card>:<row>:<event>:<step hash>` (a short sha256
of the step, because a step name alone can fill a Data field), then run under a savepoint and
committed on its own: a failure rolls back to the savepoint and logs Failed, a send that reaches
nobody logs Skipped, and nothing is retried (Frappe still reruns a job after a deadlock; the keys
skip the actions already committed). Sends go through `send()` with the card as source, the key
`<row>:<event>:<step hash>` and `{{ step }}` in the context; the workflow checks the text and the
Email Template placeholders on save. Add Tag writes `_user_tags`, read with `for_update`, and the
Tag Link itself, because `DocTags.add` checks write on the Person as the session user; the Tag Link
insert refuses a tag that does not exist. A Step Reached or Card Closed trigger names another
workflow of the same church (and for Step Reached, optionally one of its steps); `run_actions` then
calls `start_cards` with the card's workflow as value and its step. A desk alert is still a
Notification on Follow-up Card. Deleting a card deletes its runs, and anonymizing blanks the `error`
of the runs of the person's cards (`privacy.forget_records_about`), because a failed text's error
can hold the number. It also blanks the reason of a card that a record it deletes started, such as
a Connection Card, because the reason can quote the guest's message.

The workflow owns its Kanban Board: `CitFollowupWorkflow.sync_board` rewrites its columns and filters
on every save, so never edit the board by hand. The form hides the workflow's Board link; Open Board
opens the board. A Follow-up Action Run takes its title from its card (`title_field` card, a Link),
never from a stored copy of the person's name: a run has no Person link, so Remove Personal Data
would not rewrite a copy. `Cit Follow-up Card.step` stays a Data field, because Kanban v2 takes columns
from the board, not from Select options. Frappe checks a Dynamic Link before `validate`, so a
trigger's `value_type` is set in the workflow's `_validate_links` override from
`followup.VALUE_TYPES`. Moving a card closes its ToDos and assigns through
`assign_to._add(ignore_permissions=True)`, as Assignment Rule does. `has_card_permission` reads
`_assign` from the database: a form sends none, and a caller could send a forged one. A past
assignee (a ToDo that is Open or Closed, not Cancelled) may read the card but not change it, and
`CitFollowupCard.onload` sets `__onload.read_only` so the form opens read only. Removing the assignment
cancels the ToDo, so that volunteer loses the card.

## Connection Cards

The Connection Card web form saves as Guest, and `CitConnectionCard.process` runs as a job after the
commit, as the sender, writing with `ignore_permissions`; anything it reaches (`start_cards`,
`add_card`, the Follow-up Card hooks) must work as Guest. Guest input never changes an existing
Person: a card links only on `is_strong_match` and otherwise adds a Visitor and records Possible
Duplicates. A card that adds a Visitor copies its `how_heard` to the new Person only. A strong match
keeps the person's own value. The honeypot is checked in the job, because `accept` returns the saved
document to the sender.

Frappe fills web form fields from the query string but drops it when it redirects `/<route>` to
`/<route>/new`, so a link carrying `?church=` points at `/new`. Web Form Field has no Table
MultiSelect: the form shows the table as a Table field and draws checkboxes from the options Frappe
lists for its Link column (`cit_connection_card.js`).

`CitConnectionCard.record_consent` turns the Stay in Touch ticks into Given (Church News, method Web
Form) for the card's person, desk cards included. A tick counts only for an address or number
already on the person's record (`contacts.get_holders`, phones on `digits`), and never overrides a
withdrawal on record, because guest input cannot prove who ticked it.

A card can also come from another app through `people_provider.receive_contact` (see
"Integrations"). Its Consent section (`consent_method`, `consented_at`, `consent_wording`, each set
once) gives the How, Recorded On and Notes of the Given that `record_consent` writes; blank is Web
Form, at the time of processing. `last_name` is optional on the doctype but required on the web
form. The matcher links no card without one, so the card's follow-up reason asks for it.

The card also shows the app that sent it (`source_app`) and the language in which the person
answered (`answer_language`), which the follow-up's reason names for whoever makes the first contact.
The language is text, its name in Frappe's Language list with the code, and never a Link, because a
language that Frappe does not know must not refuse the contact. The field is not named `language`:
Frappe prints and emails a record in the language that a field of that name holds.

`people_provider.CONTACT_RULES` holds the rules of such a contact, for an app on this site and for one
on another website. `check_contact` refuses a contact that breaks one, with a sentence that names the
key and never holds the value: a plain `frappe.throw` on this site, because the other app takes every
other error for a fault, and `ContactRefused` between websites. It ignores a key that it does not know,
keeps an unknown code of `wants` as text in the message, and gives a contact without a church to the
main church.

A field that the church made mandatory (Customize Form) is no such rule. Nobody can fill it in for a
contact, and nobody sees the error of a job. So each record that code makes for a contact is inserted
with `ignore_mandatory`: the card, the Visitor, the possible duplicates, the follow-up and the consent.
A Visitor still needs a first name (`matching.insert_visitor`). Whoever saves such a record in its form
fills the field in.

No card is refused for age, and nobody has to give one: everyone counts as an adult until something says
otherwise. `under_adult_age` puts a notice on the card's form and at the start of the follow-up card's
reason (`describe_request`). It recommends talking with a parent or guardian first and never requires
it, so keep it blue. The guest sets it with the web form's gray box ("Under 18?"),
`people_provider.receive_contact` when the other app says that `is_adult` is false, and `process` when the
church itself knows the card's person as a minor. `derived.is_minor` is that rule, also for
`people_provider.get_age_status`: a known age counts alone, and without one, somebody with the Life Stage
Child is a minor. The Adult Age in People Settings, 1 or more, is the only number: other apps get it
from `people_provider.get_adult_age` or `connected_sites.get_connection`, so write no age of your own in
code.

The other app knows its card only by the `reference`, on this site and from another website.
`people_provider.get_contact_status` answers `waiting` for a New card, `done` for a processed one whose
person is still there, `unknown` when no card has the reference, and `gone` for everything else.
`withdraw_contact` works in every status: it takes back the Church News that the card gave, unless the
person said yes again later, empties the card and tells the church office. One runs at a time, and never
beside the removal of a person's data, because each locks the place of its card's notices, where another
one leaves its own. So it locks the row of the card's DocType first (`privacy.wait_for_other_removals`)
and then the card. When the card's job ended while it waited, it raises `DocumentLockedError`, because
its older snapshot does not show what the job made, and the other app calls again. When staff deleted the
card by hand, `withdraw_deleted_cards` does the same for the person whom the card added, from the copy
that Frappe keeps in Deleted Documents. `privacy.forget_deleted_cards` deletes that copy, and the copies
of what they deleted from the card before. It takes a whole UUID and the sender of the card, so no app
reaches the copy of a card that another one sent. Frappe gives the number of the last record again, so a
delete by number counts only the copies made while that record was there.

`privacy.empty_card` is the one way to empty a card. Removing a person's data uses it too, for a card
that has a `reference`, so the other app hears `gone`; a card without one is deleted. The card gets the
status Withdrawn and keeps only `KEPT_ON_AN_EMPTY_CARD`. Nobody can save it again, and the same contact
from the other app makes no second card. Each follow-up that the card started closes and keeps only
`KEPT_ON_AN_EMPTY_FOLLOW_UP`, with the person's name as its title, because the church decides about the
person. So a new field of the two doctypes is emptied by itself, and one that must stay goes in these
lists. What Frappe and the staff keep about these records goes as well: their history, comments, files,
emails, to-dos, notices, logs (`COPIES`), AI suggestions and Flow chats. While Flow's server cannot be
reached, a card with such chats is not emptied, and the other app calls again. An email or a comment that
staff save at the same moment comes to the emptied card, so the daily `privacy.delete_late_additions`
erases such a card again, and deletes the notice of an assignment that Frappe's own job wrote after the
withdrawal. What they add more than ten minutes later stays. `test_privacy_cards`
searches the whole database for what the person wrote, and plants a row in each table that can name the
card. A new table fails there until `empty_card` deletes its rows or `STAYS` says why they stay.

`tell_card_keepers` leaves a bell notice with each enabled login that looks after the cards of a church:
each Church Manager and Church People Editor with access to that church, or else each System Manager.
It tells them about a card of another app that started no follow-up (an open one that another card
started does not count), and about a withdrawal. When a person stays after one, the notice goes to the
church where they are now, because only its staff can remove them. The person's own request makes the
notice, so it names nobody, its owner is Guest, and it is in the language of its reader.

A card from an app on another website has `connected_site`, which only
`connected_sites.receive_contact` sets. That app can read the status of, and withdraw, only its own
cards, and a registration with cards cannot be deleted.

A card can come from a Connection Card Photo (`card_photo`, set once, filled by `drafts.make_draft` or by
Copy by Hand on the photo form). `validate` refuses a photo that the user cannot write or that has its
card already, and
`after_insert` marks the photo Imported, so only a person's save links it. Deleting a card deletes
its photo. See "AI", Card capture.

## Forms

A Question Set with Publish as a Form is answered at `/form/new?question_set=<name>`, the `form`
Web Form (`cit_setup/web_form/form/`). The question set is a hidden Data field, never a Link, and
the page draws the questions from the guest GET `cit_form_response.get_form`, which answers only for a
published set and refuses a members-only one to anyone without a Person. `CitFormResponse.validate`
checks the same on insert only, so a later change to the set never blocks a save, and rebuilds the
answer rows with `questions.set_answers`, so the browser sends no label or unknown question. A
member's response takes `session_person()`. `CitFormResponse.process` runs after the commit as the
sender, as `CitConnectionCard.process` does: it locks the response, returns unless it is New, links or
adds the person (source Form) through `matching.find_or_add_person`, sets Processed and starts the
follow-up. Responses to a shared set have an empty church, so every church sees them.
`restore_payment_fields` keeps `amount_paid` and `payment_status` as code stored them. A saved,
published set links to its form as Open Form in the form sidebar (`cit_question_set.js`).

## Church Emails, consent and bounces

A Church Email works out its recipients when it is sent, all from its own church: its people, one
of its groups, a smart list, or Chosen People that `validate` checks on save. A smart list is read
only through `smart_lists.get_people(report, church)`, which applies `church_filters` and leaves out
the dead. Unsubscribes are Email Unsubscribe records against a church, and `newsletter.email_church`
is the one place that says which church: the root church on a single-church site, where records
carry none.

Include Their Households (`include_household`) adds the living members of each recipient's Family
through `household.members`, limited to the roles in Household Members. On a multi-church site, only
the message's own church's people are added. Consent applies to each added person in
`get_recipients`.

A Church Email fills placeholders with `sending.render` (see the `sending.py` docstring). Never
render it with `frappe.render_template`, and keep `sending.check_placeholders` in `validate`.
Preview and Send say who a Church Email leaves out and why (`sending.get_left_out`, which uses the
same address rules as `get_recipients` through `get_usable_emails`), naming people only through
`frappe.get_list`. The Template picker offers only Email Templates that pass
`sending.uses_only_placeholders`. `{{ church_name }}` is also the name of a Jinja method, so Frappe's
email dialog, which fills an Email Template with only the document's fields, gets it from
`sending.ChurchNameInEmailTemplates` (extend_doctype_class on Email Template). An unsubscribe link's words come from
`newsletter.get_unsubscribe_label`, which decides with `withdraws_one_purpose` as `unsubscribe` does.

Each copy is a Communication with reference Person and a timeline link to the Church Email.
`sending.get_people_sent` reads those links to decide who already got it, and a delivery commits
every batch (100 emails, or each text, sent before its commit), so a rerun never sends twice. Do
not create or delete these Communications any other way. Anonymizing blanks a copy's address and
text and keeps the copy. People sharing one address or number get one copy, recorded on the first
of them by Person ID.
Frappe's `send_sms` writes an SMS Log only for numbers the gateway accepted, so a text copy's
`delivery_status` is Sent or Error from that log. `get_people_sent` leaves out Error copies for the
Number Sent count, and a delivery asks with `include_failed=True`, so a failed copy is never sent
again.
Texts go through Frappe's public `send_sms`, so the SMS Settings Allowed Roles apply in the job, and
`require_sending_set_up` checks them at click time. The scheduler only claims and queues `deliver`
on the long queue; a job that times out stays Sending for the stalled retry.

Any other record that messages people calls `sending.send(people, channel, purpose, source, *,
key=..., ...)`, with every argument after `source` as a keyword. It applies consent for the channel
and purpose (`sending.get_recipients`, which a Church Email uses too), fills placeholders like a
Church Email plus the names in `context`, and keeps each copy as a Communication on the Person,
linked to `source`, with `key` in the Custom Field `send_key`. It locks the source row and skips
everyone who has a copy for that source and key, so a rerun sends nothing and a new key (a
reminder) sends again. It does not commit. A text leaves at once, so a caller that texts many people
calls `send` once per person and commits after each, as `Delivery.send_all` does: a rollback after a
text left forgets its copy, and a rerun texts that person again. Church Email copies keep a blank
`send_key`. New code that messages people uses it, not `frappe.sendmail` or `send_sms`, so consent
and the copy apply. Giving statements are the exception: they are tax receipts, so
`CitGivingStatement.send_by_email` sends them with `frappe.sendmail` and the Giving Statement Email
Template, as Online Donation sends its receipt, with no consent check (a global unsubscribe still
stops them; see "Giving and the fund ledger").

No message goes to the own address of a child with an active Pickup Restriction, because the restricted
person may read it. `message_readers.get_message_readers(people, channel)` says who gets the messages meant
for each person: the person, or for such a child the household Adults whom no restriction on the child
names and whose address no restricted person holds too, or nobody. `send` applies it and fills the
copy with the child's names, and it returns the child, not the Adult. A Church Email applies it in
`get_readers`. Code that calls `frappe.sendmail` itself (sign-up answers, ministry team emails, receipts,
giving statements) takes the addresses from `message_readers.get_message_emails` or `get_message_email`, never
from `contacts.get_primary_email`, which only says what is on file. Where only an address is known, such
as in a Notification or an email that someone typed, `consent.closed_values` says which ones not to use.
Code that adds a household's members to a message takes them from `message_readers.get_household_members`,
which leaves out the restricted person. Never tell the sender why a child got nothing: Church Staff may
not read a Pickup Restriction.

`send(..., PUSH, ...)` sends a push notification: *subject* is the title and *text* the plain-text
body (a push with no text is refused). A click opens *url*, a page of this site. Without it the
click opens `source.get_url()`, the desk form, which members with only Church User cannot open, so a
caller that pushes to members passes a member page. It reaches only people whose Person has a User
with a subscribed browser while `push.is_push_on()`, and a copy no browser took is Error. A push
copy is a Communication with medium Other. Push leaves after the commit, so a caller needs no commit
for each person. Send email or a text to the people `send` did not return, as paging does. No
feature sends push notifications yet; a caller adds Push on purpose (a leader's group message
refuses it).

Every group message goes through `send` with the purpose Group Messages
(`cit_communication_purpose.GROUP_MESSAGES`, which cannot be deleted): a leader's message, the daily
attendance reminder, a join request to the leaders and the decision to the person. A leader's
subject and text are `context` values, never template source. A leader's message takes the name of
its Comment on the Group as its key, so the same words sent twice both go out. `send` sends nothing
for an empty list of people.

Every message to volunteers goes out under the purpose Serving (`cit_communication_purpose.SERVING`,
which cannot be deleted). Ministry team request and reminder emails keep no consent check, because
an email consent check for a new purpose would stop every request in a church with
`contact_only_with_consent`, and they go only when the site can send email. Each assignment is also
texted through `send(..., SMS, SERVING, ...)` while `TeamTexts.is_on` (`paging.can_text()`: the
site can text and the user passes SMS Settings Allowed Roles), one commit after each text. When the
site can text but the user cannot (`TeamTexts.is_held`), a run skips the people who allow Serving
texts, so the daily job sends them the email and the text and no text is lost. A gateway error is
logged and turns the texts off for the rest of the run.

A sign-up reminder (`cit_event_sign_up.send_reminders`, daily) goes through `send` with the purpose
Event Registrations (`cit_communication_purpose.EVENT_REGISTRATIONS`, which cannot be deleted), to the
registrant's Person only, with the key `reminder` for the email and `reminder-text` for the text, so
a rerun sends nothing. It waits while the site has no outgoing email account. The confirmation and
payment emails answer the registrant's own request, so they go through `send_registrant_email`
instead (see "Event sign-ups").

Consent is answered only by `consent.allowed`, or `consent.allowed_people` for a list. The newest
record decides, ties by creation; a blank-purpose Given never undoes a withdrawal for one purpose.
Recorded On may not be in the future. A Notification has no purpose, so only consent for every
purpose counts, and staff (System Users) are never dropped. An address or number is refused only
when every Person holding it is refused. A household's own address that no Person holds is refused
when every member of the household is refused (`list_actions.get_household_emails`). An
unsubscribe link or an Email Unsubscribe withdraws every holder of the address. A Communication
Preferences switch, and any Given, records only the person who chose it. An Email Unsubscribe made
with `db_insert` runs no hooks, so call
`consent.record_unsubscribe` after it, as `newsletter.set_subscribed` does. Texts and push
notifications are opt-in: with no record for SMS or Push nobody gets them, whatever the church's
setting (`consent.default_statuses`).

An unsubscribe link carries the purpose and the recipient Person, signed (see
`newsletter.unsubscribe`). The Consent Renewal notification asks `consent.is_due_for_renewal`, so
each yes is asked about once, and its signed link (`consent_renewal_link`, a jinja method) runs
`consent.renew`. The Communication Preferences page (`cit_communications/preferences.py`) changes
only the session's own Person and takes no person argument. Its Push column shows only while push
is on and the member has a subscribed browser (`preferences.get_channels`). Church News by email
also goes through `newsletter.set_subscribed`, and a yes to any email purpose lifts the address's
global Email Unsubscribe. Only `newsletter.py` writes Email Unsubscribe records. Ask
`sending.can_send_texts()` wherever the question is whether this site can send texts.

`bounces.record_bounce` reads a bounce report's text, one pattern per format (the `bounces.py`
docstring explains why); a new format needs a pattern and a real sample in `test_bounces.py`. Decide
whether to send to an address only through `bounces.bounced_addresses`. `is_bounced` (Bounced) is
cleared only in `contacts.validate_contact_tables` when a row's address changes; a raw write
(`db.set_value`, `db_insert`) skips that.
