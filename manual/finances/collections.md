---
title: Collections
emoji: 💵
sidebar_position: 2
---
A Collection is the money that the church received at one service or event (an [Event](../ministries/events.md)), such as the Sunday offering. Each gift gets its own row, called a donation, which says who gave, how much, to which fund and how.

<picture>
  <source srcset="../../churchit/public/manual/finances/collections-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/finances/collections-light.webp" alt="A Collection: the date and the totals, and the Donations table with one row for each gift">
</picture>

:::note[Example]
After the Sunday service, two counters open a new Collection for Sunday Worship. They type the expected total of the deposit, then enter each envelope: the giver, the amount, the fund and Cash or Check. Once the donations add up to the expected total, the collection shows Ready to Submit. The treasurer checks it and clicks Submit, and the gifts now count in the fund balances and on each giver's statement.
:::

## Count a collection

1. Open **Collections** and click **Add Collection**.

2. Choose the **Event** where you took the collection. Today's services are at the top of the list. Churchit sets the **Date** to the day and time of that service. Even if you enter the collection days later, keep the date the gifts were received, because giving statements count each gift by this date.

3. Count the money and type the total in **Expected Total**, for example the total of the deposit slip.

4. Add a row in **Donations** for each gift (see below). **Imbalance** shows the difference between the donations and the Expected Total.

5. Save. A draft shows **Unbalanced** while its donations do not add up to the Expected Total, and **Ready to Submit** when they do.

6. Check the collection and click **Submit**. Churchit won't submit a collection that has an imbalance, so find the missing or wrong gift first.

Linking each collection to its Event lets you compare giving across the different kinds of service later.

## Enter donations

Each donation row has **Person**, **Amount**, **Fund**, **Check #** and **Payment Type**.

- In **Person**, type a name or an envelope number to find the giver. Link every gift you can to a person, because only linked gifts appear on giving statements and personal reports. A gift with the Payment Type **Check** must have a Person and a Check #.

- Press Tab to move to the next column. Pressing Tab in Payment Type adds a new row, which starts with the same fund and payment type as the row above it. The first row uses the fund marked as the **Default Fund**.

- If one check is for two funds, enter it as two donations with the same check number, one for each fund.

- Open a row to see its **Notes**, under **More**.

- The totals for the collection, each fund and each payment type update as you type.

**Envelope numbers.** A person can have an **Envelope Number**, which is the number on their offering envelopes or the reference on their bank transfers. Type it in the Person field to find the giver. Two people in the same church can't have the same number. When members are signed in, the Give page shows them their envelope number as the reference to use.

## Non-cash gifts

When someone gives property instead of money, such as equipment or food, add a donation row with the Payment Type Non-Cash. Churchit sets the amount to 0 and opens the row so you can type what was given in **Description**.

The church describes the gift but doesn't put a value on it, so a non-cash row can't have an amount. The giver's statement shows the description instead. Non-cash gifts don't change fund balances, collection totals or the giving reports. You can mark another Payment Type as non-cash on its form.

**Payment types.** Churchit starts with Cash, Check, Online and Non-Cash, and you can add your own. Don't rename Check or Online, because Churchit asks for a check number on Check and records every online gift as Online.

## Print and reconcile

- **Print** (Ctrl+P) opens the **Collection Count Sheet**: the cash, check and other amounts for each fund, with the totals, and a list of the non-cash gifts.

- After you save, click **View**, then **Bank Reconciliation Report**, to compare the collection with the bank deposit slip. It lists each check on its own line (a check split across funds stays one line), and the cash and other money as one line for each payment type and fund. It leaves out non-cash gifts, because they don't go to the bank. You can use it for a draft or submitted collection, but not a cancelled one.

## Thank-you emails

To email a receipt to each giver when a collection is submitted, tick **Email Receipts** on the Messages tab of **Giving Settings**. Each giver with an email address then gets one email with their amount. This is off on a new site, and while it's off, a submitted collection shows a note that givers get no receipt.

Online gifts send their own receipt, and imported collections don't send any. The email uses the Email Template **Donation Acknowledgment**. If you made your own copy of the Donation Acknowledgment notification earlier, turn that copy off when you turn this setting on, or givers will get two emails.

## Giving reports

You'll find the giving reports in the **Giving** folder of the sidebar. They only count submitted collections.

- **Donations**: each gift in a date range (this month to start with), with a total and filters for fund, payment type and person.

- **Donations by Person** and **Person Donations**: each person's gifts, or one person's gifts, in a date range.

- **YTD Giving by Person**: each giver's total this year, the number of gifts, the average gift and last year's total. A check split across funds counts as one gift, and so do one person's cash gifts in the same collection.

- **First-Time Givers**: the people whose first gift of money was in the last 90 days. Change **Window (Days)** to look further back.

- **Lapsed Givers**: the people whose last gift was more than 90 days ago but within the last year, along with when they last attended. People who have died are left out. It helps you notice someone who may need a call.

- **Bank Reconciliation**: see above.

Non-cash gifts don't count as gifts in these reports or in the Givers number in Weekly Metrics.

On the Person form, **First Gift**, **Last Gift** and **Lapsed Giver** come from the submitted collections. Only Church Finance, Church Manager and System Manager users see these fields. If you're a Church Manager, you can have the Lapsed Givers list emailed to a finance user: click **...**, then **Setup Auto Email**.
