---
title: Ministry Teams
emoji: 🙋
sidebar_position: 6
---
A ministry team is the people who serve in a ministry, such as greeters, ushers, nursery workers or the sound team. Churchit asks each person by email or text whether they can serve at an event, keeps track of their answer, reminds them before the day, and helps you fill the gaps.

:::note[Example]
The Hospitality ministry has a Greeter position with eight people. Sunday Worship needs two greeters. You click Fill Open Needs on the Event, and Churchit asks the two people who served longest ago. Tom opens the link in the email and clicks Accept.
:::

Sarah declines because she is away, so the team coordinator gets an email, and you click Fill Open Needs again to ask the next person. The ministry has Remind Days Before set to 3, so three days before Sunday, Tom and the new greeter get a reminder.

## Positions

A Ministry Team Position is one job on a ministry's team, such as Greeter in the Hospitality ministry.

- Under **People**, add everyone who can fill the position. Only these people can be asked for it.

- **Most Times a Month** on each row limits how often a person is asked, and 0 means no limit. Members set this number themselves on the **Serving** page of the member portal, under **How often you serve**.

- Tick **Needs Background Check** when the position needs a current, cleared [Background Check](../people/background-checks.md), such as Nursery Worker. Under **Required Checks**, pick the kinds of checks it needs, for example Criminal Background and Child Safety Training, or leave it blank to accept any cleared check. Each check must be cleared and still current on the day of the event.

- Tick **Block People Without Checks** to refuse an assignment for someone who doesn't have the checks. If you leave it unticked, you only get a warning. You'll also see a warning when you add someone like this to People.

On the [Ministry](ministries.md), set the **Team Coordinator**, who gets an email when someone declines, and **Remind Days Before**, which is how many days before an event the people serving get a reminder. If it's 0, no reminder is sent.

## Plan who must serve

On an [Event](events.md), use **Team Needs** on the Service Plan tab to list the positions it needs and how many people each one takes. Recurring events and Fill From Template copy these needs. **Notes** on a need is a note to the people in that position, and each person sees only the note for their own position.

## Ask people to serve

**Fill Open Needs.** Click **Actions**, then **Fill Open Needs**, on the Event. The Ministry Team Schedule and Ministry Team Grid reports have the same button, which fills every event that matches the dates, church and ministry in the filters.

- For each position, it picks from the position's People, starting with whoever served longest ago, or never.

- It skips anyone who is blocked on that date, is serving at the same time, lacks a check the position needs, already has their Most Times a Month, or has died. It asks each person for only one position at an event.

- It never asks a person twice for the same place, even if they declined. After someone declines, click it again to fill the place.

- It doesn't fill an event that has already started.

**Ask one person.** On the Connections tab of the Event, add a Ministry Team Assignment with the position and the person. Churchit warns you, but still saves, if the person has a blocked date then, is serving at another event at the same time, lacks a needed background check, already has their Most Times a Month, or has no email address. You can't change the event, position or person after you save, so if one is wrong, delete the assignment and make a new one.

## Requests, answers and reminders

Each new assignment starts as **Pending**. Once a day, each person gets one email listing their new requests. To send the waiting requests right away, click **Send Requests Now** on the Ministry Team Assignment list. **Requested On** stays empty until the request is sent, so you can see in the list which ones are still waiting.

- Each request has a link to **Accept** or **Decline**, with an optional reason. The link works without signing in. People can also answer on the **Serving** page of the member portal or on its home page, and they can change their answer until the event starts.

- The **Status** of the assignment shows the answer: Pending, Accepted or Declined.

- When someone declines, the Team Coordinator gets an email and the place opens up again.

- Everyone who hasn't declined gets one reminder, once the event is Remind Days Before away. A request sent that same day counts as the reminder for that day, so someone asked late gets the reminder the next day.

- If the site can send texts, each request and reminder also goes by text to anyone who said yes to texts for Serving (see [Consent](../communications/consent.md) in the Communications manual). The emails go to everyone asked to serve.

No email goes out until the site has an outgoing Email Account. Someone with no email address and no text consent is never asked, so check the warning when you save. To change the wording, edit the Email Templates Ministry Team Request, Ministry Team Reminder, Ministry Team Decline and Ministry Team Replacement.

On the Serving page, **Show the schedule** opens the order of service for each event where the member serves. As long as they haven't declined, it also shows the key and arrangement of each song, the team notes, the note for their position and the rehearsal media for the songs.

**Email the team.** To write to everyone serving at an event, click **Actions**, then **Email the Team**, on the Event. It goes by BCC to everyone who was asked and hasn't declined. The email is kept on the event's timeline, and a message tells you who has no email address.

## When a volunteer cannot come

Volunteers who can't come can ask someone else to take their place. On the Serving page, or on the page the request email opens, they click **Ask someone else** and choose a person. The list shows only people in that position who are free then.

- The person they choose gets a request right away, but the volunteer is still serving until that person accepts. A volunteer can have only one of these requests waiting at a time.

- When the person accepts, the volunteer's assignment changes to Declined with the reason Replaced by and the name, and the Team Coordinator gets an email saying who is taking the place.

- If the person declines, nothing changes for the volunteer.

- Either way, the volunteer gets an email with the answer.

:::note[Example]
Sarah is on the nursery for Sunday but her son is sick. On the Serving page she clicks Ask someone else and chooses Mary. Mary accepts from her email. Sarah's assignment changes to Declined, Replaced by Mary, and the nursery coordinator gets an email saying Mary is taking the place.
:::

## Blocked dates

A Ministry Team Block holds the dates when someone can't serve, such as a vacation. Tick **Whole Household** to block everyone in their family. Members add and remove their own blocks on the Serving page. A block only warns you and doesn't stop an assignment, but Fill Open Needs skips the person.

A block can repeat. Set **Repeat** to Weekly, Every Other Week or Monthly on the Same Weekday, and if you want, a **Repeat Until** date. Monthly uses the weekday and week of the From Date, for example the first Sunday. A repeating block must end before it repeats, so a weekly block can be at most 7 days long. A monthly block that starts on a fifth Sunday covers only the months that have one.

:::note[Example]
Tom works every other weekend. He adds a block on the Serving page from Saturday to Sunday, with Repeat Every Other Week. Fill Open Needs then never asks him on those weekends.
:::

If you have branch churches, only the person's own church can add a block for them.

## Calendar link for volunteers

Members can see the events where they serve in the calendar on their phone or computer. On the Serving page, they click **Make a calendar link**, then **Subscribe**, or copy the link into their calendar app. The calendar keeps itself up to date. Anyone with the link can see where the member serves, so if it was shared by mistake, **Stop this link and make a new one** replaces it.

## Team Schedule and Team Grid

- The Ministry Team Schedule report shows the positions of each event in a date range: how many people each needs, how many have accepted or haven't answered yet, how many places are open, and who was asked. Tick **Only Open Positions** to see the gaps. On an Event, **View**, then **Team Schedule**, opens it for that event.

- The Ministry Team Grid report shows several weeks at once: a row for each position and a column for each event. Each cell shows the open places in red and the people asked: green for Accepted, orange for Pending and gray for Declined. Click an open place to ask someone for it. It shows 8 weeks at first, and at most 60 events.

**Last Served** and **Times Served (90 Days)** on the Connections tab of the [Person](../people/person.md) form count the events where the person accepted an assignment. Filter the Person list by them to find people who haven't served lately.
