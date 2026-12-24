<div align="center">

<img src="./churchit/public/media/church_logo.png" alt="Churchit logo" width="128" height="128" />

# Churchit

**A fully open-source church management system built on the [Frappe Framework](https://frappe.io/framework).**

[![Discord](https://img.shields.io/discord/1513373810685116466?logo=discord&label=Discord)](https://discord.gg/YxpdU6qM5w)
[![Matrix](https://img.shields.io/matrix/the-church-app%3Amatrix.org?label=Matrix%20Chat)](https://matrix.to/#/#the-church-app:matrix.org)
[![Static Badge](https://img.shields.io/badge/YouTube%20-%20red?style=flat)](https://youtube.com/channel/UCnz8vdrDuI-msXF479NSerg)
<br />
[![GitHub License](https://img.shields.io/github/license/meichthys/churchit)](https://github.com/meichthys/churchit?tab=readme-ov-file#-license-mit)
![GitHub contributors](https://img.shields.io/github/contributors/meichthys/churchit)
![GitHub last commit](https://img.shields.io/github/last-commit/meichthys/churchit)
<br />
[![Static Badge](https://img.shields.io/badge/Demo%20-%20User%3A%20demo%40demo.com%20%7C%20Pass%3A%20Matthew10%3A8b%20-%20black?style=flat)](https://demo.churchit.app)

[Demo](#-demo) · [Features](#-features) · [Screenshots](https://churchit.app/screenshots.html) · [Roadmap](#-feature-roadmap) · [Install](#-installing-churchit) · [Get help](https://discord.gg/YxpdU6qM5w)

<img width="900" height="504" alt="churchit-tour" src="https://github.com/user-attachments/assets/a636d7d1-6224-4df6-b148-4c3d5818b86e" />

</div>

> [!NOTE]
> **This project is looking for additional developers!** If you are interested in contributing, please reach out on the [Discord](https://discord.gg/YxpdU6qM5w)/[Matrix](https://matrix.to/#/#the-church-app:matrix.org) chat, or [open an issue on GitHub](https://github.com/meichthys/churchit/issues/new).

## 🧪 Demo

If you would like to test out the current state of the application, you can try our Demo instance. Please keep in mind that this project is under active development and that there will likely be rough edges, bugs, and incomplete features. If you come across any of these, feel free to report them on our [issue tracker](https://github.com/meichthys/churchit/issues).

[![Demo](./churchit/public/media/demo_button.png)](https://demo.churchit.app/login)

> When logging in, use the following credentials:
> ```
> Username: demo@demo.com
> Password: Matthew10:8b
> ```
> ⚠️ The demo instance is reset every Midnight (EST)

## ✨ Features

The following features have been implemented in this app (see the [🗺️ Roadmap](#-feature-roadmap) below for future plans):

### People & Families
- Comprehensive person profiles with contact info, photos, life events, school grade and engagement figures (attendance, groups, serving, giving)
- Birthday and anniversary greeting emails, sent on the day, that a church turns on in Notifications
- Membership tracking: how each person is connected (Member, Regular Attender, Visitor, Contact), an Active or Inactive status with a reason, and baptism records
- Family/household management with household roles, spouse sync and authorized pickups
- Church position tracking
- Person Notes in categories that decide who reads them, with alert notes at the top of the form
- A timeline at the bottom of each Person with their visits, care requests, life events, member transfers and connection cards, each shown only to users who may open it
- Follow-up workflows on a Kanban board per workflow, started by a guest card, a first check-in, an event sign-up, a form, a membership change, a life event, a smart list, or a card of another workflow that reaches a step or closes
- Follow-up workflows send emails and texts, add people to groups and tags, and start other workflows by themselves
- Smart lists: saved reports of people with email, Rolodex, group and Church Email actions
- Smart lists filter on skills, ministry teams and team positions, when the membership changed, life events by date, and how many times a person attended since a date (the Attendance Count report)
- Rolodex: each person as a card to search, filter, call, text or email, and saved cards to email, print, edit, check in, tag, assign or add to a group
- Skills, interests and spiritual gifts on each person, with twelve starting spiritual gifts
- Church fields: a System Manager adds the church's own Person and Family fields with Customize Form
- Relationships to people in other households, such as grandparents, shown on both people's forms
- Pathways: ordered steps, each a smart list, with a progress report; an Assimilation Funnel report
- Care requests with a caregiver and due date, an email to the care team for each new request, a Care Board that shows them by status, and background checks a position or a group can require
- Church discipline cases with dated Matthew 18 steps, open only to the pastor, elders and deacons, whose positions give them the Church Discipline role; a case closed as Removed from Membership makes the person an inactive Contact
- Duplicate warnings, merging with a choice of the value to keep for each detail, and imports from Planning Center, Rock RMS, Breeze or a spreadsheet
- Envelope numbers, unique in each church, that find the giver in a gift's Person field
- Remove Personal Data on request or after a set number of inactive years
- A Map of Addresses
- Contact Verification cards: two printed cards to a page for people to tick, correct and sign, a QR code that opens each returned card in the desk, a second QR code that lets the person update their details online, and a Contact Verified On date on each person
- Portal invitations: invite people to a self-service portal

### Groups
- Group types (Small Group, Class, Support Group, Youth Group) that fill in a new group's defaults
- Group meetings are Events: Set Up Meetings makes a group's recurring schedule, and the group shows when and where it meets
- A capacity, a closing date and leader approval for each group; members ask to join from the portal or from the public Find a Group page
- Find a Group: a public page with a map and type and day filters, which shows the city of each group's meeting place but never the street
- Lead a Group: on the portal, leaders see their members, record attendance, approve or deny join requests and message their group. They get a reminder the day after a meeting with no attendance recorded
- Group files: leaders share private files with the members of their group on the portal
- Background checks that a group can require of its leaders or of every member
- A Group Attendance report, and a group filter on the attendance reports

### Portal & Website
- Portal invitations "Invite to Portal" auto-creates a user account and sends a welcome email
- A member app at /portal, built with Frappe UI, for phones and computers: the member's week (sign-ups, serving, group meetings and notices), a check-in pass that shows each person as they are checked in, personal details, a member directory with per-person sharing, communication preferences, prayer, care and benevolence requests, event sign-ups and attendance, serving, groups with the people in each group, group leading, room requests, Bible memory practice, a Bible reader, bulletins, pledges and giving statements
- The member app updates by itself when something changes (a waitlist place, a check-in, a join request), and takes its colors from the website theme
- Household adults add their children on My Household
- Save contact on each Member Directory entry: a contact card with only the details the entry shows
- Forms: publish a Question Set as a web form for anyone or only members, with an optional price, and follow up each response
- A guest Connection Card with a QR code (staff can also photograph a paper card and type it from the photo, or let AI draft it when AI is on), a one-time link for a person to update their details without a login, and new portal logins linked to their person
- A notice on the Connection Card and the follow-up card of someone under the Adult Age in People Settings (18 at first), which suggests talking with a parent or guardian first
- Other IBTools apps on the same site, such as Evangelizeit, give Churchit the people who ask for contact as Connection Cards, with the language they used and how and when each person agreed to be contacted. The office gets a notice when such a card starts no follow-up. If the person withdraws the request, Churchit empties the card. The member app shows the other apps that a member can open
- An app such as Evangelizeit on another website can connect too. Once a System Manager, or a Church Manager who can see every church, approves the app, it can send Connection Cards. If a member links their account, it can also see the member's church and whether they're an adult
- Anonymous prayer request submission (no login required)
- Publishable beliefs/statement of faith
- Members-only web pages: tick Members Only on a Web Page, and visitors go to the login page
- Turn each shipped website page off in Churchit Features: the page answers "Page not found" and its menu, footer and portal links go
- Turn the whole public website off in Churchit Features when the church has its own website: visitors get the login page, and members keep the member portal. A new site starts with the public website off
- A Watch Live page (/live) that plays the church's live stream, or a branch's parent's, and a Watch live button on streamed events in the calendar
- Publishable missionary profiles with sensitive-info redaction
- One look for the website and the member app, set like a printed bulletin, in a palette the church picks: **Churchit** (the default), **Harbor**, **Meadow**, **Indigo**, **Vesper** or **Slate**, or Frappe's plain **Standard** colors. Pick one in the theme picker under Website Settings → Website Theme, preview it first, or duplicate a theme and change its colors. Each has a light and a dark mode; visitors switch with the sun/moon button in the navbar, and it follows their system setting until they do
- A home page that welcomes visitors: when and where the church meets, what is coming up, recent sermons with the podcast, announcements, ministries, next steps and how to visit. It is built from blocks that a church moves, retitles or hides in the desk, as with Frappe's own page blocks
- Website pages update by themselves when staff publish or change an event, a sermon or announcements: the home page, the Calendar, the Sermons, Announcements and Register pages

### Events & Attendance
- Event tracking with types, scheduling, person & item sign-ups, check-ins, and attendance tracking
- Event registration: guests and members register on the public Register page between open and close dates (the page is not in the website menu until you add it), and bring their household or others they name
- A capacity for each event and each selection (such as Adult or Child), limited sign-up items, a waitlist that fills freed seats, and sign-up approval by staff
- Prices for selections and items, discount codes, early bird and group discounts, a one-click Freely Given discount that makes an event free, and online payment with a Pay now link; Finance records offline payments and refunds
- Registration questions for each attendee, a confirmation email with a calendar file, and reminders by email and text before the event
- Check-In Station: search by name or phone number or scan a Member QR Card, check whole families in with a tap, and add first-time visitors on the spot after the station offers people already on file. Each person shows their grade and allergies, and check-in volunteers also see medical notes and an emergency contact
- A live list at the station that shows the check-ins and checkouts of other stations within seconds, with photos, the booked rooms and a name or code filter. From it, undo, reprint, check out people who have no pickup tag, and page a child's parents by text or email
- Pickup: verify a pickup code, typed or scanned from the QR code on the pickup tag, and record who collected each child. Authorized Pickups and Pickup Restrictions say who may and who may not collect a child, and only a Church Manager can override a restriction
- Age and grade limits on an event, room capacity from its room bookings (warn or block), and a headcount for people in the room who are not checked in by name: the attendance total uses the larger count
- Volunteer check-in from a Team tab that lists the event's accepted ministry team, with the position on the volunteer's name tag
- Self check-in kiosk: a family types its phone number on a tablet at the door, picks who to check in, and takes its name tags. Only Event types that allow self check-in, and only from a set number of minutes before the start to the end
- Pre check-in: a member opens Check-in in the member app, picks who is coming to today's event and shows a QR code at the Check-In Station or the kiosk. The code works only until the event ends
- Name tags: printed per check-in through the browser's print dialog (any printer), or silently in ZPL to Zebra label printers such as the ZD421 via Zebra Browser Print, QZ Tray, or straight over the network. Optional pickup codes for children's ministry print on the tags of children and everyone checked in with them, and on a parent pickup tag; a household keeps one code for the day, but gets a new one at each check-in while a Pickup Restriction protects one of its children. Each kind of check-in (Regular, Guest, Volunteer) can print its own tag. The label layouts are Print Formats a church can copy and customize
- Recurring events: every n days, weeks, months or years, on a day of the month or a weekday of the month (the second Sunday), created weeks ahead for the calendar, with skip dates and room bookings
- Calendar view (Private & Public). The public calendar shows the rooms, a map, an online meeting link and a link to open each event, and it can include the events of branch churches
- A public calendar feed that visitors subscribe to in their phone or computer calendar, for the whole church or one published ministry, with Subscribe and Download .ics links on the Calendar page
- Link-only events that do not show on the calendar, the feed, the home page or the Register list, but open from their link
- Attendance types (Confirmed, Assumed, Absent, etc.)
- Songs with authors, copyright, key, tempo and themes as tags, and a Song Usage report that counts displayed, printed, streamed and recorded uses to copy into CCLI
- Song arrangements with ChordPro chord charts in any key, and slides made from the chart
- Rehearsal charts, recordings and links on each song, which only the people serving at an event with the song can open
- Import ChordPro and SongSelect (.usr) song files, add any of 33 public-domain hymns with chord charts and slides, and export songs as OpenLyrics (FreeShow, OpenLP, Quelea) or ChordPro
- Service plans with song keys, arrangements, section headers and notes for the team
- Reports: attendance by event, attendance by person, event count by type

### Ministry Teams
- Ministry team positions (e.g. Greeter, Usher, Nursery Worker) with the people who can fill each one, and an optional background check rule
- Team needs on each event, copied to recurring events from their template
- Assignments that ask one person to fill one position, with warnings for blocked dates, double booking, missing background checks, the monthly limit and missing email addresses
- Fill Open Needs: one click asks free people from each position's roster, those who served longest ago first
- Request and reminder emails with accept and decline links that work without signing in, texts to people who agreed to get them, and an email to the ministry's coordinator for each decline
- Volunteers who cannot come ask someone else on the team to take their place, from the portal or the request email
- A portal page where members answer their requests, see the plan, notes and rehearsal media of each event they serve at, block out dates once or on repeat (weekly, every other week, or monthly on the same weekday), and set how many times a month they serve in each position
- A calendar link that shows each member the events they accepted in their phone or computer calendar
- Email the Team on an event: one email, in BCC, to everyone asked to serve who has not declined
- Ministry Team Schedule report: what each event needs, who is asked, and which places are still open
- Ministry Team Grid report: several weeks of positions and events in one grid, with a click to fill an open place

### Sermons & Presentations
- Sermon management with slides referencing any church document
- Presentation mode with configurable field display per slide
- Present a song on its own or inside a sermon, one slide for each part and a last slide with the copyright and the CCLI numbers. Visitors see only public-domain songs
- Presentation history tracking with date, presenter, and location
- Audio/video recording support
- Sermon handouts: fill-in-the-blank outlines started from the sermon notes, printed as bulletin inserts
- A sermon library on /sermons, newest first, with a search by title or passage, series images and a page for each sermon with its video (Let's Church, YouTube or PeerTube plays on the page)
- Listeners fill in the handout blanks and add their own notes on the sermon page; the notes stay in their browser
- Sermon podcast: an RSS feed at /podcast.xml of each church's published sermons with audio, for Apple Podcasts, Spotify and other podcast apps

### Bulletins
- Printed bulletins per event: a half-fold Letter sheet with a cover image, verse of the week, welcome and announcements
- Sections switched on per bulletin, with defaults in Bulletin Settings: contact information, church verse, order of worship, church leadership by configurable roles, upcoming events, ministries, missionary of the week (rotated weekly, with override), picked prayer requests, birthdays and anniversaries, and a 2-up sermon handout insert
- Published bulletins for members of the church, to read in the browser or download as a PDF
- Public announcements: a bulletin can share its announcements, and nothing else, on the Announcements page

### Church Emails & Consent
- One email or text to active people, active members, a Group, a smart list or chosen people, each person getting their own copy on their timeline
- Include Their Households: send to the whole household of each recipient, or only its adults
- Email templates, name placeholders, a preview, a test send and a scheduled send time
- Consent per channel and purpose: texts and push notifications need a yes, every email has an unsubscribe link for its purpose, and churches that ask first can send consent renewal reminders
- Bounced addresses and refused texts are marked, and later emails skip them
- See who opened each email copy (Read on the person's timeline) while the sending Email Account tracks it
- Push notifications on members' phones and computers: members allow them per device on Communication Preferences and choose Push for each purpose, and the site sends them itself with Web Push (no outside push service). No feature sends them yet

### Finances
- Collection and donation tracking with fund allocation
- Anonymous donation support
- Payment type tracking (cash, check, etc.)
- Fund management with automatic balance updates on submission
- Fund transfers between accounts
- Expense tracking by category
- Alms request system for financial assistance (asked from the member app), with an email to the care team, an email to Finance when a request is approved, and Benevolence case notes that only the care team reads
- Online giving on /give through Stripe or PayPal, with an optional processing fee that the giver can cover (needs the optional [Payments app](#online-payments-optional))
- Give links and QR codes for a fund, which open /give with the fund and an amount filled in
- Text-to-give: the Finances manual shows how to make your text provider reply to a text with the /give link
- Other ways to give (bank transfer, standing order, mailed check) on /give, per church
- Event registration fees and form payments recorded as collections at the event's church, off giving statements
- Finance can link a guest's online gift to a person, and a cancelled gift Collection marks the gift Refunded
- Non-cash gifts (donated property) recorded with a description and no value
- Funds that are not tax deductible stay off giving statements
- Email every giving statement with its PDF in one step
- Pledge campaigns: members pledge on the portal, and the Pledge Progress report compares each pledge and each campaign goal with the gifts received. Members can give toward a pledge from the Pledges page
- Import giving history from another system, a spreadsheet or a payment processor's export into draft collections
- GL export: map funds, payment types, expense types and the church to accounts, and export a balanced GL Journal as CSV

### Church Payroll
- Pay runs for pastors and staff in any country: type the amounts from a payroll company or an accountant, and Churchit adds them up and prints the pay slips
- For a pastor in the United States, Churchit works out the federal income tax with the housing allowance, and lists what to pay the IRS and to file, with due dates and reminders
- One submit takes the whole cost out of the funds, with no names in the expenses, and lists what the church still has to send to a tax office or a pension fund
- Pay that stays the same comes back on every payday, and a raise can be typed ahead
- Opening runs for a start in the middle of a year, Correction runs for an earlier period, and a Payroll Register for each payday, month, quarter or year that downloads as a spreadsheet
- Off until a System Manager turns it on and picks the positions that give access to pay. Church Managers have no access to it

### Missions
- Missionary profiles with contact info, location, and support details
- Missionary agency tracking
- Support frequency and amount tracking
- Letter/correspondence tracking

### Prayer
- Prayer request management with status tracking and types
- Authenticated and anonymous web-form submissions
- Who can see each request: private, the prayer team, or the whole church
- Prayer recording with topics referencing requests, people, and other records
- A prayed count on each request, shown on the Community Prayer Requests page
- New request emails to the care team and, once a request is approved for the list, to the prayer team; Private requests reach the care team only

### Bible & Study
- A Bible reader in the desk and on the website, one chapter at a time
- Bible translations that keep their own text: the setup wizard adds the free translations that the church picks from the Free Use Bible API list, it lists the KJV first and the BSB next, the text of the KJV comes with the app so a site doesn't download or store it, the default one downloads during setup, each other one downloads itself the first time someone opens it, and a translation that is not free takes an import of a licensed copy that only signed-in users can read
- Downloads from a self-hosted copy of the Free Use Bible API when the site config key `free_use_bible_api_url` names one (the KJV still reads the copy that comes with the app until someone clicks Download Again)
- Bible references typed as plain text (such as `Romans 8:28-30; Psalm 23`) on churches, bulletins, beliefs, sermon slides and Bible Memory, kept as typed rather than reordered or expanded into verses, with their text from the church's default translation
- Bible Memory practice in the portal, with passages managers can assign to people and groups, and a Bible Memory report of a group's progress

### Operations
- Task tracking with document references, assignees, a Tasks Board by status and a reminder to them the day before a task is due
- Work orders for assets and rooms, with priority and requester, and an Open Church Work Orders report
- Equipment loans: check equipment out and in on its booking, and an Assets on Loan report that shows late returns first
- Asset tracking (location, details, status)
- Room booking with approvers for each room, blocked times, and conflicts that an approver resolves by keeping one booking or sharing the room
- Equipment booking (bookable Assets) with a room or on its own, and several rooms for an event from one dialog. Each church names its rooms freely, so two campuses can each have a Sanctuary
- Room setups (such as Banquet or Theatre) and room questions on each booking, and a Setup Sheet to print for the people who set up the room
- A room calendar in the desk, a Room Usage report, and a Book a Room page where members ask for a room
- Letter tracking from people and missionaries

### Reports
- Churches overview (people and family counts)
- People report (filterable by name, family, role, membership, baptism)
- Event attendance by type and by person, with a group filter
- Event Registrations: one row per attendee with the status, the payment and a column for each question
- Group attendance: meetings held, average attendance and attendance rate for each group
- Event count by type
- Room Usage: one row per room booking in a date range with its room, equipment, hours, status and requester
- Weekly Metrics: a stored record of each week's attendance, first-time visitors, members, people in groups and serving, and giving, with charts on the Summary workspace
- Church directory (printable, with photos, roles, family grouping, and other options)
- Person letters, birthdays, current positions, and more

### Administration
- Role-based access: a Church Manager, desk roles for staff (Staff, People Editor, Pastoral Care, Finance, Check-In) bundled into role profiles, Church User for portal members, and Church Check-In Kiosk for a self check-in device
- Optional multi-church mode: branch or satellite churches under one main church, with every record and user scoped to a church (parent-church users can include branches), per-church emails and notifications, and a Locations switcher on the public website
- A people directory shared by every church: any church can look up a person or family, only their own church can change them, and a Churchit Features option keeps each church's people private instead
- Songs, sermons, vendors, rooms, assets, funds and ministries can be shared with every church, so branches reuse the main church's library and give to joint funds, while each gift and expense keeps the church that gave or spent it
- AI is off by default. A Church Manager or System Manager turns it on in AI Settings, and until then Frappe's MCP server stays closed for every app on the site. When AI is on and a System Manager opens MCP, a Church Manager, a System Manager or a person with the Church AI User role can connect an AI app, such as Claude or ChatGPT. The app can see and change everything its user can see and change, and a hosted app sends what it reads to the company that runs it. AI Settings says this before anyone turns AI on. System Managers hear when a person connects an AI app, and the Connected AI Apps report lists the connections. See "AI and your church's data" in Manual: Foundations, and the unpublished starter page "How We Use AI". The [`skills/churchit`](skills/churchit) folder teaches an AI app how to work with Churchit.
- A connected AI app can answer the weekly office questions (first-time guests with no follow-up, people not seen, birthdays and anniversaries, groups that need attention, open team positions and what needs your attention this week), make a smart list from a sentence, brief you on a person or a group, and draft a record or a change. A draft is a link that opens the form filled in and not saved. You check it and save, and the timeline then says that AI helped. Churchit never saves a record for an AI app. A button on the AI Access panel lets a System Manager add one sentence to System Settings Agent Instructions, so that each app reads Churchit's guide first. "Connect an AI app" in Manual: Foundations has a dated list of apps (Claude, ChatGPT, Gemini, LM Studio, Open WebUI, Claude Code and frappectl) with the plan, the training setting to turn off and where the data goes.
- On a Frappe with Flow, Frappe's AI agents (in the development version of Frappe), the same switch stops new Flow chats, Flow triggers and new Flow knowledge sources, and a new Flow chat asks before each change. Churchit refuses a Flow knowledge source on a DocType in the Blocked from Flow Knowledge list of AI Settings, which starts with the records that hold data about people, and warns about a source on other church records. It warns about a Flow trigger that runs as Administrator or watches text that guests or members write, on the trigger and on the AI Access panel. Each Flow Model gets a Privacy Label, your note on what its provider does with the data, and the AI Access panel warns about a model that is Unknown or may train. "AI Setup for System Managers" in Manual: Foundations has a dated guide to AI providers and says how to set a spend limit. The Docker setup can start the Flow server that Flow needs ([Flow server for AI](deploy/README.md#flow-server-for-ai-optional)).
- On a Frappe with Flow, Churchit adds three agents once a System Manager saves a chat model: Church Office, Writer and Private Work. Church Office is for your staff. It reads with your own permissions, answers the same office questions and gives draft links, and it has no web, memory or write tool. Writer and Private Work have no tools. When AI is on and Flow Knowledge Settings has an enabled embedding model, Churchit adds its manuals to Flow, so that Church Office answers how-to questions from them. Flow sends the manual text, and no church records, to that model.
- On a Frappe with Flow and with AI turned on, Churchit's own AI buttons in the desk ask a model for a suggestion, and a person checks it and saves it. They are Describe People (a People list from a sentence), Brief Me (on a person or a group), Draft Note With AI (a Person Note or a Visitation Log from rough notes), Suggest Mapping (the headings of an import file), Find Action Items (Tasks from Meeting Minutes), Draft with AI (write, shorten, change the tone of or translate a text field, and alt text for a web page), Study with AI (discussion questions, a summary, handout blanks, a devotional and a post from a sermon), Describe the Form and Describe the Process (a Question Set or a Follow-up Workflow from a sentence), Explain (a report), Suggest Songs (up to 8 songs of your own list for an event), Suggest Type (an expense type from the notes and a vendor ticked Is a Business), Explain Match (why two possible duplicates may be one person), Suggest Fixes (a corrected email address or phone number for the People Data Quality report), Read Card with AI (a photo of a returned Contact Verification card) and Translate with AI (a draft translation of a public web page, which someone fluent must check). Nothing saves or sends by itself, and each run is a chat in the person's own Flow chat list, which nobody can continue or share. A request goes to the Writer agent, or to Private Work when it holds a record of a DocType in the Only for Local or Zero Retention Models list of AI Settings (care, counseling, notes, prayer, giving, background checks, meeting minutes and connection cards, by default). Churchit refuses a request when the Privacy Label of the agent's model is too weak. The AI never writes a sermon or a prayer.
- On a Frappe with Flow and with AI turned on, AI can read a photo of a paper connection card into a draft that a person checks beside the photo. Otherwise, or whenever staff prefer, Copy by Hand opens a new Connection Card with the photo at the top for a person to type. The photo is a private file. It goes only to a model labelled Zero retention or Local while Connection Card Photo is in the Only for Local or Zero Retention Models list, as it is by default. The draft becomes a Connection Card only when a person saves it. How well a model reads real handwriting is not measured yet; the target is 90 percent of the fields right on 20 cards.
- On a Frappe with Flow and with AI turned on, a staff member can turn on a Weekly AI Note on the Summary workspace. Each Monday AI writes five sentences from the numbers of the 6 weeks before this week (attendance, first-time visitors, people serving, the person's own open follow-ups and prayer requests that wait), with no giving figures, names or record text, and the note arrives in the bell and by email with links to the lists behind the numbers.
- On a Frappe with Flow and with AI turned on, Churchit can suggest the next step on a new prayer request (a type, urgency, flags and a wording for the whole church that the AI is asked to keep free of names), on a new care request (a category and urgency) and on a new follow-up card from a connection card or a form (a workflow, a reason and a first email to open as a draft). It is off until a Church Manager ticks it and names a reviewer for each church (with more than one church, a Church Manager with no church restriction or a System Manager). Only Church Pastoral Care, Church Manager and System Manager users read a suggestion on a request. A background job runs it as the reviewer, only on a model whose Privacy Label allows the records, and a Private prayer request never goes. AI never replies, publishes, sends or assigns, except that a possible risk of harm on a prayer request assigns its suggestion, not the request, to Church Pastoral Care. AI can miss a risk, so staff read every request.
- A church can keep its records away from Churchit's own AI features, and a member can leave themselves out on the Personal Details page, which says whether the church uses AI now (only the person, a parent of a child or a System Manager can clear it). This stops only Churchit's own AI features. Staff still read the records in the desk, and a Flow chat or an AI app that connects over MCP works with each user's own permissions, so keep MCP off while a church keeps away. Removing the personal data of a person also deletes the Flow chats of Churchit's AI actions and suggestions that refer to that person or to a record about them, and the AI suggestions on their requests. A chat that only lists the person, such as a report explanation or the briefing of a group or a relative, stays until Flow's retention in Log Settings removes it.
- A System Manager sees what Churchit's own AI sent in the AI Sends report and the AI Sends This Month number card (no prompts or answers), sets Token Budget on each Churchit agent in Flow and a spend limit at the provider, and runs Check the Models in AI Settings to try sample tasks on the models before staff use them. The Church onboarding has a step, with a guided tour, that asks a new church to decide about AI.
- Built-in documentation for each module
- The desk, the member portal, the website's built-in pages and forms, and the manuals in each language that Frappe translates, plus Swahili (40 languages), for each person's chosen language. AI made the first translations, and corrections from native speakers are welcome.
- Guided setup/onboarding
- A Take the Tour item on every form that has a guided tour

## 📥 Installing Churchit

There are three ways to run Churchit. Pick the one that fits you:

|                                                                 | Best for                                                                    | Cost                | Effort            |
| --------------------------------------------------------------- | --------------------------------------------------------------------------- | ------------------- | ----------------- |
| [Frappe Cloud](#frappe-cloud)                                   | Anyone who does not want to run a server                                    | A few dollars/month | Click **Install** |
| [Self-hosted with Docker](#self-hosted-with-docker-recommended) | Running Churchit on your own machine                                        | Free                | One command       |
| [Existing Frappe bench (Pilot)](#existing-frappe-bench-pilot)   | Admins who already run Frappe, or want other Frappe apps alongside Churchit | Free                | A few commands    |

### Frappe Cloud

1. Create a free account at [Frappe Cloud](https://frappecloud.com/dashboard/signup) and verify your email address.
2. Click **New Site**. Choose the **Version 16** release group, a region, and a plan. The cheapest plan is fine for a typical church. Enter a site name (for example `mychurch`) and click **Create Site**.
3. Wait for the site to finish creating.
4. Open the [Churchit listing on the Frappe Marketplace](https://frappecloud.com/marketplace/apps/churchit) (or search for "Churchit" from **Marketplace** in the sidebar).
5. Click **Install**, then choose the site you created. Frappe Cloud handles the download, install, and migrate automatically.
6. Once the install completes, go to **Sites** → your site name → **Visit Site** and complete the setup wizard.
7. To use your own domain, see [Setting up a public domain](#setting-up-a-public-domain).

**To update:** open the site page → **Apps** tab → **Update**.

Frappe Cloud fees go to [Frappe](https://frappe.io/), not to the Churchit maintainers. Churchit itself is free.

### Self-hosted with Docker (recommended)

Runs on any spare Linux machine, VPS, or mini-PC (4 GB+ RAM). Windows (via WSL) and macOS work too with Docker Desktop.

```bash
curl -fsSL https://raw.githubusercontent.com/meichthys/churchit/version-16/deploy/setup.sh | bash
```

The script installs Docker if it is missing, asks for your domain (press Enter to try it out locally at `http://churchit.localhost`), generates passwords, and starts everything. When it finishes it prints your site address and the `Administrator` password.

**To update:**

```bash
cd ~/churchit && docker compose pull && docker compose up -d
```

For Windows/macOS steps, password resets, and uninstalling, see the [self-hosting guide](deploy/README.md). To make the site reachable from the internet with your own domain, see [Setting up a public domain](#setting-up-a-public-domain).

### Existing Frappe bench (Pilot)

[Pilot](https://github.com/frappe/pilot) is Frappe's official tool for running benches on your own Linux server. Use it if you already have a Pilot bench, or want Churchit next to other Frappe apps. Follow Pilot's README to install it and create a bench, then:

```bash
# Replace "church" with your bench name and church.example.org with your domain.
pilot -b church get-app https://github.com/meichthys/churchit --branch version-16 --install-dependencies
pilot -b church new-site church.example.org --apps churchit
pilot -b church setup production
```

**To update:** `pilot -b church update`.

On a plain `bench` (without Pilot), the equivalent is `bench get-app https://github.com/meichthys/churchit --branch version-16`, `bench --site <your-site> install-app churchit`, and `bench update` to upgrade.

On a live site, use Frappe 16.55 or later. Before that release, a login with a User Permission for a doctype that is gone could not sign in, and an app that you uninstall leaves such permissions behind.

The member portal at /portal is an app that the build makes (it needs Node and Yarn, as every Frappe app with a front end does). `get-app`, `update` and Frappe Cloud build it for you. If you pull Churchit by hand, run `bench build --app churchit` afterwards: until it runs, /portal and the old member page addresses, which open /portal, answer "Page not found".

Frappe makes PDFs with wkhtmltopdf. On a server without it, the PDFs of a bulletin and of a Pay Run's pay slips use Frappe's Chrome engine instead, which downloads Chromium into the bench the first time. To use a Chromium that is already installed, set `chromium_path` in `common_site_config.json`.

Churchit cannot share a site with an app that ships a doctype, report or other standard record of the same name. Installing Churchit on such a site, or installing such an app on a Churchit site, stops with an error that names the shared records.

#### Churchit and ERPNext on one site

Churchit and ERPNext can share a site. Install them in either order:

```bash
pilot -b church get-app https://github.com/frappe/erpnext --branch version-16
pilot -b church install-app church.example.org erpnext
```

Update and migrate an existing Churchit site before you install ERPNext. Until you do, the install stops with an error. Frappe HR needs ERPNext, so the notes in this section also apply to a site with Frappe HR.

When both apps are on one site:

| Area | What happens |
|---|---|
| Setup wizard | After you add ERPNext to a Churchit site, desk users go to ERPNext's setup wizard until a System Manager completes it. |
| Website | Churchit owns the public website: home page, menu, theme, favicon and login logo. Installing Churchit on an ERPNext site replaces the website menu and footer and turns off sign-up. It also turns off the public website, so visitors who are not signed in get the login page in place of your Web Pages and Web Forms. To open it, see [First steps after installing](#first-steps-after-installing). |
| Letterhead | The church's default letterhead, such as **Church Letter Head**, stays the default, so ERPNext documents also print with it. To print them with an ERPNext letterhead, set it in **Company > Default Letter Head**. |
| Email | Churchit turns off the standard email footer, so church emails do not end with "Sent via ERPNext". You can turn it on again in **System Settings**. |
| Address Template | ERPNext's setup wizard replaces the default Address Template for your country, and its template has no phone and email lines. Giving statements print the church address with that template, so check **Address Template** after the wizard. |
| Addresses | The Address form shows the fields ERPNext needs, such as Preferred Billing Address, Is Your Company Address and Tax Category. A site without ERPNext keeps the short form. Every Address link, on church and ERPNext forms, shows the first line of the address. To find an address, type part of the street, the city or the name it was saved under. The search no longer finds an address by its country or state. Only church addresses go to OpenStreetMap for the map. Addresses linked to customers, suppliers or companies stay on the site. On an address in the United States, Canada or Australia, State/Province must be a state of that country, and Churchit keeps its full name (IL becomes Illinois). The update to this version changed the states of existing addresses and Tax Rules in the same way, so a new Tax Rule must name a state by its full name. |
| Portal | The customer and supplier lists (`/orders`, `/invoices`, `/addresses` and others) work beside the Member Portal at `/portal`. ERPNext's customer and supplier logins are not added to People as Visitors. A login is still linked to the person whose primary email is the same address. |
| Notifications | Communication consent does not apply to ERPNext notifications. ERPNext messages, such as invoices, go to all their recipients, church members included. |
| Gender | Churchit keeps only Male, Female and Unknown. Installing Churchit on an ERPNext site deletes the other genders, so update the employees and contacts that used one. |
| Apps screen | Every desk user sees an ERPNext tile. Users without ERPNext roles cannot use it. Desk users who can open Summary go to Summary after login. Other desk users go to their own default. |

**MCP after an update:** Churchit closes Frappe's MCP server (**System Settings > AI Agents > Enable MCP**, which a Frappe 16 update turned on in October 2026) until a church turns on AI. MCP is one setting for the site, so ERPNext and the other apps on the site lose MCP too. To open it again, turn on AI in **Settings > Module Settings > AI Settings**, then tick **Enable MCP** in System Settings. Only a Church Manager, a System Manager or a person with the new **Church AI User** role can then connect an AI app; give that role on the User record to the other people who need it. Each System Manager gets one bell notice that says so.

To make the site reachable from the internet with your own domain, see [Setting up a public domain](#setting-up-a-public-domain).

### Updating to the Cit names

Every Churchit doctype and module now has an internal name that starts with "Cit ", such as `Cit Person` and `Cit People`. The desk still shows the same names, except:

- Function is now Event. Its form shows **Church Event**, and the other Function names change in the same way, such as **Event Sign-Up** and the **Event Registrations** report.
- Church Asset, Church Budget, Church Location, Church Skill, Church Task and Church Task Item lose "Church".
- Church Features is now **Churchit Features**.

To update:

1. First update to version 0.8.0 at commit `8d998915`, the last release before this change, and migrate. Do this also when your site already shows 0.8.0, because earlier builds have the same number. Make a backup and keep it. If you skip this step, the migrate of this update stops with the error "Churchit is too old to update" before it changes your data. Then do this step and update again.

   | Setup | Steps |
   |---|---|
   | Frappe Cloud | When you deploy the bench group, choose the Churchit release at commit `8d998915`, then update the site. Deploy the newest release in step 3. |
   | Docker | In `~/churchit/.env`, set `TAG=sha-8d99891`. Run `docker compose pull && docker compose up -d`, and wait until `docker compose logs migrate` shows that migrate finished. In step 3, set `TAG=latest` again. |
   | Pilot | `git -C <bench folder>/apps/churchit fetch origin`, `git -C <bench folder>/apps/churchit checkout 8d998915`, `pilot -b <bench> frappe build --app churchit`, then `pilot -b <bench> frappe --site <your-site> migrate`. In step 3, run `git -C <bench folder>/apps/churchit checkout version-16` and `git -C <bench folder>/apps/churchit pull` first. |
   | Plain bench | From the bench folder: `git -C apps/churchit fetch origin`, `git -C apps/churchit checkout 8d998915`, `bench build --app churchit`, then `bench --site <your-site> migrate`. In step 3, run `git -C apps/churchit checkout version-16` first, then `bench update`. |

2. Pause the scheduler and let the job queue empty. Restart the workers with the new code before you migrate. If a failed update leaves a site half renamed, restore the backup. Never run the old code on that site.
3. Update and migrate. Migrate moves your data, the links to it, your settings, translations, and your saved reports, Save As copies and cards to the new names. It also updates the copies your church made of Churchit's Notifications where their text still matches, and the renamed fields where charts, calendar views and customizations name them. Each line it could not update is listed in Error Log under a title that starts with "Churchit rename:".
4. Browsers keep Churchit's desk scripts for up to 12 hours. After the update, every desk user must hard-refresh (Ctrl+Shift+R) or clear the browser cache. Reload every open kiosk tab.
5. Change your Client Scripts, Server Scripts and API calls to the new internal names, such as `frappe.get_all("Cit Person")` or `/api/resource/Cit%20Person`. Desk addresses change too: `/desk/person` is now `/desk/cit-person`. Also check the Notifications, Email Templates, Print Formats and Web Pages that your church wrote itself, and the Error Log entries from step 3. They must use the renamed fields: `function` is now `event`, `function_name` is now `event_name`, and so on. The API names follow the doctype in the same way: `function` becomes `event` in method parameters, response keys, report filters (`function_type` is now `event_type`) and template variables. The member page `/function-sign-up` is now `/event-sign-up`, and registration links use `?event=` (`/register?event=<ID>`). Old links and bookmarks stop working, so send the new links again. New events are numbered `EVT-` and new sign-ups `ESU-`. Existing records keep their numbers. The Notification "Church Task Due" is now "Task Due".

### Online payments (optional)

Online giving on the Give page, sign-up payments and form payments need Frappe's [Payments](https://github.com/frappe/payments) app. Churchit does not install it, so online payments are off on a new site. Everything else works without it, and a church can still record payments by hand. To turn online payments on:

1. Install the Payments app on the site:

   | Setup | Steps |
   |---|---|
   | Frappe Cloud | Open the site page, then the **Apps** tab. Click **Install App** and choose **Payments**. |
   | Docker | Set `EXTRA_APPS=payments` in `~/churchit/.env` and run `docker compose up -d`. See [Optional apps](deploy/README.md#optional-apps). |
   | Pilot | `pilot -b church get-app https://github.com/frappe/payments --branch version-16`, then `pilot -b church install-app church.example.org payments` |
   | Plain bench | `bench get-app payments --branch version-16`, then `bench --site <your-site> install-app payments` |

2. Set up Stripe or PayPal, and tick **Enable Online Giving** in **Giving Settings**. The Finances manual in the app tells how (Online giving).

Until the Payments app is installed, **Giving Settings** shows a notice, and Churchit does not let you tick **Enable Online Giving**. The Give page shows that online giving is unavailable, and it still shows **Other Ways to Give**. A sign-up with a price waits for a payment by hand. A form with a price keeps the answers and asks the person to contact the church office.

### First steps after installing

1. Change the `Administrator` password if you have not already (top-right avatar → **My Settings**). Keep this account for site administration only. Do not use it day to day.
2. Create your own user: type `New User` in the search bar. Under **Roles & Permissions**, give the user the `Church Manager` Role Profile and the `Church` Module Profile. This user can manage all aspects of the church.
3. For other staff and volunteers, create users with the Role Profile that matches their job, and the `Church` Module Profile:

   | Role Profile | For | Can change |
   |---|---|---|
   | `Church Staff` | Staff who look things up | Their own prayer requests, sign-ups, care requests and room bookings. Reads people, events, groups and ministries. |
   | `Church Office` | Office administrators | People, families, groups and member transfers |
   | `Church Care Team` | Pastors, deacons, care team | Care, counseling, visitation, background checks, prayer and alms requests |
   | `Church Treasurer` | Treasurer, bookkeeper | Collections, expenses, funds, budgets and giving statements |
   | `Church Check-In Volunteer` | Check-in desk | The Check-In Station only |

   Combine profiles when one person has several jobs. Open the `Role Permissions Manager` to see exactly what each role can do.
4. Members do not need a desk login. Use **Invite to Portal** on their Person. It gives them the `Church User` role, which reaches the portal and their own records only.
5. The public website starts off, because most churches already have a website. Visitors who are not signed in get only the login page, and members keep the member portal. To open the website, type `Churchit Features` in the search bar, clear **Turn Off the Public Website** in the **Website Pages** section and save.

### Setting up a public domain

A domain lets people open your site at an address like `www.mychurch.org`. The goal is the same on every deployment path:

1. **Get a domain name.** Register one with a domain registrar, or use a subdomain you already own (for example `churchit.mychurch.org`).
2. **Point the domain at your site.** Follow the part below that matches how you run Churchit.
3. **Check HTTPS.** Open `https://` plus your domain from a phone that is not on your home or office Wi-Fi. The page should load with a padlock.

**Frappe Cloud.** At your domain provider, add a DNS record. For a subdomain, add a `CNAME` record pointing to your Frappe Cloud site name (for example `mychurch.frappe.cloud`). For a bare domain like `mychurch.org`, add a single `A` record pointing to the **Inbound IP** shown on your Frappe site's page. Then open your site's **Domains** tab, click **Add Domain**, enter the domain, click **Verify DNS**, and click **Add Domain** again. Frappe Cloud sets up the HTTPS certificate for you. See [Frappe's custom domain guide](https://docs.frappe.io/cloud/sites/custom-domains) for details.

**Self-hosted (Docker or Pilot).** Your server has to be reachable from the internet, and the exact setup depends on your network.

- **Tunnel (recommended).** A service such as Cloudflare Tunnel or Tailscale Funnel connects out from your server, so you open no ports and change nothing on your router. It also works if your internet provider does not give you a public IP (CGNAT). The tunnel handles DNS and HTTPS. Install the tunnel on the server and point it at Churchit's local address.
- **Reverse proxy or port forwarding.** With port forwarding, add an `A` record to your domain pointing to your public IP address, and forward TCP ports 80 and 443 from your router to the server. If your public IP changes, use a dynamic DNS service to keep the record current. If you already run a [reverse proxy](https://en.wikipedia.org/wiki/Reverse_proxy) such as Nginx, Caddy, or Traefik, point your domain at the proxy and have the proxy forward traffic to Churchit. Pass the original `Host` header through, so Frappe can tell which site the request is for. Learn more about [port forwarding](https://en.wikipedia.org/wiki/Port_forwarding).

For Docker with port forwarding, enter your domain when the setup script asks, and Churchit gets a free HTTPS certificate automatically once DNS and ports are right. The [self-hosting guide](deploy/README.md#making-churchit-reachable-from-the-internet) has the full steps. For Pilot, create the site with your domain as its name, as in the example above, and see Pilot's README for HTTPS.

Putting a site on the internet has security risks. Use a strong `Administrator` password, keep the server up to date, and take regular backups.

### Customising the website pages

The public pages (Home, Beliefs, Sermons, Missions, Ministries) are `Web Page` records, created once when the app is installed. They belong to your church: edit them freely, and upgrades will not overwrite them.

- Open **Website → Web Page** and pick a page. The content is in **Main Section (HTML)**. Content Type is `HTML` with **Dynamic Template** checked, so the HTML is a Jinja template that can read published records, e.g. `{% set sermons = frappe.get_all("Cit Sermon", filters={"publish": 1}) %}` or `{% set church = get_church() %}`. The page then updates itself as you publish records.
- For a page you would rather write by hand, switch Content Type to `Rich Text` or `Markdown` and use the editor instead.
- Per-page styles go in the **Custom CSS** tab (tick *Insert Style*). The site-wide look is the Website Theme, chosen in Website Settings.
- To get a shipped page back to its original look, copy the template from [`churchit/patches/after_install/templates/`](churchit/patches/after_install/templates/) into **Main Section (HTML)**. Those files are also a good starting point for a new page.
- Menu entries live in **Website Settings → Top Bar**; removing one offers to un-publish the page it pointed at.

## 🗺️ Feature Roadmap

Hopefully this roadmap will help avoid too much scope creep and provide a sense of where this project is headed. The items below are listed in order of current priority.

- Reading STOP and START replies to text messages

# 🆘 Support
If you need help setting up the app or configuring it, you can reach out in our [Discord server](https://discord.gg/YxpdU6qM5w) or [Matrix Chat](https://matrix.to/#/#the-church-app:matrix.org).


# 🤖 AI Policy

Disclaimer:This app was developed pre-AI but AI is used in current development of Churchit.

- Fully automated AI pull-requests without personal input will likely be rejected or de-prioritized.

# 🤝 Contributing

Contributions are very welcome! If you plan any large contributions, please let me know first so we can coordinate and make the chances of a merged pull-request more likely.

- Doctype Naming: the name of a new doctype is "Cit " and its English label, such as `Cit Person`. The desk shows the label, so add it to `churchit/translations/en.csv` and to each `churchit/locale/*.po` (see "Adding a doctype" in `AGENTS.md`). For the names of its records, I've generally been using a single fieldname when the records in the doctype have low chance of clashing. If there is a higher chance of clashing, I've been using multiple fields in the name along with a `{#}` auto increment. The number of digits in the auto-increment are just sane values that should never be exceeded. I then specify the Title Field in the View Settings, and check the `Show Title in LInk Fields` option. This mostly hides the autonumber name from the user and lets the user only see the not-so-confusing name specified in the `Title Field` (sometimes I create a custom field to concatenate values - since the `Title Field` cannot take multiple fields at once afaik.)

## Before you open a pull request

Every pull request runs the same lint and format checks in GitHub Actions. Fix a failed check before the merge. The check shows the mistakes but does not fix them, so run the checks locally before you push.

1. Install pre-commit once. From this app directory (`apps/churchit` in your bench):

   ```bash
   uv tool install pre-commit   # or: pipx install pre-commit
   pre-commit install
   ```

   After this, `git commit` runs the checks on the files in the commit. A failed check stops the commit. Some hooks fix the files for you (ruff, prettier). Stage the changed files and commit again.

2. To check the whole repository at any time:

   ```bash
   pre-commit run --all-files
   ```

3. Run the tests from the bench root:

   ```bash
   bench --site churchit.localhost run-tests --app churchit
   ```

The hooks are listed in `.pre-commit-config.yaml`. Frappe renders web form scripts (`web_form/*/*.js`) through Jinja. If your script uses Jinja tags, add the file to the `exclude` list of the prettier and eslint hooks, or the JavaScript parser fails on it. Global names that churchit defines for the browser, such as `church`, go in the `globals` list of `eslint.config.js`.

See `AGENTS.md` for the cross-cutting rules that are easy to miss, especially church scoping.

If you work with Claude Code, the `churchit-contributing` skill (`.claude/skills/`) guides each change through these rules, and the `churchit-reviewer` agent (`.claude/agents/`) checks your branch before you open the pull request.

## Steps for adding a new doctype:
  - Name the doctype "Cit " and its English label, and add the label to `churchit/translations/en.csv` and to each `churchit/locale/*.po` (see Doctype Naming above).
  - Add a doctype description on the settings tab
  - Add fields for the doctype (if necessary add field descriptions).
  - Add permissions to the doctype for `Church Manager` and for the desk role that owns its area, and read for `Church Staff` if staff look it up. Give `Church User` only `if_owner` rights, for records a member makes on the portal. See "Roles" in `AGENTS.md`. (Not necessary for child tables)
  - If the records belong to one church, add a `church` Link to `Cit Church` (`hidden: 1`, `in_standard_filter: 0`; `fetch_from` the parent link with `read_only: 1` when the record hangs off another church-scoped record). `Cit Features` reveals it in multi-church mode and `churchit.church_scope.ensure_church` fills it. Reports over the doctype must go through `churchit.church_scope` and spread `church.report_filters()` into their filters.
  - Read church-scoped records with `frappe.get_list`, which applies the reader's church for you. `frappe.qb`, `frappe.get_all` and `frappe.db.count` carry no permission filter, so scope those yourself with `churchit.church_scope` (`scoped()` for query builder, `church_query_filters()` for the reader's churches, `church_filters()` for one known church). `tests/test_church_scope_hygiene.py` fails on an unscoped one until it is scoped or the function holding it carries a `# church-scope:` comment with the reason it is safe. See "Reading data" in `AGENTS.md`.
  - Add the doctype to the relevant workspace and to its module's sidebar in `churchit/<module>/sidebar/`. (not necessary for child tables)
  - Document the doctype in the module's manual, in Markdown under `manual/<module>/`. The manuals are the in-app documentation, so update them whenever user-facing behavior changes. `python docs/build_manuals.py` (the pre-commit hook runs it) builds the `Manual: <Module>` workspace from the Markdown. Then run `bench migrate`.
  - Set the doctype's `Documentation Link` (Settings tab) to that manual, e.g. `/app/manual%3A-people`. The form's help icon opens it, and `churchit/tests/test_doctype_documentation.py` fails if it is missing.
  - Add an onboarding step and form tour if the doctype needs setting up or has fields that need
    explaining, and list the step in the module's `Module Onboarding`. `AGENTS.md` covers the four
    ways this fails without an error; `churchit/tests/test_onboarding_hygiene.py` enforces them.
  - If any default records for this doctype should be shipped with the app, see [Managing App Data](#managing-app-data) below.
  - If necessary, update this readme with the new functionality

## Managing App Data

There are two mechanisms for shipping data with the app. Choosing the right one depends on whether the data belongs to the **app** or to the **user**.

### Fixtures: app-owned data (re-applied on every `bench migrate`)

We use fixtures to load data/configurations that the user should not change. If a user modifies or deletes a fixture record, it will be restored on the next migration.

**Current fixtures in this app:**
- `Role`: church-specific user roles
- `Role Profile`: church-specific user role profiles
- `Property Setter`: customizations to built-in Frappe doctypes

The Property Setters that reveal the `church` field once multi-church is enabled are deliberately not fixtures: `Cit Features` creates and removes them on the site, so a single-church site never carries them.

To add a new fixture, add an entry to the `fixtures` list in `hooks.py` and run:
```bash
bench export-fixtures --app churchit
```

### After-install data: user-owned starter data (applied once, on new installs only)

We use `patches/after_install/` for shipping default documents. Users can modify or delete them freely and they will not be recreated on migration or upgrade. Examples: event types, web pages, etc.

This data is loaded by the `after_install` hook (`churchit.patches.after_install.execute`) which runs only when the app is first installed on a new site. Existing sites are not affected.

#### Process for adding new starter data

Starter data is hand-written directly in `patches/after_install/__init__.py`. There is no Desk-export step or generated data files.

1. Write a `_create_*()` (or `_setup_*()`) function that inserts the record(s), guarded so it's safe to run more than once. Use the `_insert_if_missing()` helper for simple lookups:
   ```python
   def _create_my_lookup():
   	for value in ("Foo", "Bar"):
   		_insert_if_missing("My Doctype", {"some_field": value}, some_field=value)
   ```
   For anything more involved, check `frappe.db.exists(...)` yourself before inserting; see the other `_create_*`/`_setup_*` functions in the file for examples.
2. Call the function from `execute()`, ordered after anything it depends on (e.g. a parent document before its children).

Demo/sample content (fake people, families, funds, etc. used to try out the app) is a separate concern. It lives in `churchit/setup/sample_data.py` and runs from the `setup_wizard_complete` hook, not `after_install`.

#### Pushing new starter data to existing sites

The `after_install` hook does not run on existing installations. If we need to push new records to **all** sites (new and existing), write a versioned patch instead, the same mechanism as [Removing data from existing sites](#removing-data-from-existing-sites) below, just inserting instead of deleting:

```
churchit/patches/v2_0/add_livestream_attendance_type.py
```

```python
import frappe


def execute():
	if not frappe.db.exists("Cit Event Attendance Type", "Livestream"):
		frappe.get_doc({"doctype": "Cit Event Attendance Type", "type": "Livestream"}).insert()
```

Then append to `patches.txt` (always append, never insert above existing entries):

```
churchit.patches.v2_0.add_livestream_attendance_type
```

#### Removing data from existing sites

Removal always requires a hand-written patch. There is no automated utility script for this. Be cautious: check whether the record still exists and whether other records might be linking to it before deleting.

Create a descriptively named patch file alongside the other patches in the relevant version directory:

```
churchit/patches/v2_0/remove_old_attendance_type.py
```

```python
import frappe


def execute():
	if frappe.db.exists("Cit Event Attendance Type", "Old Type"):
		frappe.delete_doc("Cit Event Attendance Type", "Old Type", force=True)
```

Then append to `patches.txt` (always append, never insert above existing entries):

```
churchit.patches.v2_0.remove_old_attendance_type
```

## Updating the website screenshots

The [screenshots page](https://churchit.app/screenshots.html) and the manuals show real pictures of the app. `docs/screenshots.py` takes the pictures, and `docs/build_docs.py` builds the page from the same list of shots (`SHOTS`). The manual pictures are in `MANUAL_SHOTS`, each cropped to the part of a page that the manual talks about. Take new pictures when a page in them changes.

1. Use a site that has only the sample data. The script logs in as two sample users: `sarah.hebron@example.com` for the desk, with the email address as the password, and `demo@demo.com` for the portal, with the password `Matthew10:8b`.
2. From this app directory, install the browser once, then take the pictures:

   ```bash
   uvx --from playwright==1.63.0 playwright install chromium
   uv run docs/screenshots.py                     # every shot and manual picture
   uv run docs/screenshots.py rolodex check-in    # only these shots
   uv run docs/screenshots.py people              # the pictures of one manual
   ```

   The script uses `http://churchit.localhost:8000`. Add `--url` to use a different site.
3. Look at each new image in `docs/assets/screenshots/` and `churchit/public/manual/` before you commit it. Take it again if it shows test records. The pre-commit hook rebuilds the Manual workspaces, which name each picture with its version.

When you change the JSON, script or template of a doctype, page or report, the pre-commit hook and the `manual-pictures` check on the pull request name the manual pictures of that screen. Look at each one, and take it again if the screen changed.
4. If you added, removed or renamed a shot, run `../../env/bin/python docs/build_docs.py`. The `build-docs` workflow also does this after a push.

To add a feature to the page, add a `Shot` to `SHOTS` and take its pictures. A shot can have a desktop picture, a phone picture, or both.


# 🔑 License: MIT-0

```
MIT No Attribution

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify,
merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

[![Freely given](churchit/public/media/freely_given.svg)](https://sellingjesus.org)
`This resource is freely given (Matt 10:8) for the sake of the gospel`