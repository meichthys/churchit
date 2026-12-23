---
title: Church Discipline
emoji: 🕊️
sidebar_position: 22
---
A Discipline Case is a confidential record of church discipline with one person, step by step as Jesus teaches in Matthew 18:15-17. Its aim is to restore the person (Galatians 6:1). Only the leaders that you give the Church Discipline role, such as the pastor, the elders and the deacons, can see or change cases. Church Manager, office and care team users can't open them.

:::note[Example]
Elder Brown hears that Tom, a member, has left his family. He meets Tom alone and opens a case with a Private Conversation step. Tom doesn't listen, so a month later Elder Brown goes back with two other elders and adds a With Witnesses step. Tom repents, the elders add a Restoration step, and they set the Status to Restored.
:::

## Give the leaders access

The pastor, the elders and the deacons get the Church Discipline role profile from their positions. When a person with a login holds a **Pastor**, **Elder** or **Deacon** position in the **Positions** table of their [Person](person.md), their login gets the profile. When the position ends, the login loses the profile. This also gives the desk to a leader who is only a member, and it opens on the Discipline Case list.

Only a System Manager can give one of these positions to a person who has a login, let them hold it for longer, or link a login to a person who holds one. The church office can still record these positions for people who don't have a login, and can end a position.

To give the profile to another position, such as Bishop, a System Manager adds **Church Discipline** to the **Role Profiles** of that position type. To give it to one more leader, a System Manager adds **Church Discipline** to the **Role Profiles** of the leader's **User**. If a leader holds one of these positions, end the position to take the profile away.

A profile that you add by hand stays only with a leader who never held one of these positions. If their position has ended or hasn't started yet, Churchit takes the profile away again, so give them a position instead.

## Open a case

1. Open **Discipline Cases** (in the Membership folder) and click **Add Discipline Case**.
2. Pick the **Person**.
3. In **Summary**, write the concern in a few factual words.
4. Save.

## Record each step

1. Add a row to **Steps** for each meeting with the person: the **Date**, the **Stage** and **Who Was There**.
2. Open the row to write the **Notes**.
3. Save. The case shows the **Stage** of its latest step.

| Stage | Meaning |
| :--- | :--- |
| **Private Conversation** | One person talks with the other alone (Matthew 18:15). |
| **With Witnesses** | One or two others go along (Matthew 18:16). |
| **Before the Church** | The leaders tell the matter to the church (Matthew 18:17). |
| **Restoration** | The person repents and the church receives them back (2 Corinthians 2:6-8). |

## Close a case

1. Set the **Status**: **Restored** when the person repents, **Removed from Membership** when the church removes them, or **Closed** when the case ends in another way.
2. Fill in the **End Date**.
3. Save.

When you save a case as **Removed from Membership**, the person's Membership changes to Contact, their Status to Inactive, and their Inactive Reason to Removed from membership, as for a [member transfer](member-transfers.md) out. Staff who can see people will see this change on the [Person](person.md), but not the case.

The person's positions that give a role profile, such as Elder, end on the same day, so a removed leader can no longer open cases.

To receive the person back into membership later, ask the church office to set their Status to Active and add a Membership life event on their [Person](person.md).

:::caution[Keep cases private]
Write facts, not rumors, and only what the leaders need. A case has no change history, so a deleted note or case is gone for good. Cases don't show on the person's timeline or in search. If a leader connects an AI app, it can read the cases that the leader can.

In a comment, @mention only other leaders, because a mention shows the comment to that user. The email about a mention or an assignment names only the case, not the person. Files that you attach to a case must be private.
:::

**Good to know**

- A leader never sees a case about themselves. Churchit knows the leader by the **Portal User** on their [Person](person.md), so link each leader's login there. Only a System Manager can remove their own.

- With more than one church, leaders see only the cases of their own churches, and only the person's church can open a case for them.

- When AI is turned on (see [AI and your church's data](../foundations/ai-and-your-churchs-data.md)), Churchit's AI features send cases only to a local or zero retention model, and Flow knowledge doesn't read them.

- Remove Personal Data keeps the case but deletes its comments and attachments.

- Churchit refuses a comment that @mentions a user who can't open the case.
