---
title: Room Bookings
emoji: 📅
sidebar_position: 2
---
A Room Booking reserves a room, equipment or both for a set time. Churchit makes sure two bookings never hold the same room or the same equipment at the same time.

<picture>
  <source srcset="../../churchit/public/manual/operations/room-bookings-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/operations/room-bookings-light.webp" alt="A Room Booking: purpose, room, start and end, requester and status">
</picture>

Click **Room Bookings** in the sidebar to open the calendar of bookings by month, week or day. Click a booking to open it. Denied and Cancelled bookings don't show on the calendar unless you remove the Status filter. To see the bookings as a list, click **Calendar View** at the top and choose **List View**. If you have a booking's number, such as BK-0012 on a setup sheet, type it in the **ID** box of the list to find it.

## Book a room

1. Open **Room Bookings** and click **Add Room Booking**. Your own name is filled in as the **Requester**. The Requester must belong to the church that books the room.

2. Fill in the **Purpose**, then choose the **Room**. Only bookable rooms are offered. If a dialog opens, answer the room's questions.

3. Fill in the **Start** and the **End**. The Purpose shows on the calendar.

4. To ask for a setup, open the **Setup** section, choose one of the room's setups and add **Setup Notes** for the people who set up the room.

5. Save.

Church Staff can read all of their church's bookings, and add and change their own. Church Managers can change every booking.

## Approval

If a room doesn't require approval, a new booking is **Approved** at once. If **Requires Approval** is ticked on the room, a new booking is **Requested** until an approver decides. When one of the room's approvers makes the booking, it's approved at once.

Each approver gets a To Do for every Requested booking, showing the room, the purpose and the time. The approver opens the booking and clicks **Actions**, then **Approve** or **Deny**. The To Dos then close, and the person who made the booking gets an email with the decision and a link to the booking. If a staff member booked the room for someone else, the email goes to the staff member, not the Requester.

If someone who is not an approver changes the room, the start or the end of an approved booking, it goes back to Requested and waits for approval again. Changing the notes doesn't affect the approval.

There are two other statuses. **Cancelled** frees the room, and anyone who may change the booking can set it. **Completed** marks a booking that's over. Only an approver can reopen a Denied booking.

## When two bookings clash

Churchit refuses a booking that clashes with another booking of the same room, unless both bookings have Can Share Room ticked. It tells you which bookings are in the way, with their purpose and time. Bookings from other churches are counted but not named.

If you still need the room, tick **Request Anyway** in the **If the Room Is Taken** section and save. The booking gets the status **Conflict**, and each approver gets a To Do. A Conflict booking doesn't stop other people from booking the room. To settle it, the approver opens the booking and clicks **Actions**, then one of these:

- **Keep This Booking** approves it and denies the Requested and Conflict bookings it clashes with. You'll see this choice only when no Approved or Blocked booking holds the room at that time.

- **Share the Room** ticks **Can Share Room** on it and on each booking it clashes with, and approves it. Two bookings that both have Can Share Room ticked don't clash.

- **Deny** denies it.

:::note[Example]
The youth group's booking of the fellowship hall on Tuesday at 7 PM is Approved. The women's Bible study then needs the same hall at the same time, so its leader ticks Request Anyway. The pastor opens the Conflict booking. The hall is big enough for both groups, so the pastor clicks Share the Room. The Bible study's booking is approved, and both groups use the hall. If the youth booking were still Requested, the pastor would approve it too.
:::

## Block a room

To keep a room free, for example for repairs or a holiday, an approver of the room adds a Room Booking with the status **Blocked**. It doesn't need a Requester. If the room has no Approvers, a Church Manager blocks it.

- When you save a blocked time, any Requested or Conflict booking at that time is denied.
- If there's an Approved booking at that time, the block won't save until you cancel or move that booking.
- Nobody can book a blocked time, even with Request Anyway.
- Only an approver of the room (or a Church Manager when the room has no approvers) can change or remove a blocked time.

:::note[Example]
The sanctuary floor is being refinished in the first week of March, so the facilities manager blocks the sanctuary for that week. Two requests for that week are denied at once, and nobody can ask for it again until the block ends.
:::

## Book equipment

To book an [Asset](assets.md), such as a projector or the church van, first tick **Bookable** on the asset. Then choose it in **Equipment** on a Room Booking. If you only need equipment, leave **Room** empty. An equipment-only booking is approved at once and belongs to your church.

Equipment can be in only one booking at a time, and a Conflict booking holds its equipment too. If another booking has the equipment at that time, Churchit refuses yours and names the other one.

## Lend equipment

To lend something to a person, use a Room Booking with only equipment.

1. Add a Room Booking, choose the equipment in **Equipment** and leave **Room** empty.
2. When the borrower takes the equipment, open the booking and click **Actions**, then **Check Out**. **Checked Out On** shows the time.
3. When the borrower brings it back, click **Actions**, then **Check In**. **Returned On** shows the time, and the status changes to Completed.

Only Church Manager and System Manager users can check equipment out or in, and nobody can type these times by hand. If the equipment is still out on another booking, you have to check in that booking before you can check it out again. A Completed booking doesn't hold its room or its equipment.

The Assets on Loan report shows all equipment that's out and hasn't been returned. The booking with the oldest End is at the top, so late returns show first.

:::note[Example]
Deacon Smith borrows the projector for a weekend retreat. The office books the projector from Friday to Monday with no room and clicks Check Out when he picks it up. On Tuesday the projector still isn't back, so it's at the top of Assets on Loan. When he returns it, the office clicks Check In.
:::

## Rooms for an Event

To book rooms for an [Event](../ministries/events.md), open the Event and click **Actions**, then **Book a Room**. Choose one or more rooms and any equipment, check the Requester and the times, and click **Book**. Each room gets its own booking, and the equipment goes with the first booking that saves.

- When an Event is deleted, its bookings are deleted too.

- A recurring Event copies the Requested and Approved bookings of its first Event to each new one. If a copy clashes, it becomes a Conflict. If a copy can't be saved, for example because the time is blocked, it's skipped and a comment on the new Event says so.

- The public church calendar shows the rooms of an Event's approved bookings.

## Room requests from members

Members ask for a room on the **Book a Room** page of the member portal (it opens at /portal/room-request). A member clicks **Ask for a room**, chooses a room, the start and the end, says what it's for, and can add notes.

- The page offers only the bookable rooms of the member's church and the shared rooms. It leaves out any room with a required question.

- The member is always the Requester. They can ask only for a time that hasn't passed, and for one day at most. For a longer booking, they ask the church office.

- Members can't book equipment, but staff can add it to the booking if needed. A request that clashes is refused.

- On a room that requires approval, the request stays Requested until an approver decides, and the member gets an email with the decision.

- The page lists the member's own requests with the room, the time and the status. Bookings that staff made for the member don't show there. A member can change a request that's still to come, unless it was denied, cancelled or completed. Only staff can cancel it.

If **Book a Room** is missing from your portal menu, open **Portal Settings** and add a row to **Menu** with the Title Book a Room, the Route room-request, the Reference Document Type Room Booking and the Role Church User.

## Setup sheets

To give the people who set up a room what they need, open the Room Booking, click **Print** and choose **Setup Sheet**. The sheet shows the room, the times, the purpose and the requester, the setup with its capacity and description, the setup notes, the equipment and the answers to the room's questions. Print it or click **Get PDF**.

## Reports

- Room Usage (in the Reports folder) shows how your rooms and equipment are used: one row for each booking in the dates you choose, with the hours. It opens on the current month and lists every status, including Denied and Cancelled, until you choose a Status. You can also filter by Room. Church Managers and Church Staff can open it.

- **Booking Requests** (the shortcut on the workspace) lists the Requested and Conflict bookings, soonest first.

- **Assets on Loan** is described under Lend equipment.

## Rooms with more than one church

A room belongs to one church, and only that church can book it. Tick **Shared with All Churches** on a room to let every church book it. A shared room has one calendar for every church: every church sees its bookings, and a booking blocks that time for all of them. A shared room's name must be different from every other room's. You see the bookings of your churches and of the shared rooms.
