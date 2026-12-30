---
title: Event Sign-Ups
emoji: 📝
sidebar_position: 4
---
An Event Sign-Up is a person's place at an event: who's coming, what they're bringing, what they chose and what they owe. Use sign-ups when you need to know ahead of time who's coming, such as for a dinner, a retreat, a class or a mission trip. Members sign up in the member portal, guests on the website's Register page, and staff in the desk.

<picture>
  <source srcset="../../churchit/public/manual/ministries/event-sign-ups-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/ministries/event-sign-ups-light.webp" alt="An Event Sign-Up: the event, the person, Attending, the status and the notes">
</picture>

:::note[Example]
The women's retreat takes 40 people, costs $75, and needs 10 people to bring a dish. On the Event, you tick Allow Sign-Ups and Allow Guest Sign-Ups, set Capacity to 40, add a Selection called Adult with the price $75, and add a Sign-Up Item called Dish with Quantity Needed 10. Anna signs up on the Register page with her sister and one dish. She pays online, and the sign-up is Confirmed. When the 40 places are taken, new sign-ups go on the waitlist.
:::

## Open an event for sign-ups

On the **Registration** tab of the [Event](events.md):

1. Tick **Allow Sign-Ups**. Signed-in members can then sign up.
2. To let guests sign up on the website too, tick **Allow Guest Sign-Ups**, and tick **Publish** on the Details tab.
3. Set the limits and prices that you need (see below), then save.

**Sign-Ups Open On** and **Sign-Ups Close On** set when members and guests can sign up. Leave a date blank for no limit. If Sign-Ups Close On is blank, members still can't sign up for an event that started before today. Staff can add a sign-up in the desk at any time.

## Where people sign up

- **The Register page**: people who aren't signed in use the Register page of the website. It shows the published events that take guests and start today or later. The page isn't in the website menu, so put a link to /register on a web page, in an email or in a QR code, or add it to the menu (see the [Website manual](../website/README.md)).

Guests type a name and an email, and can add a phone number and notes. They never see anyone else's name.

- **The member portal**: on the **Sign-Ups** page, a signed-in member sees every event of their church that takes sign-ups now, even if it isn't published or doesn't take guests. If an event has selections or questions, the member is sent to the Register page to choose the options and answer the questions. Members sign up as their own person.

- **The desk**: staff add an Event Sign-Up for a person. Only events with Allow Sign-Ups ticked are offered.

**Bringing others.** On the Register page, signed-in members can tick the people in their own household who are coming too, and anyone can click **Add a person** and type the name of someone else who is coming. Each person takes a place, and a registration can bring at most 20 other people.

**Guests and their Person.** A guest's sign-up has no Person at first, but a moment later Churchit links it to the one person whose name and email or phone match. If nobody matches, Churchit adds the guest as a Visitor with the Source Sign-Up, and records possible duplicates for staff to check (see [Clean Data](../people/clean-data.md) in the People manual). If the matched person already has a sign-up for the event, the new sign-up stays without a Person, with a comment that names the other sign-up.

## Who comes and what they bring

- Each person can have only one sign-up for an event, not counting Cancelled ones.

- **Attending** says whether the person signing up is coming. While it's ticked, they're in the **Attendees** table with the other people who are coming.

- While a sign-up is Confirmed, each attendee is on the event's attendance with the type Signed-Up. If the sign-up stops being Confirmed, Churchit removes that row only if it still says Signed-Up.

- **Sign-Up Items** are things or jobs the event needs, such as food or setting up chairs. Add them to the event's Sign-Up Items table with the **Quantity Needed**. People choose items and quantities on their sign-up, and **Quantity Signed Up** on the event adds them up. Tick **Limited** on an item to refuse sign-ups once its quantity is reached. A sign-up that only brings items, with Attending unticked, doesn't take a place. You make the list of items under **Sign-Up Items** in the Events & Ministries folder of the Settings sidebar.

## Status

Each sign-up has a status that only Churchit sets:

| Status | Meaning |
| :--- | :--- |
| **Confirmed** | The person has a place. |
| **Pending** | The sign-up is waiting for approval or payment, and holds its places in the meantime. |
| **Waitlisted** | The event is full, and the sign-up is waiting for a free place. |
| **Cancelled** | The sign-up no longer counts. It keeps its record, and the person can sign up again. |

To cancel a sign-up, open it, click the **...** menu, then **Cancel Registration**. Members can cancel their own sign-up with **Cancel my sign-up** on the Sign-Ups page of the member portal. They can open a sign-up that staff added for them, but only the church office can change or cancel it.

## Capacity and the waitlist

**Capacity** is the number of people who can come. Leave it at 0 for no limit. Add **Selections** when people choose an option, such as Adult or Child, each with its own price and capacity if needed. Each attendee then chooses one.

When a capacity is full, a new sign-up is **Waitlisted**, and the whole party waits together. If staff move a sign-up to another event, it counts as new there. If that event is full, the sign-up is Waitlisted, and its places in the first event go to the first event's waitlist.

A party larger than a capacity can't sign up. When places become free, Churchit gives them to the party that has waited longest and fits. Places become free when a sign-up is cancelled, declined or deleted, when a party removes an attendee, when a payment hold ends, or when you raise a capacity.

:::note[Example]
The dinner has 50 places, and all are taken. The Jones family of four signs up and is Waitlisted. Then a couple cancels. That frees two places, but the Jones family needs four, so they keep waiting. Mr. Brown, who signed up alone after them, gets one of the places. Later a family of three cancels, so four places are free, and the Jones family is Confirmed and gets an email.
:::

## Approval

If you want to approve each sign-up yourself, tick **Sign-Ups Need Approval**. New sign-ups are then Pending and hold their places until you decide. Open one and click **Actions**, then **Approve** or **Decline**. Only Church Manager and Church People Editor users can do this. A declined sign-up is Cancelled, and its places go to the waitlist. If people or items are added to an approved sign-up, it needs approval again.

## Prices and discounts

Give each Selection a price per attendee, and each Sign-Up Item a price per item. Churchit works out the **Amount Due** of a sign-up: the price of each attendee's selection, plus each item's price times its quantity, less the discount. The person signing up can't change a price.

Add rows to **Discounts** on the Registration tab:

- **Code**: applies when the person types its code in **Discount Code** on the Register page. Capital letters don't matter. The box appears only while the event has a valid code.

- **Early Bird**: applies to sign-ups made on or before its **Valid Until** date.

- **Group**: applies when a sign-up brings at least its **Minimum Attendees**. Use it only when the selections have a price.

- **Freely Given**: applies to every sign-up.

Each discount takes off its Amount, or its Percent if Amount is empty. Any discount with a Valid Until date ends after that day. If more than one discount applies, only the largest comes off, and the amount due never goes below 0.

**Freely given.** "Freely you have received; freely give" (Matthew 10:8). When an event has a price, its form asks you to consider giving it freely. Click **Offer It Freely** to add a Freely Given discount of 100 percent. Every sign-up is then free, sign-ups waiting for payment are confirmed, and the Register page shows each price as freely given. A freely given event needs no Sign-Up Fund, unless the discount has a Valid Until date.

## Payments

If an event has a price and isn't freely given, choose a **Sign-Up Fund** on the Registration tab. The fund must belong to the church of the event, or be shared.

- **With online giving** (a payment gateway in **Giving Settings**): a sign-up with an amount due is Pending and holds its places for 24 hours. The person gets an email with a **Pay now** link, and the Register page shows the link too. When the payment arrives, Churchit records it in a collection for the fund and confirms the sign-up.

The collection row has no person, so the payment doesn't appear on a giving statement. If the sign-up isn't paid within 24 hours, Churchit cancels it and gives its places to the waitlist.

- **Without online giving**: a sign-up with an amount due is Confirmed right away, with the payment status **Unpaid**. The Register page and the confirmation email ask the person to pay at the church.

When a person pays in cash or by check, open the sign-up and click **Actions**, then **Record Offline Payment**, and put the money in the weekly collection. If a payment arrives after the hold has ended, or a paid sign-up is cancelled or declined, the payment status becomes **Refund Due** and Church Finance gets an alert.

Refund the payment at the payment processor, then click **Actions**, then **Record Refund** (see the [Finances manual](../finances/README.md)). Only Church Finance and Church Manager users record payments and refunds, and only a Church Manager can delete a paid sign-up. You can't add anything that costs more to a paid sign-up, or move it to another event, so make a new sign-up instead.

## Questions

To ask questions when people register, such as a T-shirt size or allergies, make a [Question Set](question-sets.md) (see [Question Sets](question-sets.md)) and choose it in **Question Set** on the Registration tab. The Register page asks the questions for the person signing up and for each person they bring.

A required question must be answered for each person. You'll find the answers in the **Answers** section of each sign-up and in the Event Registrations report. Staff can't type answers in the desk, so to add a sign-up for an event with required questions, use the Register page.

## Emails and reminders

- **Confirmation**: each time a sign-up becomes Confirmed (when it is approved, paid, moved off the waitlist or moved to another event), Churchit emails a confirmation with a calendar file to the person who signed up. Pending and Waitlisted sign-ups don't get one. To change the text, edit the Email Template **Sign-Up Confirmation**. To stop these emails, delete that template.

- **Payment**: the Email Template **Sign-Up Payment Due** holds the text of the email with the Pay now link.

- **Reminder**: set **Reminder Days** on the Registration tab to the number of days before the event, or 0 to send none. For each Confirmed sign-up, the person who signed up gets one reminder by email, and one text if they agreed to texts for Event Registrations. The other attendees don't get a reminder. To change the wording, edit the Email Template **Sign-Up Reminder**.

For people with a portal login, the emails have a **See your sign-up** link. Churchit sends them only when the site has an outgoing email account. Anyone who said no to Event Registrations doesn't get a reminder.

## Reports

- The Event Registrations report has a row for each person who's coming, with the sign-up, their selection, the status and the payment. Choose an event to get a column for each of its questions, with each person's answer.

- The Event Sign-Up Items report shows who's bringing what.

If you have more than one church, a sign-up belongs to the church of its event. Sign-ups for a shared event are shared too.
