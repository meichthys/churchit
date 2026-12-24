---
title: Who can see pay
emoji: 🔒
sidebar_position: 1
---
Pay is private, so payroll starts only when a System Manager turns it on, and only the people that you choose can open it. Positions in the church, such as Treasurer or Elder, give the access to the people who hold them.

<picture>
  <source srcset="../../churchit/public/manual/payroll/who-can-see-pay-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/payroll/who-can-see-pay-light.webp" alt="The Who Can See Pay window: each position that gives access to pay, and who holds it now">
</picture>

:::note[Example]
Grace Church turns on payroll. Ruth, the treasurer, can now add workers and run payroll. The pastor and the two elders can open every pay slip, but can't change it. The church doesn't want its secretary to see pay, so the System Manager unticks Secretary. The office manager has the Church Manager role and can't open any of it.
:::

## Turn payroll on

1. Open **Churchit Features** and tick **Payroll**. A window lists the positions that give access to pay, and who holds them now.
2. Untick each position that shouldn't see pay.
3. Click **Turn On Payroll**. Reload the page when Churchit asks.

| Position | What it gives |
| :--- | :--- |
| **Treasurer** | Can see and change every worker's pay, and run payroll (the **Church Payroll Editor** role profile). |
| **Pastor**, **Elder**, **Deacon**, **Trustee** and **Secretary** | Can see every worker's pay, but not change it (the **Church Payroll** role profile). |

A person gets the access while they hold the position and have a login. When the position ends, the access ends too. Someone who used only the member portal until then also sees Church Payroll.

To change your choice later, click **Who Can See Pay** under the Payroll box. The choice is for a whole position in every church on the site, so you can't leave out one elder.

To give access to someone who holds none of these positions, a System Manager adds **Church Payroll** or **Church Payroll Editor** to the **Role Profiles** of their user (see [Staff logins](../people/logins.md#staff-logins)).

A profile that you add by hand stays only with someone who never held one of these positions. If their position has ended or hasn't started yet, Churchit takes the profile away again, so give them a position instead.

## Turn payroll off

Untick **Payroll** in **Churchit Features** and save. The positions lose their access, and Church Payroll leaves the menus. Nothing is deleted, so your records are there again when you turn it back on. Someone who got a payroll role by hand keeps it until a System Manager takes it from their user.

**Good to know**

- While payroll is on, only a System Manager can give one of these positions to a person who has a login, let them hold it for longer, or link a login to a person who holds one.

- The Church Manager and Church Finance roles don't give access to pay. But someone who can write code for your website, as a Church Manager can, or who runs the site, as a System Manager does, can still find a way to it. Give these roles only to people you would trust with pay.

- Everyone who can read expenses sees what payroll cost in total. If your church pays one person, that total is that person's pay.

- With more than one church, payroll users see only the pay of their own church. At the main church, they can choose **Include Branch Churches** to see the pay of its branches too (see [More than one church](../foundations/more-than-one-church.md#see-the-branches-as-well)).

- A comment on a pay record can @mention only people who can open that record.

- When AI is turned on (see [AI and your church's data](../foundations/ai-and-your-churchs-data.md)), Churchit's AI features send pay only to a local or zero retention model, and Flow knowledge doesn't read it. If someone who can see pay connects an AI app, the app can read the pay that they can.
