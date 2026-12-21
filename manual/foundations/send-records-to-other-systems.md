---
title: Send records to other systems
emoji: 🔗
sidebar_position: 6
---
This part is for a System Manager. When someone adds or changes a record, Churchit can send it to another system, such as a mailing tool or a chat room, with no custom code.

**Never send care, medical, pickup or giving fields to another system.** The other system doesn't protect them the way Churchit does, and it doesn't follow your church and consent rules.

## Send a record with a Webhook

Open **Webhooks** and add one:

1. Set **DocType** to the record to send, such as Person or Connection Card, and **Doc Event** to when it goes, such as after_insert for a new record.

2. Set **Request URL** to the address that the other system gives you.

3. Tick **Enable Security** and type a **Webhook Secret**. Give the same secret to the other system, so it can check that each request came from your site.

4. Set **Request Structure** to JSON. In **JSON Request Body**, put only the fields that the other system needs, for example `{"first_name": "{{ doc.first_name }}"}`.

5. With more than one church, type `doc.church == "CHURCH-ID"` in **Condition**, with the ID of the church, so that only that church's records are sent.

If a request fails, you'll find it in the Webhook Request Log.

## Send an alert to a chat room

Frappe can send alerts to Slack, and Mattermost accepts the same alerts:

1. In the chat app, make an incoming webhook and copy its address.
2. Find **Slack Webhook URL** with the search bar, add one with a **Name**, and paste the address in **Webhook URL**.
3. Open [Notifications](../communications/notifications.md) and add one. Set **Channel** to Slack, choose the webhook in **Slack Channel**, and set **Document Type**, **Send Alert On** and **Message**.
4. With more than one church, type `doc.church == "CHURCH-ID"` in **Condition**.
