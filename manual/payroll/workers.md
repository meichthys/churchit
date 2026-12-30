---
title: Workers
emoji: 👷
sidebar_position: 3
---
A worker is someone whom the church pays, such as the pastor, a secretary or a custodian. The record holds the name and address for the tax papers, how often they're paid, and the pay that stays the same.

<picture>
  <source srcset="../../churchit/public/manual/payroll/workers-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/payroll/workers-light.webp" alt="A Payroll Worker: the legal name, how often they're paid, and the Regular Pay table">
</picture>

## Add a worker

If Churchit works out your tax, a window asks for everything at once (see [Add a pastor](us-pastors.md#add-a-pastor)). Otherwise:

1. Open **Workers** and click **Add Payroll Worker**.

2. To fill in the name and address, click **Copy from a Person** and choose the person. If you don't see the button or the person there, type the name and address yourself.

3. Correct the **Full Legal Name** if the worker's tax papers show another one.

4. Choose **How Often Paid**, type the **Start Date**, and save. The next pay run lists the worker by itself.

**Good to know**

- The name and address are copied once. A worker has no link to the person in People, so the record keeps its name when the person is renamed, merged or has their personal data removed. When someone moves, change the address in both places.

- If the person has no address of their own, Churchit copies the one of their family.

- **Tax ID Ending** holds the last four digits only. Keep the full number on the signed paper. In the United States, **Social Security Number** holds the full number for [Form W-2](us-pastors.md#fill-in-form-w-2), and only Church Payroll Editors can see it. Leave it blank if you don't use that form.

- When someone leaves, type the **End Date**. For 60 days you can still add them to a pay run, for a last payday.

- When someone comes back, use the same record, so that their year totals stay together. Clear the filter of the list to find it. Then clear the **End Date**, and set the **Start Date** to the first day back.

- You can't delete a worker who has a pay slip.

## Pay that stays the same

**Regular Pay** holds the lines that come back on every payday, such as the pastor's pay and the tax that's withheld from it. Type them here, or tick **Use These Lines on Every Payday** when you type a [pay slip](pay-runs.md#type-a-pay-slip).

A row counts from its **From Date**, until a newer row with the same item, kind and Owed To takes its place. That way you can type a raise ahead. An amount of 0 ends the line from that date on.

What counts is the last day of the pay period, not the payday. If you pay June on July 3, that pay slip still shows the pay of June.

If you change the item, the kind or the Owed To of a row, an older row of the same line would count again, so Churchit ends that line with a row of 0. Leave the row of 0 in.

Rows in gray don't count today: a newer row took their place, or they start later.

:::note[Example]
The pastor gets $4,000 a month, and $4,200 from July. In May the treasurer adds a row: Ministry Pay, 4,200, from July 1. The June pay slip still shows $4,000, and the July one shows $4,200.
:::

When a new tax year starts, the pay run reminds you that the tax amounts are from last year. Compare them with the new tax tables, or ask your accountant. If they're still right, click **Mark as Checked**.
