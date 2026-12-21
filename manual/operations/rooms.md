---
title: Rooms
emoji: 🚪
sidebar_position: 1
---
A Room is a space that people can book, such as the sanctuary, a classroom or the fellowship hall. Each room has its own booking rules: who approves its bookings, how it can be set up and what to ask the person booking it.

<picture>
  <source srcset="../../churchit/public/manual/operations/rooms-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/operations/rooms-light.webp" alt="A Room: its name, location, capacity and Bookable">
</picture>

:::note[Example]
The fellowship hall holds 120 people. It can be set up as Banquet (tables for 64) or Theatre (rows of chairs). Bookings need approval from the facilities manager, and each booking must say how many guests will come and whether they need the sound system.
:::

## Add a room

1. Open **Rooms** and click **Add Room**.
2. Type the **Room Name** and pick its **Location**, such as the building it is in.
3. Fill in the **Capacity**, the number of people it holds.
4. Set the booking rules (see below) and save.

A new room is **Bookable**. If people may not book a room, such as the church office, untick Bookable and any bookings of it will be refused.

**Capacity** isn't only for information. When an Event books the room, check-in can stop at the room's capacity (see the [Ministries manual](../ministries/README.md)). The **Book a Room** dialog on an Event shows the capacity of each room. If there's no limit, leave Capacity empty.

Each church gives its rooms their own names, so two churches can each have a room called Sanctuary. Within one church, two rooms can't have the same name. The **Bookings** and **Work Orders** sections at the top of a room show its bookings and the work orders that name it. You can't delete a room if a booking or a task names it.

## Approval and approvers

In the **Booking Rules** section:

- **Requires Approval**: tick this when someone must approve each booking. Without it, every booking is approved at once.

- **Approvers**: the users who approve this room's bookings. Each approver needs the Church Staff or Church Manager role and access to the room's church. If the table is empty, the church's Church Managers approve.

## Setups

Add the ways that a room can be set up, such as Banquet or Theatre, in the **Setups** table. Give each setup a name the room doesn't use yet, and add the capacity, a description and a photo if you like. You can then choose one of these setups on a booking (see [Room Bookings](room-bookings.md)). If you remove a setup from a room, bookings that already use it keep it.

## Questions

If you want to ask questions each time a room is booked, such as how many guests are coming or whether sound is needed, choose a [Question Set](../ministries/question-sets.md) in **Question Set** (see the [Ministries manual](../ministries/README.md) for Question Sets). A room can use one of your church's Question Sets or a shared one.

When someone chooses the room on a booking, the questions open in a dialog. Click **Done** to keep the answers. To change them later, click **Answer Questions**. You can't save a booking until every required question has an answer.

- If you move a booking to a room with other questions, the old answers are removed and you'll need to answer the new questions.

- If you change the Question Set of a room, its bookings keep their old answers until someone answers again with **Answer Questions**.

- Members can't book a room that has a required question in the member portal, and the Book a Room button on an Event doesn't offer a room with a Question Set. Book these rooms on the Room Booking form.
