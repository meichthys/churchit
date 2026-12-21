---
title: Notifications
emoji: 🔔
sidebar_position: 5
---
A Notification is an automatic email that Churchit sends when something happens, such as a new prayer request or a task that's due. The people it's for also see it in the bell at the top of the desk. If the site has no Email Account that can send, the email isn't sent, but the bell still shows it.

These notifications are already on when Churchit is installed. A System Manager can change who gets them and what they say in Notifications (in the Settings sidebar):

- **New Prayer Request for the Prayer Team**, **Approved Prayer Request for the Prayer Team** and **New Private Prayer Request** (see the [Prayers manual](../prayers/README.md)).
- **New Care Request**, **New Alms Request** and **Alms Request Approved** (see the People and Finances manuals).
- **Task Due** and **Room Booking Decided** (see the [Operations manual](../operations/README.md)).
- **Position Aged Out**: emails the Church Managers when a position ends because the person holding it grew older than its Maximum Age (see [Roles in the church](../people/person.md#roles-in-the-church)).

The reminders for overdue follow-up cards, overdue care requests and planned visits are turned on and off in **People Settings**, under Reminders. A System Manager can change their text in Notifications, but can't turn them on or off there.

## Shipped notifications

Churchit also ships notifications that are off until a System Manager turns them on:

| Notification | What it does |
| :--- | :--- |
| **Birthday Greeting** | Emails an active person on their birthday. |
| **Anniversary Greeting** | Emails the primary contact of a married, active couple on their anniversary. |
| **New Member Welcome** | Emails a person when their Membership becomes Member and their Status is Active, with a link to the member portal. |
| **Visitor Follow-Up** | Emails the Church Managers when someone is added as a Visitor (or with no Membership). |
| **Event Reminder 24h** | Emails every user with the Church User role, which is every member with a portal login, the day before each published event that doesn't repeat. Turn it on only if you want all members to get these reminders. |
| **Meeting Minutes Published** | Emails the minutes to the Church Managers when they are published. |
| **Position Term Ending** | Emails the Church Managers 30 days before a position ends. |
| **Background Check Expiring** | Emails the Church Pastoral Care users 30 days before a background check expires. |
| **Expense Pending Approval** | Emails the Church Managers about a new expense. |
| **Consent Renewal** | See [Consent](consent.md) above. |

You can't turn on a shipped notification itself. To use one, make a copy:

1. Open **Notifications** (in the Settings sidebar) and open the notification by its name.
2. Click the **...** menu, then **Duplicate**.
3. Tick **Enabled** on the copy and save it.

Your copy keeps its text when Churchit is updated, so to get a newer text, duplicate the shipped notification again. A receipt for each giver of a collection is a setting in Giving Settings (see the [Finances manual](../finances/README.md)).
