---
title: Missionaries
emoji: 📣
sidebar_position: 1
---
Each missionary, family or ministry that your church supports gets one Missionary record. That could be a single worker, a couple and their children, or an organization such as a Bible college. The record holds their contact details, the support the church gives, their letters and the place where they serve.

<picture>
  <source srcset="../../churchit/public/manual/missions/missionaries-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/missions/missionaries-light.webp" alt="The Details tab of a Missionary: title, status, agency, country, mission statement and Publish">
</picture>

:::note[Example]
The Smith family serves in Kenya with a mission agency, and your church gives them $500 each month. You add one Missionary called The Smith Family, list John, Mary and their two children in the **People** table, pick their agency and set the support. Churchit then makes a draft Expense each month, shows the family on the website and its map, and takes turns featuring them and your other missionaries in the bulletin as the Missionary of the Week.
:::

## Add a missionary

1. Open **Missionaries** and click **Add Missionary**.
2. Type the **Title**, the name people know them by, such as The Smith Family. Two missionaries in the same church can't have the same Title.
3. Pick the **Status**. A new missionary starts as Active.
4. Fill in the tabs you need (see below), then save.

On a new site, the setup wizard has a **Missionaries You Support** step. Each row with a name there becomes an Active missionary with its agency, country and email. The website won't show any of them until you tick **Publish** on each one. In that step, tick **Sensitive** for a missionary who serves where it's unsafe to be named.

The form has these tabs:

- **Details**: the Status, the Agency, the photo, the **Mission Statement**, the Publish and Sensitive boxes, the **People** table, and the **Field Location** with the **Country** and the map pin. The Mission Statement is one or two sentences about their work, which the bulletin and the Church Directory print under the missionary's name.

- **Contact**: the **Emails**, **Phone Numbers** and **Addresses** tables. They work the same way as on a Person. Mark one email and one phone as primary, and tick **Mailing** on the address that gets mail from the church. The tables show **Bounced** and **Returned** when email or mail sent there came back.

- **Support**: the amount and frequency of the church's support, and the automatic expenses (see below).

- **Letters and Notes**: the letters from the missionary (see below), a **Related Documents** table and a **Notes** box.

- **Connections**: the Bulletins that featured the missionary and, for Church Manager and Church Finance users, the Expenses made for them.

## Who the record is about

List the [People](../people/person.md) the record is about in the **People** table on the Details tab. For a family, that's the parents and the children. For an organization, it's your contact person there. To add a whole household at once, click **Add Family** under the table and pick the [Family](../people/family.md). Everyone in the family who isn't listed yet is added to the table. Save the form to keep them.

You'll see the missionary record on the Connections tab of each person's Person form. When the Church Directory includes missionaries, these people appear under the missionary in the missionaries section and aren't shown again on their family pages.

## Status

- **Active**: the church sends or supports this missionary now.

- **Pending**: the church doesn't support this missionary yet, for example because it's still considering them. A Pending missionary still counts as a current missionary and can be the bulletin's Missionary of the Week.

- **Inactive**: the church no longer supports this missionary. The record stays for your history, but it's left out of the Church Directory, the Missions page of the website and its map, and the bulletin's Missionary of the Week.

You can add more statuses under **Missionary Statuses**. Only the status called Inactive hides a missionary, so any status you add counts as a current missionary. Don't rename or delete Inactive.

## Show a missionary on the website, or keep them private

Two boxes on the Details tab control what the public sees:

- **Publish**: tick it to show the missionary on the Missions page of your website. The page shows a card for each published missionary who isn't Inactive or Sensitive, with the photo, the agency, the country and the website. It also shows a map with a pin for each of them whose location is set.

- **Sensitive**: tick it for a missionary who serves in a closed or dangerous country. A Sensitive missionary is never shown on the website, on the map or on sermon slides, even when Publish is ticked. The website map says how many missionaries it's leaving out for their safety, without names. The bulletin leaves them out unless **Include Sensitive Missionaries** is on in **Bulletin Settings**. The Church Directory hides their country, email and website.

The form shows a colored note at the top that says whether the missionary is published, sensitive or both.

:::note[Example]
A couple serves in a country where Christian work isn't allowed, so you tick Sensitive. Members can still find them by name in the Church Directory and pray for them, but no stranger can find their country or contact details on your website.
:::

Add a photo when you can. The website shows it on the missionary's card and on their pin on the map.

## Place the missionary on the map

The **Field Location** section on the Details tab holds the **Country** and the pin on the missions map. It opens by itself when it has a Map Address or a Country. Otherwise, click **Field Location** to open it. There are two ways to place the pin:

- Pick a **Map Address**. Churchit places the pin on that address and, when you save, fills in the Country from it for the website card and the bulletin. You can't change the Country while a Map Address is set. The Map Address is separate from the Addresses on the Contact tab, because missionaries often get their mail somewhere other than where they serve. Pick a new Address for the town where they serve, or one of the mailing addresses if it's the same place.

- Drag the pin to the exact spot on the map.

A missionary with no pin still has a card on the website, but no pin on the map. The website map and the Missionary Map on the workspace show each pin within about 1 km of its spot, so a pin never marks a home.

When you save a new pin, it moves on the website map and the Missionary Map on the workspace within a few seconds, even for people who already have them open. Nobody needs to reload the page.

Churchit only places the pin while **Look Up Addresses for the Map** is on in **People Settings**. It's on unless your church turns it off. If it's off, place the pin by hand.

## Support and automatic expenses

On the Support tab, record the **Support Amount**, the **Support Frequency**, the **Support Start Date** and the **Support End Date**. The end date can't be before the start date. After the Support End Date, the bulletin no longer picks the missionary as the Missionary of the Week, but the website still shows them until you set the status to Inactive.

Churchit can create the expense for each support payment for you. Tick **Auto-create Expenses** (it appears once the Support Amount is filled in) and choose an **Expense Type**. Churchit then makes a draft Expense for each support period, charged to that expense type and its fund. A Church Finance user checks each draft and submits it (see the [Finances manual](../finances/README.md)).

:::note[Example]
You support the Smith family with $500 Monthly from January 1. You turn on Auto-create Expenses on April 10. After you save, Churchit makes four draft Expenses in the background, for January 1, February 1, March 1 and April 1. On May 1, the next draft appears by itself.
:::

**Good to know**

- Automatic expenses need a Support Amount above zero, a Support Start Date, an Expense Type and one of these frequencies: Weekly, Bi-Weekly, Monthly, Bi-Monthly, Quarterly or Yearly. Without a start date or an expense type, Churchit makes nothing. You can add more frequencies under Support Frequencies, but while Auto-create Expenses is on, Churchit won't save a missionary with a frequency from outside this list. It also won't save one without a Support Amount above zero while Auto-create Expenses is on.

- Churchit makes the drafts in the background when you save a change to the support details, and checks again every day for the next period that's due. It doesn't make any drafts after the Support End Date.

- Churchit counts the next period from the newest expense it made for the missionary. If you delete the newest draft, Churchit makes it again the next day, so to skip one payment, leave its draft unsubmitted.

## Letters from missionaries

Missionaries often send prayer letters or newsletters. Keep them in the **Letters to the Church** table on the Letters and Notes tab, so you have a history and know which letters the church has heard.

1. Add a row and fill in the **Date Received**.

2. Attach the letter in **File**, or click the pencil icon at the end of the row and type or paste the text in **Content**.

3. Tick **Share With Church** when someone should read the letter to the church. If the church must not hear a letter, tick **Private** instead, which hides Share With Church and keeps the letter off the to-do lists. Staff who can open the missionary can still read it.

4. After the letter is read to the church, open the row and fill in the **Shared Date**.

Share With Church doesn't publish the letter anywhere. Letters are for the church office only, and no web page shows them. What the box does is put the letter on these to-do lists:

- **Letters Not Yet Read** (in the sidebar) lists the letters with Share With Church ticked and no Shared Date. Check it each week to find letters that still need to be read.

- **Letters To Be Shared** in the Communications module lists the same letters, along with letters that people in the church sent.

- **Missionary Letters** (in the sidebar) lists every letter of every missionary.

:::note[Example]
A prayer letter from the Smiths arrives by email. You attach it and tick Share With Church. On Sunday the pastor reads it from the pulpit. On Monday you type Sunday's date in Shared Date, and the letter leaves the Letters Not Yet Read list.
:::

Use the **Related Documents** table for other records about the missionary, such as a Person, an [Event](../ministries/events.md) or a [Collection](../finances/collections.md).

## Where missionaries show up

- **Website**: the Missions page shows published missionaries who aren't Inactive or Sensitive. The page goes away if your church turns Missions off in **Churchit Features**.

- **Bulletin**: the Missionary of the Week changes each week, going through the missionaries in title order. Churchit skips Inactive missionaries, those whose Support End Date has passed and, unless Bulletin Settings allows it, Sensitive ones. You can choose another missionary on the bulletin, but you can't save a Sensitive one chosen by hand unless Bulletin Settings allows it. The bulletin shows the photo, the country, the agency and the Mission Statement.

- **Church Directory**: tick **Missionaries** in the Extra Pages of the Church Directory to add a missionaries section. It's off until you tick it. It lists the missionaries who aren't Inactive, with their people, agency, country, Mission Statement and website.

- **Sermon slides**: a sermon presentation can show a slide about a published missionary who isn't Sensitive (see the [Study manual](../study/README.md)).

- **Prayer requests**: a Prayer Request can be for a missionary (see the [Prayers manual](../prayers/README.md)).
