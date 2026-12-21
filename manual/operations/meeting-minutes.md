---
title: Meeting Minutes
emoji: 📝
sidebar_position: 5
---
Meeting Minutes are your record of a board, elder or committee meeting: who was there, what was decided and, if you like, the recording.

<picture>
  <source srcset="../../churchit/public/manual/operations/meeting-minutes-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/operations/meeting-minutes-light.webp" alt="Meeting Minutes: title, meeting date, event, status, recorded by and approved on">
</picture>

1. Open **Meeting Minutes** and click **Add Meeting Minutes**. If your user has a Person record, you're filled in as **Recorded By**.

2. Type a **Title**, such as Elders meeting, and fill in the **Meeting Date**. If the meeting was an [Event](../ministries/events.md), choose it, and the people who attended the Event are added to **Attendees**.

3. Write the minutes in **Minutes** on the Details tab, and list who was present on the **Attendees** tab. Each person can be on only one row.

4. If the meeting was recorded, attach the audio file in the **Recording** section. Only audio files are accepted, and you can play the recording right from the form.

## Status and who can read the minutes

Minutes move through **Draft**, **Reviewed**, **Approved** and **Published**. Only Church Managers can read minutes that are Draft, Reviewed or Approved. Church Staff can read them only once they're Published.

When you set the status to Approved or Published, **Approved On** is filled in with today's date if it's empty. You can change the date, but it can't be before the Meeting Date.

:::note[Example]
The secretary writes the elders' minutes as Draft and sets them to Reviewed after the chairman reads them. At the next meeting the elders approve them, and the secretary sets Approved. Then the minutes are Published so the church staff can read them.
:::

Churchit ships a **Meeting Minutes Published** notification that emails the minutes to the Church Managers when they're published. It's off to begin with. If you want to use it, a System Manager duplicates it and turns the copy on (see [Shipped notifications](../communications/notifications.md#shipped-notifications) in the Communications manual).

## Find Action Items with AI

When AI is turned on (see the [Foundations manual](../foundations/README.md)), a Church Manager can ask the AI to pick out the tasks in saved minutes that have text. Click **Actions**, then **Find Action Items**.

1. The dialog lists each task with its owner (as named in the minutes), a due date and a priority.
2. Click **Open** beside a task. A new [task](tasks.md) opens in a new tab, filled in but not saved.
3. Check it, change anything you like and save. Then assign it to a person (see [Tasks](tasks.md)).

A task exists only if you save it: the AI never assigns a person and never saves a task. Because minutes are private records, this button needs an AI model that keeps no copy of your data (see the [Foundations manual](../foundations/README.md)). Don't share the AI chat that holds the minutes.
