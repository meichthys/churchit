---
title: Event Check-Ins
emoji: ✅
sidebar_position: 7
---
An Event Check-In records that someone arrived at an event. Check-ins keep children safe: each child gets a name tag with a security code, the adult who brings them gets a matching pickup tag, and a volunteer releases the child only to someone with the right code. Check-ins also fill in the event's attendance.

<picture>
  <source srcset="../../churchit/public/manual/ministries/event-check-ins-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/ministries/event-check-ins-light.webp" alt="The Check-In Station: a search for Bethlehem shows the family, with one person already checked in, two people chosen and Check In (2)">
</picture>

There are four ways to check in:

- **The Check-In Station**: a volunteer at the door finds families by name or phone and checks them in. This is the main way.

- **The self check-in kiosk**: families check themselves in on a tablet at the door.

- **Pre check-in**: before leaving home, a member uses the member portal to choose who is coming, then shows a code at the door.

- **By hand**: staff add an Event Check-In in the desk, or tick people in the Person list and click **Actions**, then **Check In**. These don't give a security code, so use the station for children who need a pickup tag.

:::note[Example]
The church has ticked **Print Security Codes** in Check-In Settings. On Sunday at 9:45, the Smith family arrives at the children's wing. The volunteer types "Smith" at the Check-In Station, taps the two children and clicks Check In.
:::

Two name tags print with the code K7M2, along with a pickup tag with the same code for the father. After the service, he shows his pickup tag. The volunteer clicks Verify Pickup, types K7M2, sees both children and the people allowed to collect them, and releases the children.

Each check-in has a **Kind**: **Regular**, **Guest** (a visitor added at the station) or **Volunteer** (a person who serves). A Volunteer check-in gets no security code, isn't counted in the room capacity, and doesn't start a follow-up card for a first visit. Every kind sets the person's attendance row to Checked-In. You can check a person in to an event only once.

## Check-In Station

The Check-In Station is the quickest way to check people in as they arrive. Open it from the sidebar, or from **Actions**, then **Check-In Station**, on an Event. Church Check-In volunteers use it.

1. Choose the **Event** at the top. The station opens on the event last used on that computer if it's today, or otherwise on the next event from today. If you check people in to an event on another day, the station asks you first.

2. Type part of a name, a nickname, a family name or a phone number. The results are grouped by family, so you can check parents and children in together. People who have died aren't listed.

3. Tap the people who arrived (or **Select all** for a family) and click **Check In**. Press Enter to check in a single match at once.

Untick **Print name tags** to check people in without printing.

Each person in the results shows their age, their grade and, in red, their allergies. A stethoscope icon means the person has medical notes or an emergency contact, and you can tap it to read them. Only Church Check-In, Church People Editor and Church Manager users see it.

**Scan Card.** A person can show their Member QR Card (see the [People manual](../people/README.md)) or a pre check-in pass instead of saying their name. Click **Scan Card** and hold it in front of the camera. The camera works only when your site uses https.

## New visitors

Click **New Visitor**, or **Add them as a new visitor** when a search finds no one. Confirm the name and the phone number, and click **Add & Check In**.

- The station first looks for people already in Churchit with the same name, or with a similar name and the same phone number. If it finds the right person, click **Check In** next to them, and nobody new is added. Otherwise click **Add as New Visitor**.

- The new person gets the Membership **Visitor** and the Source **Check-In**, so they aren't listed in the member directory. They are checked in as a Guest.

- For a visiting child, type the **Birth Date**. If the child comes without an adult who is in Churchit, open **Emergency Contact** and type a name and phone number.

## The Checked In list

The list on the right shows everyone checked in to the event, newest first, with their photo. It updates by itself, so you also see the check-ins of other stations. To find someone, type part of a name or a security code in **Filter by name or code**. Each row has these buttons:

- **Reprint** the name tag.

- **Undo** the check-in.

- **Check out**: for someone without a pickup tag, such as an adult or a volunteer, who has left. A child with a pickup tag leaves only through Verify Pickup.

- **Page parents** (the bell): sends a short message to each Adult of the child's household. Adults who said yes to texts for Child Safety get a text, and the others get an email. An Adult named in a Pickup Restriction for the child gets nothing. The station then shows the names of the parents it reached. If it shows **No parent reached**, send a runner to find them. You can page a child's parents once every 2 minutes.

:::caution[After checkout or pickup]
Once a person is checked out or collected, only the reprint button stays, and the check-in can't be undone or deleted. Undoing or deleting a check-in removes the Checked-In row from the event's attendance. It also closes the follow-up cards that the check-in started.
:::

To page by text, you need a gateway in **SMS Settings** with the Church Check-In role in its Allowed Roles. Without one, the station sends only emails.

## Headcount

Not everyone in a room checks in by name. To count them all, type the number of people in the room in the **Headcount** box under Checked In and click **Save**. The event's attendance total is whichever is larger: the headcount or the number of people counted by name. The box appears only once the event has started.

:::note[Example]
The youth room has 23 teenagers, but only 15 checked in. The leader types 23 in Headcount, so the event's attendance total is 23.
:::

## Team

The **Team** tab lists the people who accepted a ministry team position at the event. Click **Check In** next to a name to check that person in as a Volunteer. Their name tag shows the word Volunteer and their position.

## Age and grade limits

In the **Who Can Check In** section on the Attendance tab of an Event, set **Minimum Age**, **Maximum Age**, **Minimum Grade** and **Maximum Grade**. The limits go by the person's age and grade on the day of the event. Someone with no birth date (or no graduation year) doesn't pass an age (or grade) limit.

If someone is outside a limit, the station opens a window with the reason, and you can click **Yes** to check them in anyway, or **No**. The station checks new visitors against the limits too. The kiosk and pre check-in don't offer the event to anyone outside a limit. Volunteers aren't checked against the limits.

A recurring event passes its limits on to each occurrence. You can't check in to the template of a recurring event, so the station shows only its dates.

## Room capacity

An event's capacity is the total **Capacity** of the rooms in its approved room bookings. If it has no approved booking, or the rooms have no capacity, there's no limit. The people in the room are those who are checked in and haven't been collected or checked out. Volunteers aren't counted. Set **Room Capacity** in **Check-In Settings**:

- **Off**: no capacity check.

- **Warn** (at first): the check-in is saved, and the station shows an orange warning when the room is over capacity.

- **Block**: the station, the kiosk, pre check-in and the Event Check-In form refuse a check-in when the room is full. When a child is collected, a place opens again.

## Verify Pickup

Use Verify Pickup when an adult comes to collect a child. It works only when **Print Security Codes** is ticked in **Check-In Settings**. A household keeps one code for the whole day, even for a child checked in later or at another event. No two households have the same code on the same day.

Adults who check in without a child get no code. Someone whose age and household role Churchit doesn't know gets one. To give a code to an adult whom someone must collect, set that person's **Household Role** on the Family to Child.

In a household with a child who has an active [Pickup Restriction](../people/family.md#pickup-restrictions), every check-in gets a new code, so a pickup tag finds only the people it was printed with.

```mermaid
flowchart TD
    A["A family arrives"] --> B["The Check-In Station finds them by name or phone"]
    B --> C["Tap who arrived and click Check In: a name tag prints for each, with the household's code"]
    C --> D["The adult who will collect the children keeps the Pickup tag"]
    D --> E["Verify Pickup: type or scan the code"]
    E --> G{"Is the adult an Adult of the household or an Authorized Pickup?"}
    G -- "Yes" --> H["Release: Churchit records who collected the child"]
    G -- "No, or a Pickup Restriction" --> I["Do not release the child. Ask staff."]
```

1. Click **Verify Pickup** at the top of the Check-In Station.

2. Type the 4 characters of the code on the adult's pickup tag and press Enter, or click **Scan** and hold the tag's QR code in front of the camera.

3. The station shows each child checked in with this code today, with their photo and event. Below them, you see who may collect them: the Adults of the household and the family's Authorized Pickups, with their photos. The Pickup Restrictions are in red: who may not collect which child, and what to do.

4. Compare the adult at the desk with these people. Release the child only to one of them.

5. Keep a tick beside each child the adult is taking, and click **Release** beside the adult. Churchit records on each child's check-in who collected them, when, and which volunteer released them.

**Good to know**

- The station won't release a child to a restricted person. Only a Church Manager can override this, and they must give a reason, which Churchit records with the manager's name.

- If a parent has no pickup tag, but the Checked In list shows their children with a code, someone else may have checked them in. First make sure who the parent is. Then type the code in Verify Pickup to see everyone who has it and at which event, click **Undo** on each of those check-ins, and check the children in again. They get a new code, and the old tag finds nobody. Do the same when a Pickup Restriction starts after the child has checked in.

- If the station shows **No child is checked in with this code today**, do not release the child. Ask a member of staff. A code from an earlier day won't work. If the station shows two families, ask for the child's name.

- In the Event Check-In list, pills show **Awaiting Pickup**, **Picked Up** and **Checked Out**. Add the Collected By and Collected At columns to see who collected each child and when.

- Authorized Pickups and Pickup Restrictions are kept on the Family (see the [People manual](../people/README.md)).

- If you have more than one church, the station finds only check-ins for your church's events and for shared events.

## Name tags

A name tag prints for every check-in at the station. You can also print tags from an Event Check-In (**Print Name Tag**), from the Event Check-In list, or for any people from the [Person](../people/person.md) list (**Actions**, then **Print Name Tags**).

In **Check-In Settings**:

- **Print Security Codes**: for children's ministry. A child and everyone checked in with them get the same code on their tags, and an extra **Pickup** tag with their names and the code prints for the adult who collects them.

- **Print Allergies on Name Tags**: prints a person's allergies, from the Allergies field of the Person, under their name. Pickup tags never show allergies.

- **Tag Formats by Kind**: a different tag for Regular, Guest or Volunteer check-ins. New sites start with a Volunteer row that prints the word Volunteer and the position.

Name tags show the person's Nickname, or their first name if they don't have one. Tags are print formats: **Name Tag** for the browser and **Zebra Name Tag** for Zebra printers. To change the layout, duplicate the format, edit the copy and choose it in Check-In Settings.

## Label printer setup

Choose how tags reach the printer under **Name Tag Printing** in **Check-In Settings**, set the label size (4 × 2 in is the common Zebra name tag, 2.25 × 1.25 in the common Dymo one), and click **Print Test Tag**:

- **Browser**: works with any printer that has a driver (Zebra, Dymo, Brother or an office printer). The print window opens for each batch. On a check-in computer, start Chrome with the --kiosk-printing option and make the label printer the default printer to skip the window.

- **Zebra Browser Print**: silent printing to a Zebra printer connected to the station computer. Install Zebra's free Browser Print app on that computer, make the printer its default, and allow this site when it asks. Set **Printer DPI** to match the printer (203 or 300).

- **QZ Tray**: silent printing to any printer that the station computer can see. Install the free QZ Tray app and, if needed, type the **Printer Name**.

- **Network Printer**: needs no software on the station computer. Type the IP address of a Zebra printer on the same network as the Churchit server. This needs a server on the church network.

If you have more than one church, add a row under **Printers Per Church** for each one that prints to its own printer, and fill in only what's different. A station always prints to the printer of its user's church.

## Self check-in kiosk

A self check-in kiosk lets families check themselves in on a tablet or a computer at the door. It shows only today's events whose Event Type has **Allow Self Check-In** ticked, from a time before the start (**Self Check-In Opens (Minutes Before Start)** in Check-In Settings, 60 at first) until the end.

To set up a kiosk:

1. Add a User for the kiosk device, with the role **Church Check-In Kiosk** and no other role. With more than one church, give it exactly one Church User Permission, for the church it serves. In **Restrict IP**, type the address of your church network, so that the login works only at church.

2. Tick **Allow Self Check-In** on each Event Type that families may check in to by themselves.

3. On the kiosk device, open `/check-in-kiosk`, sign in as the kiosk user and leave the page open.

Families must type their whole phone number, because part of a number finds nobody. The kiosk then shows the people in that household who may check in now, with their photo and grade. Anyone already checked in is grey and can't be ticked again.

The family ticks who is coming, picks an event if there's more than one, and taps **Check In**. The tags print using the printer settings of the kiosk's church. If the household already has a pickup code today, the kiosk prints the name tags without a new pickup tag, so use the earlier one.

A family that doesn't have the earlier pickup tag, or sees someone as checked in whom they didn't check in, asks at the welcome desk. The Check-In Station warns the volunteer when a kiosk printed the family's pickup tag.

The kiosk doesn't find the household of a child who has an active [Pickup Restriction](../people/family.md#pickup-restrictions), because the restricted person may know its phone number. This family checks in at the Check-In Station, or with a pass from the member portal.

The kiosk can't add visitors, check people out or open any record. Children leave through Verify Pickup at the Check-In Station. QZ Tray doesn't work on the kiosk page.

## Pre check-in

Members can check in before they arrive. When an event of their church allows self check-in and check-in is open, a member opens **Check-in** in the member portal, ticks the people who are coming, picks the event and taps **Show our pass**. The pass holds a code. When they get to church, scan it at the station with **Scan Card**, or at a kiosk with a handheld scanner. The people are then checked in and their tags print.

- A member can choose only themselves and the children they may edit. To let an Adult also choose the other adults of the household, tick **Adults may pre check in other adults in their household** in Check-In Settings.

- The code works only until the event ends, and only while check-in is open. Scanning it a second time checks in nobody new.
