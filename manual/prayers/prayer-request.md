---
title: Prayer Request
emoji: 🙇
sidebar_position: 1
---
A Prayer Request is one need that someone asks the church to pray for. It holds the request text, the person or thing it is for, who may read it, and its status, from Requested to Answered.

<picture>
  <source srcset="../../churchit/public/manual/prayers/prayer-request-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/prayers/prayer-request-light.webp" alt="A Prayer Request: title, who it is for, requester, status, type, visibility, Urgent and the number of prayers">
</picture>

:::note[Example]
Anna asks the church to pray for her mother's surgery. She opens My Prayer Requests in the member portal, writes the request, picks her mother in **Prayer For** and chooses **Prayer Team**. The pastors and the prayer team get an email, and the prayer team sees the request on the Prayer List in the member portal. Three weeks later the surgery went well, and the pastor sets the status to Answered.
:::

## Where requests come from

- **The desk**: staff open **Prayer Requests** and click **Add Prayer Request**.

- **The member portal**: a member opens **My Prayer Requests** and shares a request. The page lists the member's own requests with their status, who can see them, who they are for and how many times people prayed for them.

- **The website**: a guest who is not signed in fills in the anonymous form at /prayer-request-anonymous/new. The **Ask for prayer** links on the website open it. After a guest sends it, the page says that staff read each request before it goes on the prayer list. A request from a guest always waits for approval (see below).

## Fill in a request

- **Title**: a few words, such as Surgery for my mother.

- **Type**: the kind of request. You can add types under **Request Types**. The **Request** text is optional for the types Unspoken and Salvation and required for every other type.

- **Prayer For**: the person that the request is for. Leave it blank for a general request, such as peace in the church. To pray for another kind of record, such as a Missionary, a Family or a Group, change **Prayer For Type** first.

- **Visibility**: who may read the request (see below). A new request is Private until you choose.

- **Urgent**: tick it for a need that cannot wait (see below).

- **End Date** (in the Listing and Expiry section): the last date and time that the request stays on the prayer lists. Leave it blank to keep the request until its status changes.

## Who can read a request

The **Visibility** field decides who may read a request:

- **Private**: only the person who made it and the pastoral care team (Church Pastoral Care, Church Manager and System Manager users).

- **Prayer Team**: also the prayer team. The Prayer List in the member portal marks these requests **Prayer team only**, to ask the team to keep them within the team.

- **Whole Church**: also every member, on the Prayer List in the member portal. Only these requests can go in a bulletin.

## Approve a request for the prayer list

Visibility says who may read a request. **Approved for List** says whether the request is ready to show. A request shows on the Prayer List and in bulletins only when both allow it.

A request that staff or a member adds is approved at once. A request from a guest on the website is not, because anyone can type anything into a public form. It shows to nobody but the pastoral care team until someone approves it.

1. Click **Awaiting Approval** in the sidebar or on the workspace. It lists the requests that are not approved, not Private and not closed, the oldest first.
2. Open a request and read it.
3. Tick **Approved for List** in the Listing and Expiry section and save.

To approve many requests at one time, select them in the list, click **Edit**, set **Approved for List** and click **Update**. Only Church Manager, Church Pastoral Care and System Manager users can change this box.

:::note[Example]
On Monday morning the church secretary opens Awaiting Approval and finds four requests that guests sent over the weekend. Three are real needs, so she approves them. The fourth is an advertisement, so she deletes it.
:::

## Status and End Date

A new request starts as **Requested**. The other statuses are **Being Prayed For** and **Answered**. Church Manager, Church Pastoral Care and System Manager users can set any status. The member who made a request can only mark it Answered, or set it back to Requested (see [The Prayer List in the member portal](#the-prayer-list-in-the-member-portal)). The prayer team and other staff can see the status but not change it.

When the status changes to Answered, Churchit fills in **Answered On** with that day. The Prayers Answered This Month card and the reports of answered prayers count by this date. If you move the request away from Answered, Answered On is cleared.

You can add statuses under **Request Statuses**. A request leaves the prayer lists when its status is Answered, or a status named exactly **Archived** or **Closed**. A status with any other name keeps the request open.

The End Date takes a request off the prayer lists without a change of status. After that time, the request no longer shows on the Prayer List or in new bulletins. It still shows in the desk lists until you set its status.

After a request is Answered, Archived, Closed, not approved or past its End Date, members other than the person who asked cannot open it or pray for it, also from a link in an old email.

:::note[Example]
A student asks for prayer during exam week and sets the End Date to Friday at 11:59 PM. After that time the request leaves the Prayer List by itself. It still counts in the Active Prayer Requests list in the desk until the pastor sets it to Answered.
:::

This is why the **Active Prayer Requests** card on the Summary can show a smaller number than the Active Prayer Requests list. The card counts only the open requests whose End Date has not passed. The list also shows open requests whose End Date has passed, so that you can find them and set their status.

## Urgent requests

An urgent request shows first on the Prayer List and in the bulletin, and its email subject starts with Urgent. It is listed under **Urgent Prayer Requests** until its status is Answered, Archived or Closed. An open urgent request also puts the person it is for (or the person who asked, for a general request) on the Pastoral Care Watch List (see the [People manual](../people/README.md)).

## Who hears of a new request

When someone adds a prayer request, Churchit sends an email and a desk notification:

- A request that is not Private goes to the Church Pastoral Care and Church Manager users of its church, and to the prayer team when it is approved for the list.

- A request from a guest goes to the prayer team only after you approve it. The prayer team then gets one email about it.

- A Private request goes only to Church Pastoral Care and Church Managers, and the email does not show what the request says.

Churchit sends the emails only when your site has an outgoing email account. Without one, people get only the desk notification. To change who gets these emails or what they say, a System Manager opens [Notification](../communications/notifications.md) and edits **New Prayer Request for the Prayer Team**, **Approved Prayer Request for the Prayer Team** or **New Private Prayer Request**.

## The prayer team

To add someone to the prayer team, open their user and give it the **Church Prayer Team** role. A member of the prayer team sees the Prayer Team and Whole Church requests on the Prayer List in the member portal, and can pray for them. The prayer team never sees the Private requests of other people. A staff user with this role also sees these requests in the desk.

## The Prayer List in the member portal

Members read the requests that they may see on the **Prayer List** page of the member portal. Urgent requests are at the top. The home page of the member portal shows two of them under **Remember in prayer**.

- **I prayed**: a member taps it after praying for a request. The button then shows **You prayed** for the rest of the day. On the request's own page, the member can add a short note with the prayer.

- **Comments**: a member can write a comment on a request that they can read. Everyone who can read the request sees the comment at once. A comment cannot hold a link or an email address.

The member who made a request can change it or delete it on My Prayer Requests. After someone has prayed for it, it can no longer be deleted: the member can make it Private to take it off the list. When God answers it, the member clicks **Mark answered**: the status becomes Answered and the request leaves the prayer list. **Not answered yet** sets it back to Requested. Members cannot set any other status, the approval or the End Date.

## The prayed count

Each request shows how many times people prayed for it, in the **Prayed** field and on the Prayer List. Each tap on I prayed adds one, and so does each Prayer record that names the request. A Prayer that lists the same request twice counts once. If you delete a Prayer, or move it to another request, the count changes. The count is of prayers, not of people: Anna praying on Monday and on Tuesday adds two.

## Print a prayer list

The Active Prayer List report shows the open requests with their text and who may see them, urgent first. It leaves out requests whose End Date has passed. Without a filter, it shows the Whole Church and Prayer Team requests. To see the Private requests, choose Private in the **Shared With** filter. Click **Print** to give a copy to the prayer team.

The Active Prayer List does not check Approved for List. Approve or leave out the requests in Awaiting Approval before you hand out a printed list.

To print one request, open it, click **Print** and choose the **Prayer List** print format.

## Prayer requests in the bulletin

A new Bulletin fills its prayer requests with the open, approved Whole Church requests of its church, urgent first. A bulletin refuses a request that is not Whole Church or not approved. The printed bulletin shows only the title and the name of the person each request is for, never the request text.

## Reports

- **Urgent Prayer Requests**: the open urgent requests, also the ones past their End Date.
- **Ending This Week**: the open requests whose End Date is in the next 7 days.
- **Recently Created**: every request made since a date, whatever its status or visibility.
- **Recently Answered**: the requests answered since a date, the latest first.

## AI suggestions on new requests

When AI is turned on (see the [Foundations manual](../foundations/README.md)) and a Church Manager has turned on suggestions on new requests, Churchit asks an AI model about each new request that is not Private.

Church Pastoral Care, Church Manager and System Manager users see the result in the **AI Suggestion** part at the top of the request: a suggested type, whether it seems urgent, flags such as Possible risk of harm or Health details, and a wording without names, health or contact details. In the **AI Suggestion** menu, **Use Type** and **Use Urgency** fill in the form without saving it, and **Copy Wording** copies the wording. Nothing changes until you save.

When the AI sees a possible risk of harm, Churchit at once assigns the suggestion to the Church Pastoral Care users of the church, with a To Do that says "Read this prayer request now." The prayer team, other staff and the person who asked never see the suggestions or that assignment.

A request gets no suggestion when the person who made it, or its church, keeps out of AI, or when the church has no reviewer in AI Settings (see the [Foundations manual](../foundations/README.md)).

The AI never replies to a request, never approves it and never changes its status or visibility. It can miss a risk. Read every request yourself.
