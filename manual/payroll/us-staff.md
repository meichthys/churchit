---
title: Staff in the United States
emoji: 🧹
sidebar_position: 9
---
For a church in the United States, Churchit also works out the pay slip of a secretary, a custodian or anyone else who isn't a minister: the federal income tax, and Social Security and Medicare for the worker and the church.

First set the employer to **Calculate** (see [Turn it on](us-pastors.md#turn-it-on)). Paying the IRS, Form 941 and the tax tables work the same as for a pastor.

## Add someone

1. Open **Workers** and click **Add Payroll Worker**. In **Kind of Worker**, choose **Other Staff**.

2. In **Regular Pay**, type the amount for each payday, or an hourly rate.

3. Copy the answers from the worker's signed Form W-4. If you have none, untick **Signed Form W-4 on File**. The IRS then wants tax withheld as for a single person.

4. Tick **No State Tax Withheld**, or add the [state tax](us-state-tax.md).

5. Look at **Each Payday** at the bottom, then click **Add Worker**.

:::note[Example]
In 2027, a single secretary gets $1,500 twice a month. The church withholds $86.33 of federal income tax, $93.00 for Social Security and $21.75 for Medicare. It pays another $114.75 of its own, so it owes the IRS $315.83 for this payday.
:::

## Pay someone by the hour

Type the rate in **Or Hourly Rate**, and leave the amount blank. For overtime, add a row **Overtime** with its own rate.

On each payday, click the worker's name in the [pay run](pay-runs.md) and type the hours of the pay period. The box starts blank, so nobody is paid for the hours of the last time. If the worker had no hours, tick **No Regular Pay This Time**. The pay slip shows the hours and the rate.

Type the state tax there too, because it changes with the hours.

When the rate changes, add a row to [Regular Pay](workers.md#pay-that-stays-the-same) with the new rate and the day from which it counts.

## Social Security and Medicare

The worker pays 6.2% for Social Security and 1.45% for Medicare, and the church pays the same amount on top.

- If the church pays someone less than $100 in a calendar year, neither tax is due. From $100 on, both count from the first dollar.

- Social Security stops when the pay of the year reaches the limit of the IRS, which is $192,300 in 2027.

- A health premium that's withheld before tax lowers both taxes. What the worker saves in a 403(b) plan doesn't.

- If someone gets more than $200,000 in a year, another tax comes on top. Churchit doesn't work that one out, so the pay run stops.

If you start in the middle of a year, record the earlier pay first (see [Start in the middle of a year](start-in-the-middle-of-a-year.md)). Churchit needs it for the $100 and for the yearly limit.

In an Opening or Correction run you type both taxes yourself. If you leave them out, the next payday takes them from that pay too.

## If the church filed Form 8274

A few churches opted out of Social Security and Medicare for their staff with Form 8274. If yours did, type the day in **Form 8274 Filed On** on the [employer](employers.md). The church then takes neither tax and pays neither, and the workers pay the tax for the self-employed with their own tax return.

Churchit stops a pay run that still has one of the two taxes, because paying it can end the church's choice. If an earlier payday took one of them by mistake, give it back with a Correction before you type the day.

## Good to know

- **Exempt workers.** Someone who claims on Form W-4 to be exempt has no federal income tax withheld. Tick **Exempt From Withholding**. It lasts until the middle of February of the next year. From January on, the pay run reminds you to ask for a new form, which has to be signed in the new year. Social Security and Medicare still count.

- **Form W-2.** Churchit doesn't fill in this form for staff yet. Set the [Payroll Register](payroll-register.md) to **Year**, and type its numbers at `www.ssa.gov/bso`, which is free.

- **Rare cases.** Tick **Religious Order, Form 4029, Visa or Overseas Work** if it fits. You then type this worker's tax yourself.

- Churchit doesn't check the minimum wage, or who has to get overtime. Your state's website tells you the rules.

Churchit does not give tax or legal advice. Ask someone who knows church taxes if you aren't sure.
