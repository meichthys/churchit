---
title: Online giving
emoji: 💳
sidebar_position: 3
---
Members and guests can give online on your website's Give page, with a card or PayPal. Each gift goes straight into the fund the giver chooses, and Churchit records it in a collection for you.

Online giving needs the **Payments** app, a separate free Frappe app that Churchit does not install. Until a System Manager installs it, online giving, sign-up payments and form payments are off, and Giving Settings shows a notice. The Churchit README explains how to install it on Frappe Cloud, with Docker or on your own server.

## Set it up

1. A System Manager installs the Payments app on the site.

2. A System Manager enters the account keys in **Stripe Settings** or **PayPal Settings**. Only a System Manager can see and change these keys.

3. Open **Giving Settings**. On the **Online Giving** tab, add the gateway in **Payment Gateways**, mark one row as the default, and tick **Enable Online Giving**.

4. On each [Fund](funds.md) that people can give to, tick **Allow giving to this fund**.

5. Check the **Currency** in Giving Settings. If it's empty, Churchit uses the site currency.

The Give link only shows in the website menu and footer while online giving is on.

Other settings on the Online Giving and Messages tabs:

- **Allow Anonymous (Guest) Giving**: this starts out on, so guests can give without a login. If you turn it off, guests must sign in first, and each gift is linked to a person.

- **Thank You Message**: what the giver sees after a gift. The giver also gets a receipt by email, from the Email Template **Donation Acknowledgment**.

**Choose a gateway.** Churchit works with Stripe and PayPal.

- Stripe can't ask for 3-D Secure, the check where the bank asks the card holder to confirm a payment, so a card that needs it is declined. Many cards in the UK and the EU need it, so churches there use PayPal.

- PayPal Settings holds one PayPal account for the whole site. With Stripe, each church can have its own account: add one Stripe Settings record for each account.

- The payment page shows the gateway's card fields inside a page of your site, so the card industry's rules (PCI DSS 4.0) for scripts on payment pages apply to your site. Ask your payment processor what it needs from you.

## How online gifts are recorded

When the gateway confirms a payment, Churchit checks what the gateway charged against the Online Donation:

- If they match, Churchit records the gift in a collection and sets the status to **Paid**.

- If they don't match, Churchit records nothing and sets the status to **Needs Review**. The church's Church Finance users get a desk alert with both amounts. Check the payment in the gateway before you do anything else.

- If the gateway says the payment didn't go through, the status is **Failed** and nothing is recorded.

- If the gateway charged a gift but it stays **Pending**, for example because the confirmation didn't arrive, the Church Finance users get an alert each day. One of them opens the gift and clicks **Record Charged Gift**, and Churchit checks the payment again and records the gift once.

:::tip[Find a gift from its payment]
To find a gift from its payment record, type the reference in the **Transaction Reference** filter of the Online Donations list.
:::

## Gifts from guests

When a guest gives without signing in, the gift has no person on it, so it isn't on a giving statement. To find these gifts, click **Gifts with No Person** on the workspace. Open the Online Donation, set **Person** and save. The donation row in the collection then names that person, and a comment on the collection says which gift changed. The next giving statement for that year includes the gift. Only Church Finance and Church Manager users can do this.

## Processing fees

Givers can add the processing fee to their gift so the church gets the full amount. To offer this, go to the gateway row of **Giving Settings**, tick **Offer Fee Cover** and type the card rate in **Fee Percent** and **Fixed Fee**, for example 2.9 and 0.30.

The Give page then offers **Cover the processing fee** with the amount. Churchit works out the fee itself, so the giver can't change it. The fee is part of the gift: the Online Donation shows it in **Covered Fee**, and the collection, the receipt and the statement show the full payment.

## Give links and QR codes

Open a Fund that takes online gifts and click **Give Link**. You'll see a QR code and the address of the Give page with that fund already chosen.

- **Download QR Code** gives the code as a picture for a bulletin, a poster or a giving card.
- **Copy Link** copies the address. To fill in an amount, add &amount=25 to the end.
- To make a tap-to-give tag, write the address on an NFC tag with a phone app.

:::note[Example]
For the building campaign, the treasurer opens the Building Fund, clicks Give Link and downloads the QR code. It's printed in the bulletin with "Scan to give to the new roof". Each scan opens the Give page with the Building Fund chosen.
:::

## Text-to-give

With text-to-give, someone texts a phone number and gets back a link to the Give page. Churchit doesn't receive texts, so your text provider sends this reply.

1. Get a separate phone number for giving from your text provider, such as Twilio. Don't use the number that sends your Church Emails, because the reply goes to every text that comes in.

2. Get the link: your site address followed by /give, for example https://yourchurch.org/give, or a fund's Give Link.

3. Set the number to reply with the link. In Twilio, add a TwiML Bin with this text and your link: `<Response><Message>Thank you for giving. Give here: https://yourchurch.org/give</Message></Response>`. Write each & in the link as `&amp;`. Then open the phone number in Twilio, choose this bin under **A message comes in**, and save.

4. Text the number from your own phone, and make sure the link comes back and opens the Give page.

Churchit doesn't log these texts. STOP replies work the same way as for all texts (see [Text replies and STOP](../communications/church-emails.md#text-replies-and-stop) in the Communications manual).

## Other ways to give

Write your bank transfer, standing order or mail details in **Other Ways to Give** on the Messages tab of **Giving Settings**. The Give page shows this text below the form. If online giving is off, the page shows only this text and a note that online giving isn't available. Enter these gifts in a collection as usual.

## Record a refund

Refund the gift at the payment processor first, because Churchit doesn't send money back.

- For a full refund in the same year as the gift, open the gift's collection and cancel it. Churchit takes the gift out of the fund and sets the Online Donation to **Refunded**. Don't amend that collection.

- For a partial refund, a refund in a later year, or a gift whose dates you've already exported to your accounting system, make a new collection with the date of the refund. Add a donation for the same person and fund with a negative amount, for example -20, and submit it. The statement for the year of the refund shows the lower total.

## Payments for sign-ups and forms

An event sign-up or form with a price takes online payment through the same gateways (see the [Ministries manual](../ministries/README.md) for prices). Each payment comes in as a submitted collection with one row for the event's or form's fund. The row has no person, so the payment isn't on a giving statement.

If the gateway charged a wrong amount, or charged a record that's already paid, Churchit records nothing and alerts the Church Finance users. Each day it also alerts them about payments that a gateway charged but that aren't recorded.

For a sign-up paid in cash or by check, open the sign-up and click **Actions**, then **Record Offline Payment**. Churchit doesn't make a collection for it, so put the money in the weekly collection.

When a paid sign-up is cancelled or declined, or loses its place, its **Payment Status** is **Refund Due** and Church Finance gets an alert. Refund it at the payment processor and either cancel its collection or add a negative donation. Then, on the sign-up, click **Actions**, then **Record Refund**. For a paid form, refund it at the payment processor, then open the Form Response and click **Record Refund**.

## With more than one church

Each gateway row in Giving Settings has a **Church**. If you name a church, that gateway serves only that church, so each church's gifts reach its own account. If you leave it blank, every church can use it. **Wording Per Church**, on the Messages tab, gives a church its own thank-you message, statement wording and Other Ways to Give. A Give Link names the fund's church, which must be published.
