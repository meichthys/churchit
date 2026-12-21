---
title: Consent
emoji: ✅
sidebar_position: 4
---
People can choose how the church may contact them. A Communication Consent records one answer: the person, the channel (email, text message, push notification, phone or post), a purpose (or blank for every purpose), **Given** or **Withdrawn**, when they said it and how. You'll find a person's consents on the Connections tab of their Person form.

<picture>
  <source srcset="../../churchit/public/manual/communications/consent-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/communications/consent-light.webp" alt="A Communication Consent: the person, the channel, the purpose and the status">
</picture>

:::note[Example]
Mrs. Lee no longer wants the church newsletter, but she does want to hear from the care team. She has a Withdrawn consent for email with the purpose Church News, so a Church News email leaves her out. An email with the purpose Pastoral Care still reaches her.
:::

## Record an answer

Church People Editor, Church Pastoral Care and Church Manager users can add a consent. You can't change the answer after you save it, so if someone changes their mind, click **Record a Change of Mind** and save the new answer. The newest answer counts, and when two have the same date and time, it's the one saved last. A yes for every purpose doesn't undo a no for one purpose: to start that purpose again, record a yes for that purpose.

## Purposes

A Communication Purpose is a reason the church contacts people, such as Church News or Pastoral Care. Churchit uses some of them itself, so you can't delete these:

| Purpose | Used for |
| :--- | :--- |
| **Church News** | A new Church Email. |
| **Group Messages** | A Church Email sent from a Group. |
| **Child Safety** | A page to parents from the Check-In Station. |
| **Event Registrations** | Reminders of an event sign-up. |
| **Serving** | Ministry team requests and reminders. A person gets a ministry team text only with text consent for Serving, but the ministry team emails go to everyone asked to serve. |

You can add your own purposes.

## Ask first, or contact until they say no

In the UK, the EU and other places, the law says that people must agree before a church contacts them. If that applies to you, tick **Contact People Only With Their Consent** on the Settings tab of the [Church](../foundations/churches.md), and the church will contact only people who said yes. When the box isn't ticked, the church contacts people until they say no. The church never contacts a person who has died.

**Texts and push notifications always need a yes first**, even when the box isn't ticked. People can say yes on the Preferences page of the member portal, on a Connection Card, or to you. When someone tells you yes, record it by adding a Communication Consent with the channel SMS (or Push).

## Where answers come from

- **Unsubscribe links**: when someone unsubscribes from a Church News email, or turns off Church News email on the Preferences page, everyone at your church who uses that email address is recorded as having said no to Church News. The link in an email with another purpose records a no to that purpose only. A resubscribe from the Person form records a yes for that person only.

- **The Preferences page**: signed-in members see their primary email address and phone number, and one row for each purpose with an **Email** switch. There's also a **Text** switch when texts are set up and the member has a phone number that gets texts, and a **Push** switch when the member allowed notifications on a device. A switch saves at once. A member with no email address sees a note to contact the church office.

- **Connection Cards**: the Stay in Touch section has **Email Me Church News and Events** and **Text Me Church News and Events**. When Churchit processes the card, each ticked box records a yes to Church News. Nothing is recorded if the card has no email or phone for it, if the card is Spam, or if it's linked to a person who doesn't have that email or phone yet. A ticked box doesn't replace an earlier no.

Automatic emails (Notifications) leave out an address only when nobody who uses it may be contacted. Staff always get the work notices meant for them.

## Ask people to renew their consent

A church that ticks Contact People Only With Their Consent can ask people every two years whether they still want its emails. To set this up, a System Manager duplicates the **Consent Renewal** notification and turns the copy on (see [Shipped notifications](notifications.md#shipped-notifications) below). Two years after a person last said yes to email, the copy emails them a **Yes, keep in touch** link, which works without a login.

The link records a new yes for each email purpose the person allows, and the next reminder comes two years later. If they do nothing, Churchit doesn't ask again until they next change their choices. To ask after a different time, change **Days Before or After** on your copy. People whose last answer was no, and people who have died, get no reminder.
