---
title: Recurring Events
emoji: 🔁
sidebar_position: 3
---
Most church events repeat: the Sunday service every week, the women's Bible study every other Tuesday, the elders' meeting on the first Monday of the month. You set up the event once, and Churchit makes each occurrence for you.

The event that you set up is the **template**. It's a rule rather than an event, so it doesn't show on the calendar, nobody checks in to it, and no report counts it. Churchit makes the occurrences from it. Each one is a normal Event that copies the template's schedule, team needs, associations, sign-up settings, discounts and attendance roster. Requested and Approved room bookings move to the new date too.

:::note[Example]
The youth group meets every Wednesday at 7 PM in the fellowship hall. You make one Event, Youth Group, with Automatically Recreate ticked, Weekly on Wednesday, and a room booking. Churchit makes the next eight Wednesdays at once, each with its own booking of the hall. Before Christmas, you add the Wednesday of Christmas week to Skip Dates, so there is no meeting that week.
:::

## Make an event repeat

1. On the [Event](events.md), open the **Recurrence** section and tick **Automatically Recreate**.

2. Choose a **Repeat Frequency**: Daily, Weekly, Monthly or Yearly. In **Repeat Every**, type 1 for every time, or 2 for every second day, week, month or year.

3. For Weekly, choose the day in **Repeat Day of Week**.

4. For Monthly, choose **Repeat Monthly By**. With **Day of Month**, type the day, such as the 15th (if a month is too short to have that day, its last day is used). With **Weekday**, choose the week and the day, such as the **Second Sunday** or the **Last Friday**.

5. If you want, set **Repeat Until** to stop on a date.

6. Save.

You can also open a [Ministry](ministries.md) and click **Create Recurring Event** to start one that belongs to that ministry.

## How occurrences are made

- Churchit makes the first occurrences a moment after you save the template. Each day after that, it makes the next ones ahead of time, for the number of weeks in **Create Weeks Ahead** (8 at first), so they show on the calendar early.

- The people in the template's Attendance table are a roster. Each occurrence copies them, except for people who have died, and they count as attendance only once that occurrence starts.

- The sign-up open and close dates and the discount dates move with each occurrence's start date.

- When you change the template, only the occurrences Churchit makes afterward are affected. To change occurrences that already exist, edit or delete them.

- If the event won't happen on a certain day, add that date to **Skip Dates**. When you delete an occurrence, its room bookings are deleted and its date is added to Skip Dates, so it isn't made again.

- If a room is already booked at the new time, the occurrence is made without that booking, and a comment on it tells you the room and the time. A room that needs approval gets a Requested booking.

- Untick **Automatically Recreate** at any time to stop.

## Group meetings

An Event can be a meeting of a [Group](../people/group.md), such as a small group or a class. Choose the group in the **Group** field of the event, not in Associations. The group must belong to the same church as the event, and an event with a group can't be shared with all churches.

To give a group a weekly or monthly meeting, open the group and click **Actions**, then **Set Up Meetings**. A new Event opens with the group, the type Group Meeting and Automatically Recreate ticked. Choose the day, the time and the address, and save. Record attendance on each meeting, not on this schedule.

**Attendance reminder.** The day after a group meeting with no attendance recorded, Churchit emails the group's leaders a link to record it in the member portal. If the site has no outgoing email account, nothing is sent.

**Did Not Meet.** When a group didn't meet, tick **Did Not Meet** on the Attendance tab of that meeting. Churchit then won't send the leaders a reminder, and the Group Attendance report won't count that meeting. A leader can also do this in the member portal (see [Lead a Group](../people/group.md#lead-a-group) in the People manual). **Attendance Recorded On** shows when a leader last saved the attendance.
