---
title: Connection Cards
emoji: 🙋
sidebar_position: 16
---
A Connection Card is the welcome card that a guest fills in on their phone, at `/connection-card` on your website. They give their name, email and phone, say whether they are new, tick what they would like to do next, and add the people who came with them. Churchit then adds them to People and starts their follow-up, so no guest is forgotten.

<picture>
  <source srcset="../../churchit/public/manual/people/connection-cards-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/people/connection-cards-light.webp" alt="A processed Connection Card: the guest's name, email and phone, and the Person it made">
</picture>

:::note[Example]
On Sunday, the Lees scan the QR code in the bulletin and fill in a card: Daniel and Grace Lee, with their son Sam, age 7, and a tick on "Join a group". Churchit adds the three as Visitors in one Lee family, and starts a follow-up card on the Welcome workflow and on the Groups workflow. On Monday, the welcome volunteer sees the card on her board and calls them.
:::

## What happens to a card

After a guest sends a card, Churchit looks for them in People:

- If one person has the same email or phone and the same first and last name, the card is linked to that person. Churchit doesn't change that person's details or add the people who came with them.

- If not, Churchit adds the guest as a new person with the Membership Visitor and the Source Connection Card, with **How They Heard** from the card. Close matches go to Possible Duplicates for you to check.

- Then each follow-up workflow that starts on a Connection Card opens a follow-up card for the person (see [Follow-up](follow-up.md)).

The list shows each card's status: **New** until Churchit finds or adds the person, **Processed**, or **Spam**. On a processed card, **Person** opens the person it was linked to or added, and Connections shows the follow-up cards it started. Church Manager and Church People Editor users can also enter a paper card in the desk, and Churchit handles it the same way.

A card that another app sent can also be **Withdrawn**. That card is empty, because the person withdrew their request or their personal data was removed.

## What guests can tick

The boxes under **I Would Like To** come from the Connection Card Interest list. At first these are Join a group, Serve on a team, Learn about salvation, Learn about baptism, Learn about membership and Talk with a pastor. You can rename or delete them, or add your own. To start a workflow when a guest ticks one, add a Connection Card trigger with that interest to the workflow.

The **Stay in Touch** boxes, **Email Me Church News and Events** and **Text Me Church News and Events**, record the guest's yes to Church News (see [Consent](../communications/consent.md) in the Communications manual).

## Who came with the guest

In **Who Is With You?** a guest can add the people who came with them: name, relationship and birth date. When Churchit adds the guest as a new Visitor, it makes a family with the guest as the Primary Contact, and adds each of these people to it as a Visitor.

Anyone without a last name gets the guest's last name, and a Wife or Husband becomes the guest's spouse. A birth date becomes a Birth life event, so the family can set each household role.

## Print a QR code for the form

Open the Connection Card web form and click **QR Code**. If you have more than one church, choose the one the cards are for. Click **Download** to save the code for your bulletin or welcome card. Every published web form has this button, so you can do the same for the prayer request form.

## Spam and busy Sundays

The form has a box that people never see but robots fill in. If that box is filled in, the card gets the status Spam and nobody is added. If a real guest's card was marked Spam, add the person yourself.

Each internet address can send the form at most 10 times a minute. Guests on the church Wi-Fi share one address, so on a busy Sunday someone may see "too many requests". They can send the card again a minute later.

## Paper connection cards

For a paper card, add a photo of it and type the card from the photo:

1. Open **Card Photos** (in the Visitors & Follow-up folder) and click **Add**. You need the Church People Editor or Church Manager role.
2. Attach one clear photo of one card, taken from above, and save. The photo is a private file.
3. Click **Copy by Hand**. A new Connection Card opens with the photo at the top. Type what the card shows and save. The photo then shows Imported, and the follow-up starts as for any card.

When AI is turned on (see the [Foundations manual](../foundations/README.md)) and the site has Flow, AI reads the photo into a draft instead. The status goes from **Waiting** to **Reading** to **Ready to Check**. Compare each value of the draft with the photo, because AI can misread handwriting, then click **Create Connection Card**, correct the card and save it.

AI never ticks Email Me or Text Me, and never adds a person by itself. If AI can't read a photo, the status is **Failed**, and you can click **Actions**, then **Read Again**. Cards hold children's names, so AI reads a photo only with a model that keeps no copy of your data. When AI is off, a new photo is **Ready to Copy**.

When you're done, delete any photo you didn't use. Deleting a Connection Card deletes its photo too.

## Cards from young people

Churchit takes a Connection Card from someone of any age. If the person is under the **Adult Age** in **People Settings** (18 at first), the card shows a notice, and its follow-up card starts with one too. It's a good idea to talk with a parent or guardian first.

The notice comes from the **Under the Adult Age** box on the card. Churchit ticks it when your records show that the person is younger: by their birth date or, without one, by the Life Stage Child. It also ticks it when another app, such as EvangelizeIT, sends someone who said they're younger. When you enter a paper card from a young person, tick the box before you save, so the follow-up card gets the notice too.

The web form never makes a guest give their age. A younger guest can tick the small gray **Under 18?** box, which shows your own Adult Age, and everyone else counts as an adult.

## Cards from other apps

Another app can send your church Connection Cards too. **From App** says which app sent the card, and **Language** is the language in which the person answered. The follow-up card names the language too, so whoever contacts the person knows it.

Sometimes no follow-up starts for such a card, for example because the person already has an open follow-up card. The Church Managers and Church People Editors of that church then get a notice that asks them to read the card and contact the person.

EvangelizeIT is a companion app that helps members share the gospel with their friends. When it's connected to Churchit, it hands each friend who asks for contact to your church as a Connection Card, by default after the member who knows them has made the first contact. **How Did You Hear About Us?** starts with "EvangelizeIT:" and names the page the friend answered on. **Reply ID** ties the card to the reply in EvangelizeIT, so one reply never makes two cards.

A reply says one or more of these: I trusted Christ, I have a question, Please pray for me, Please visit me. If you have a Connection Card Interest with the same name, the card gets that interest, so a workflow can start on it. The ones without a match, and the friend's address, go in **Anything Else?**.

The **Consent** section shows how the friend agreed to be contacted. **How They Agreed** is Web Form if they agreed on the page, or Verbal if they told a member. **Agreed On** is when they agreed, and **Wording** is the text they saw. If they also asked for church news, Churchit records their yes to Church News with the same details. Nobody can change these after the card is saved.

Some of these cards have no last name. Churchit never links a card like that to someone in People. It adds a new Visitor instead, and the follow-up card asks you to get the last name.

If a person withdraws their request in the other app, Churchit takes back only what the card gave: the yes to Church News by email, by text, or both. The person's other consents stay as they are. Churchit also empties the card, and closes and empties the follow-up cards that it started. The comments, files, emails and to-dos on these cards are deleted too.

The person stays in People, because your church may also know them in another way. The Church Managers and Church People Editors get a notice. If your church knows the person only because of this request, [remove their personal data](person.md#remove-the-personal-data-of-a-person) too.

If the app is on another website, **From Connected Site** shows which one sent the card. See [Connected Sites](connected-sites.md).
