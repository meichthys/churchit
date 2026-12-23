---
title: Expenses
emoji: 💸
sidebar_position: 8
---
An Expense records money that the church pays out, such as a utility bill, a missionary's support or a repair. Each expense has an **Expense Type**, which names the fund that pays for it. When you submit the expense, the money comes out of that fund.

<picture>
  <source srcset="../../churchit/public/manual/finances/expenses-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/finances/expenses-light.webp" alt="An Expense: title, date, amount, type and fund">
</picture>

## Add an expense

1. Open **Expenses** and click **Add Expense**.
2. Fill in the **Date**, the **Amount** (more than 0), the **Vendor** and the **Type**. The vendor's Default Expense Type fills Type for you.
3. Save. The expense is **Pending** until someone submits it.
4. Click **Print** to get the **Expense Voucher**, a check request with lines for signatures.
5. Click **Submit** when the expense is approved.
6. After you pay it, fill in **Paid On** and **Payment Reference**, such as the check number.

If a saved expense would take its fund below zero, it shows an orange note with the balance the fund would have, so whoever submits it sees that first. To undo an expense, cancel it.

**Good to know**

- Choose a **Ministry** on an expense to add it to that ministry's Total Expenses when you submit it.

- Churchit makes a draft expense each day for each missionary support payment that's due, if the missionary has Auto-create Expenses on (see the [Missions manual](../missions/README.md)). These drafts show the **Missionary**, and it's up to you to check and submit them.

- An expense with a title such as "Payroll, Friday, January 29, 2027" comes from a [pay run](../payroll/pay-runs.md). It names nobody, and you can't cancel it by itself. To put its money back, someone who runs payroll cancels the pay run.

- Churchit has no approval step for expenses apart from Submit. If you want the Church Managers emailed about each new expense, a System Manager can turn on a copy of the **Expense Pending Approval** notification (see [Notifications](../communications/notifications.md) in the Communications manual).

## Expense types

Expense Types sort your expenses for reports, such as Utilities or Office Supplies. Each one names the fund that pays for it. You can also group them: tick **Is Group** on Utilities, then choose Utilities as the **Parent Expense Type** of Electricity and Water. When you choose a group in the Expenses report, it then shows the types under that group.

Every church shares the same expense types, but the fund that a type names may not be shared. If a branch is told that the fund belongs to another church, either share that fund or give the branch its own expense type with a fund it can use.

## Suggest Type with AI

When AI is turned on (see the [Foundations manual](../foundations/README.md)), Church Finance and Church Manager users see **Suggest Type** on a new or draft expense. The AI reads the expense's notes, the names of your expense types and, if the vendor has **Is a Business** ticked, the vendor's name. It never gets the amount, the fund or bank details. Click **Use This Type** to fill in Type, then save.

Tick Is a Business on each vendor that is a company, shop or organization, because the name of a vendor who is a person is never sent. If a vendor's name or email matches a person in your directory, the vendor counts as a person even with Is a Business ticked. You won't see Suggest Type on an expense made for a missionary, because the Missionary sets its type.
