---
title: Follow-up
emoji: 🧭
sidebar_position: 17
---
Follow-up makes sure that everyone who needs a next step gets one: a first-time guest gets a welcome call, a new member gets a coffee invitation, a person who asked about baptism hears from the pastor. A **Follow-up Workflow** is the list of steps, and a **Follow-up Card** is one person moving through those steps, on a board like sticky notes on a wall.

<picture>
  <source srcset="../../churchit/public/manual/people/follow-up-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/people/follow-up-light.webp" alt="A follow-up board, with cards in the Welcome Call and Coffee Invitation steps">
</picture>

:::note[Example]
The Welcome workflow has three steps: Welcome Call (Sarah, 2 days), Coffee Invitation (the pastor, 7 days) and Connect to a Group (Tom, 14 days). When a guest's Connection Card arrives, a card opens at Welcome Call and Sarah gets a to-do and an email. After her call, she drags the card to Coffee Invitation, and the pastor gets the next to-do. Once the guest has joined a group, Tom closes the card with the outcome "Joined Tuesday Bible Study".
:::

## Make a workflow

1. Open **Follow-up Workflows** and click **Add Follow-up Workflow**. Give it a name.

2. On the Details tab, add one row in **Steps** for each step, in order. In **Assign To**, choose who takes the step, and in **Due In (Days)**, how many days they have. If you leave a step without a user, it's assigned to nobody, and Churchit warns you when you save.

3. On the **Automation** tab, choose what starts a card (see below) and any actions.

4. Tick **Active** and save.

When you save, Churchit makes a board with a column for each step. Click **Open Board** to see it. You can't remove a step while there are open cards on it. Only Church Managers can add and change workflows.

When AI is turned on (see the [Foundations manual](../foundations/README.md)), **Describe the Process** on a new workflow drafts the steps, triggers and actions from your words, such as "Call a first-time guest in 2 days, invite them for coffee after 5 days, and send a welcome email". Check the draft, pick Assign To for each step, and turn on Active when it is ready.

## Follow-up cards and the board

```mermaid
flowchart LR
    T["A trigger, such as a guest's Connection Card"] --> C["A Follow-up Card opens at the first step"]
    C --> S1["Welcome Call: Sarah gets a to-do"]
    S1 -- "drag the card" --> S2["Coffee Invitation: the pastor gets a to-do"]
    S2 -- "drag the card" --> S3["Connect to a Group: Tom gets a to-do"]
```

A Follow-up Card shows the person's phone and email, the step, and when it's due. A person can have only one open card on a workflow, so if you merge two records of one person, only the older open card on each workflow stays open. To add a card by hand, open the person, go to Connections and click **+** next to Follow-up Card.

- **Move**: drag the card to the next column on the board, or open it and click **Move To**. Whoever has the new step gets a to-do and one email, and the due date starts again.

- **Snooze**: hide a card until a date, 7 days at first. It comes back by itself.

- **Close**: do this when the follow-up is done, and write what happened in **Outcome**. Closing the card also closes the to-do.

The Follow-up Cards list opens with the open cards, soonest due first. Clear the Status filter to see closed cards. If a Connection Card started the card, its reason shows the interests the guest ticked and their message.

## Start cards by themselves

On the Automation tab, under **Start a Card When**, add a row for each event that should start a card. Leave **Which** blank to start on any value, or choose one:

- **Connection Card**: a guest sends a card. Which is the interest they ticked.

- **First Check-In**: a person checks in for the first time ever (volunteer check-ins do not count). Which is the Event Type.

- **Signed Up**: a sign-up becomes Confirmed. Which is the Event Type. A card starts for each attendee who has a Person.

- **Form Submitted**: a person sends a form. Which is the Question Set.

- **Life Event Added**: a life event is added, for example a Baptism. A Wedding added by an import doesn't start a card.

- **Membership Type Becomes** and **Member Status Becomes**: a person's membership or status changes to this value.

- **On Smart List**: once a day, everyone new on a saved list gets a card, each person only once.

- **Step Reached** and **Card Closed**: a card on another workflow reaches a step (type the **Step**, or leave it empty for every step) or closes. The new card shows the first card as its **Source**. A workflow cannot start itself, and it can start only from a workflow of the same church.

If the person already has an open card on the workflow, a second one doesn't start. For a shared event or form, the person's own church does the follow-up.

:::note[Example]
When a Welcome card closes, you want new members to get a Membership Class card. On the Membership Class workflow, add a **Card Closed** trigger with Which set to Welcome.
:::

## Actions on a workflow

A workflow can do work by itself when a card opens, reaches a step or closes. On the Automation tab, add a row in **Actions**. In **When**, choose Card Opened, Step Reached (with its Step, or empty for every step) or Card Closed. In **Action**, choose:

- **Send Email**: choose a Purpose and an Email Template.
- **Send Text**: choose a Purpose and type the **Text Message**.
- **Add to Group**: choose a Group of your church.
- **Add Tag**: choose a Tag.

A message can use {{ first_name }}, {{ last_name }}, {{ display_name }}, {{ full_name }} and {{ step }}. You can't save a workflow with any other placeholder. A message goes only to people who allow the Purpose, and a text only to people who said yes to texts. Each action runs once for each card, event and step.

To see what ran, open the Connections tab of the workflow, or Follow-up Action Runs in the Visitors & Follow-up folder. **Done** means the action ran, **Skipped** means there was nothing to do (for example, the person has no address or is already in the group), and **Failed** shows the error. A failed action doesn't run again.

## Follow-up volunteers

Give a volunteer the **Church Follow-up Team** role profile. They see only the cards assigned to them, on the board and in the list, and can move, snooze and close those cards. After they move or close a card, they can still open it but not change it. Once signed in, the volunteer opens Follow-up Cards.

Church People Editor and Church Pastoral Care users can add and change any card.

## Reminders and notices

- On any card, click **...**, then **Remind Me**, to get a reminder at a time you pick, or **Follow** to get an email when the card changes (turn on Send Notifications For Documents Followed By Me in your user settings).

- To email the person assigned to an overdue card, a Church Manager ticks **Email When a Follow-up Card Is Overdue** under Reminders in **People Settings**. **Days After the Card Is Due** sets when (1 day at first). No email is sent for snoozed cards.

- The shipped **Visitor Follow-Up** notification can email the Church Managers about each new visitor (see [Notifications](../communications/notifications.md) in the Communications manual).

## AI suggestion on a new card

When AI is turned on and a Church Manager has turned on suggestions on new requests (see the [Foundations manual](../foundations/README.md)), any new card started by a Connection Card or a form gets an **AI suggestion** comment that says which workflow fits and why, and gives a first email. Click **Draft the Email** to open a new, unsaved Church Email to the person, then read it, change it and send it yourself. AI never moves the card or sends a message.
