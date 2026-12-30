---
title: Events
emoji: 🗓️
sidebar_position: 2
---
An Event is one service, meeting or event: Sunday Worship on November 15, the Tuesday Bible study, the church picnic. Everything about it is tied to the Event: the order of service, the people who serve, the sign-ups, the room bookings, the bulletin, the collection and the attendance.

<picture>
  <source srcset="../../churchit/public/manual/ministries/events-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/ministries/events-light.webp" alt="The Details tab of an Event: type, name, date and time, ministry, group and address">
</picture>

:::note[Example]
For Sunday Worship, the office adds an Event for Sunday at 10:00. On the Service Plan tab, the worship leader lists the songs and the sermon. The ministry team schedule asks three greeters and a sound technician to serve. On Sunday, volunteers check the children in at the Check-In Station, and the counters enter the offering in a Collection for this Event. On Monday, the Attendance Total shows who came.
:::

## Add an event

1. Open **Events** and click **Add Church Event**.
2. Type the name, choose the **Type** (such as Sunday Morning Service or Group Meeting) and the **Associated Ministry**, and set the **Start Date**, **Start Time** and **End Time**. Add the address if it isn't at the church.
3. To show it on the public website, tick **Publish** in the **Website and Streaming** section.
4. Save.

Churchit won't accept an end before the start, an Online Meeting Link that doesn't start with https:// or that has a space in it, sign-ups that close before they open, a Repeat Until before the Start Date, a Minimum Age above the Maximum Age, or a Minimum Grade above the Maximum Grade.

The form has five tabs:

- **Details**: what, when and where, the **Website and Streaming** settings, the **Recurrence** and the **Associations** (other records that the event is about).
- **Service Plan**: the **Schedule** (the order of service) and the **Team Needs** (the people who must serve).
- **Registration**: the sign-up settings (see [Event Sign-Ups](event-sign-ups.md)).
- **Attendance**: the attendance total, the headcount, the attendance rows and **Who Can Check In**.
- **Connections**: the sign-ups, check-ins, team assignments, room bookings, bulletins, meeting minutes and collections of the event.

Under **Actions** on a saved event are **Check-In Station**, **Book a Room**, **New Bulletin**, **Email the Team** and **Fill Open Needs**. Under **View** are the **Team Schedule**, **Signed-Up Items** and **Signed-Up People** reports. You see only the ones you're allowed to use.

## Event types and templates

Churchit starts with event types such as Sunday Morning Service, Prayer Meeting, Communion, Baptism and Group Meeting. You can add more under **Event Types** in the Events & Ministries folder of the Settings sidebar.

An event type can name a **Template Event**, which is an earlier event whose details you want to copy. On a new event of that type, set the Start Date first, then click **Fill From Template**. Churchit copies most details, the schedule (moved to the new date, at the same times) and the attendance rows.

## Plan the service

Plan the order of a service in the **Schedule** table on the Service Plan tab. Each row has a **Start** time, and you can tick **Header** on a row to make it a heading for a part of the service, such as Worship or Response. The bulletin prints the schedule as its Order of Worship.

- A row can link a [Song](songs.md), a [Sermon](../study/sermons.md), a [Person](../people/person.md) or another record. For a song, choose the **Arrangement** and the **Key**. Leave the Key empty to use the key of the arrangement, or the song's default key. You can't save a row whose Arrangement isn't one of the song's arrangements.

- **Displayed** (ticked at first) and **Printed** record how the words of a song were copied. Tick **Streamed** or **Recorded** on the event when the service went out live or was recorded. The Song Usage report counts these uses for your CCLI report.

- **Team Notes** are only for the people who serve. They see them on the **Serving** page of the member portal, and the bulletin never prints them.

## On the website

- **Publish** shows the event on the public [Calendar](../website/calendar.md) page and in the calendar feed. An event that lasts several days shows on each day. Visitors can click it to see the time, the address with an **Open map** link, the rooms of its approved bookings, and the links below.

- **Link Only** keeps a published event off the Calendar page, the feed, the home page and the Register list. Share its link instead, such as /calendar?event=EVT-0042, or a Register link with ?event=EVT-0042. Event IDs are numbered in order, so someone could guess the link. Don't use Link Only to keep a private event secret.

- **Online Meeting Link**: an https link to join online, such as a video call. The Calendar shows **Join online**, and the link is in the calendar feed, on the Serving page and in a sign-up's calendar file.

- **Streamed**: when your church has a Live Stream Link (see [Watch Live](../website/watch-live.md) in the Website manual), the Calendar shows **Watch live** on the event from 15 minutes before it starts until it ends.

- If you have more than one church, the Calendar of a church with published branch churches offers **Include branch churches**.

## Attendance

Record who came on the **Attendance** tab. Add a row for each person with an attendance type, or click **Add Multiple** under the table to add many people at once, for example from a sign-in sheet. Check-ins and sign-ups add their own rows. A person can be on only one row.

**Attendance Total** is the Headcount or the number of rows that count, whichever is larger. It counts only the rows whose type is **Confirmed**, **Assumed** or **Checked-In**. Signed-Up and Absent rows don't count, and neither does any type you add yourself under Attendance Types. An event counts its attendance only from its Start Date, so rows you add ahead of time, for example from a roster, count once the day comes. Each day, Churchit updates the totals of the events of the last week.

**Headcount** is the number of people in the room, named or not (see [Headcount](event-check-ins.md#headcount) under Check-In Station).

Several people can change attendance at once, because a check-in, a sign-up or a member's change in the portal changes only that person's row. A sign-up never replaces a row that says more, such as Checked-In or Absent. If someone is checked in while you have the event open, your save stops and asks you to reload, so no row is lost.

**Sign-in sheet.** Print (Ctrl+P) on an event opens the **Attendance Sign-In Sheet**, which lists each person with their household, such as John & Jane Smith, and says Yes under Visitor? for visitors. Guests on a confirmed sign-up who have no Person record get a row too.

## Attendance in the member portal

Members see their own attendance on the **Attendance** page of the member portal. **Attended** lists the events up to today that have them in the attendance, with the type. **Coming up** lists later events they signed up for, with the status of each sign-up.

To let members correct their own attendance, tick **Members Can Change Their Attendance** in **Portal Settings**. Each Attended row then offers **I was there** (saved as Confirmed) and **I was not there** (saved as Absent), and the total updates to match. A Checked-In row can be changed only in the desk.

## Find events and reports

- **Coming Up This Week** shows the events of the next days first. The list of events shows the newest dates first, so a service today can be far down the list.

- When a form asks for an Event, such as a Bulletin or a Collection, the list starts with events from today on, followed by past ones.

- **Church Calendar** opens the calendar of events. An event with **All Day** ticked, or with no Start Time, shows in the all-day row, and one with no End Time shows as one hour long. Drag an event to move it to another day or time, or drag its lower edge to change the end. The schedule rows and room bookings don't move with it.

- The attendance reports are in the **Attendance** folder: Church Attendance (the last four weeks at first), Check-Ins by Event, Attendance by Person (the last three months at first) and Event Count by Type. The first three have a **Group** filter, so you can see only one group's meetings.

- The **Event Planning** folder holds the sign-up reports, the Recurring Events report and the Events Report.
