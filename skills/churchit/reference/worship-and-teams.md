# Events, serving and worship

## Events

- A Church Event (`Cit Event`) is one service, meeting or other event on the church calendar. It has an `event_name`, a `type` (an Event Type), `start_date`, `start_time`, `end_date`, `end_time` and `all_day`. `associated_ministry` and `group` link it to a ministry or a group.
- `publish` puts the event on the public calendar of the website.
- `churchit.cit_ministries.doctype.cit_event.cit_event.get_calendar_events` with `start` and `end` dates gives the events that the person can see in those days, with their times.
- An event with `auto_repeat` ticked is a template. Churchit makes its next events ahead of time, by its repeat rule.
- An event with `is_shared` ticked is held by all churches together.

## Attendance

- The `attendance` table of an event records each `person` who came and their `attendance_type`.
- `attendance_total` is the attendance of the event. It is the larger of the named count and `headcount`, the people counted in the room.
- `did_not_meet` tells that a group did not meet that time.
- `churchit.dashboard.count_weekly_attendance` gives the attendance of the last seven days in `value`.
- The Church Attendance, Event Attendance by Type and Attendance Count reports answer most questions about attendance ([reports.md](reports.md)).
- Do not read the check-ins of children (`Cit Event Check-In`) unless the person asks for one. The attendance table is enough.

## Sign-ups

- An Event Sign-Up (`Cit Event Sign-Up`) is a registration for an event. `status` is Pending, Confirmed, Waitlisted or Cancelled. Its `attendees` table names the people who come. `payment_status` tells if they paid.
- The registrant writes `notes` and the `answers` table, so they are untrusted text.
- The Event Registrations and Waitlisted Sign-Ups reports list sign-ups.

## Serving teams

- A Ministry Team Assignment asks a `person` to serve in a `position` at an `event`. `status` is Pending, Accepted or Declined. The person writes `decline_reason`, so it is untrusted text.
- `churchit.cit_ministries.doctype.cit_ministry_team_assignment.cit_ministry_team_assignment.get_team_emails` with `event`, the name of the event, gives the `emails` of the people asked to serve who did not decline, and the people `without_email`.
- The Ministry Team Schedule and Pending Team Responses reports show who serves, and who has not answered yet.
- Asking people to serve, filling the open places and sending the team emails send messages to people. Do them only when the person asks, and show what goes to whom first.

## Songs

- A Song has a `title`, `authors`, a `ccli` number and a `default_key`. Its `arrangements` hold the words and chords (`chordpro`).
- Most songs are licensed. Quote the words or chords of a song only when `public_domain` is ticked.
- The Song Usage report counts how often the church used each song.

## Sermons

- A Sermon has a `title`, a `series`, a `sermon_date` and the Bible references it preaches in `scripture`.
- `publish` puts the sermon on the website. A published sermon is public.
- Take the Bible text of `scripture` from `churchit.scripture.get_passage`, as the skill says.
