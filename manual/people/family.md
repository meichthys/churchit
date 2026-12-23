---
title: Family
emoji: 👨‍👩‍👧‍👦
sidebar_position: 3
---
A Family is one household: the people who live together, such as parents and their children. The family holds the household's address, its photo, the role of each person in it, and who may collect its children after check-in. A person can be in only one household.

<picture>
  <source srcset="../../churchit/public/manual/people/family-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/people/family-light.webp" alt="A Family: its name and primary contact, and the Family Members table with each household role">
</picture>

:::note[Example]
The Smith family has John (the primary contact), his wife Mary, their two children, and John's mother Ruth, who lives with them. John and Mary are Adults, the children are Children, and Ruth is an Other Adult, because she lives there but isn't a parent. Mary's sister Anne may collect the children on Sundays, so she is an Authorized Pickup.
:::

```mermaid
flowchart TD
    F["Family: Smith - John"] --> J["John: Adult, primary contact"]
    F --> M["Mary: Adult"]
    F --> K["The two children: Child"]
    F --> R["Ruth: Other Adult"]
    J -. "always collect" .-> K
    M -. "always collect" .-> K
    A["Anne, Mary's sister: Authorized Pickup"] -. "may collect" .-> K
```

## Add a family

1. Open **Families** and click **Add Family**.
2. Add the people in **Family Members**, with each one's **Relationship to Primary Contact**, such as Wife or Son. You can also pick the Family on each Person form.
3. Set the **Primary Contact**, the person the family is named after, such as Smith - John.
4. Add the **Home Address**, and tick **Mailing** on the address that gets mail. Shared phone numbers and emails go in **Household Phone and Email**.
5. Save.

**Good to know**

- To move a person from another household, remove them from that family first, or change Family on their Person form.

- The primary contact has no relationship, because every other member's relationship is to them. Their spouse is labelled Husband or Wife from the Spouse field of the Person. You can't give the spouse another relationship, and nobody else can be Husband or Wife. If you try, saving puts the label back and tells you why. To change it, clear **Spouse** on the Person form. If a member's spouse has no relationship, they get one based on the member, such as Daughter-in-law for a son's wife.

- When you change the Primary Contact, the family is renamed and everyone's relationship is updated to show how they're related to the new primary contact. If a Brother-in-law or Sister-in-law becomes the primary contact, Churchit takes them as the brother or sister of the old primary contact's spouse, so check those labels. If Churchit can't work out a relationship, it clears it, and a message names the members to set by hand.

- Each member's Person form shows what the other members are to them, such as Father for the son of the primary contact (see [Relationships to other households](person.md#relationships-to-other-households)).

- If you have more than one church, a family belongs to the church of its Primary Contact.

## Household roles

Each member of a family has a **Household Role**:

- **Adult**: a responsible adult of the household, such as a parent. Adults may edit the household in the member portal and always collect its children.

- **Other Adult**: an adult who lives there but has no authority over the children, such as a grandparent, a grown son or a lodger.

- **Child**: a dependent.

When you save a family with a Primary Contact, Churchit fills in each blank role:
- The primary contact and their spouse are Adults.
- A son, daughter, stepchild or grandchild under the Adult Age is a Child.
- Any other member at or above the Adult Age is an Other Adult.

If Churchit can't tell, for example for a nephew under 18 or a member with no birth date, it leaves the role blank for you to set by hand. It never changes a role that someone set. If you link a spouse after the family has a Primary Contact, check the spouse's role. Churchit may have set Other Adult, in which case set Adult by hand. The role also sets the person's Life Stage.

A letter or mailing label can address a family by its Adults, for example "John & Jane Smith", or "John Smith & Jane Doe" when their last names differ. A nickname replaces the first name, people who have died are left out, and a family with no Adult is addressed by its family name. If the primary contact leaves, the family has no primary contact until you set a new one. In a print format, write {{ salutation(doc.family) }}.

## Merge two families

When one household has two Family records, open the one you don't want to keep, click **...**, then **Merge Into...**, choose the family to keep and click **Merge**. The members, emails, phones, addresses and Authorized Pickups move to the family you keep, without repeats. That family keeps its name and Primary Contact.

If the family you keep has no Primary Contact, it takes the one from the removed family. Each Household Role stays the same. A member who came from a family with another primary contact loses their relationship, so set it again. Only users who can delete families can merge them, and you can't undo a merge.

## Authorized Pickups

The Adults of a household may always collect its children after check-in. To let another person collect them, such as a grandparent, an aunt or a neighbor, open the family and click **+** next to **Authorized Pickup** in Connections (or open **Authorized Pickups** in the Care folder). Set the **Person**, the **Relationship** and any **Notes**, such as "Sundays only". The person must have a Person record. An Other Adult of the household can be one.

Adults can already collect the children, so you can add only an Other Adult or someone outside the household, once for each family. Deleting a family deletes its Authorized Pickups. Verify Pickup at the Check-In Station shows these people with their photos (see the [Ministries manual](../ministries/README.md)). Only Church Manager and Church People Editor users of the family's church can open Authorized Pickups. Don't write custody details in the notes. Use a Pickup Restriction instead.

## Pickup Restrictions

A Pickup Restriction names someone who may not collect a child, for example because of a court order. It applies even to an Adult of the child's household.

1. Pick the **Child**.
2. Pick the **Restricted Person**, or type their name in **Restricted Name** when they have no Person record.
3. In **What the Volunteer Sees**, write what the check-in volunteer must know, such as how to recognize the person and whom to call.
4. Set **Valid Until** to the last day, or leave it empty.
5. Write the **Reason** and attach the **Court Order** as a private file.

Only Church Manager and Church People Editor users can open a Pickup Restriction. At Verify Pickup, the station shows the restricted person, the child, What the Volunteer Sees and the last day, but never the reason or the court order. It refuses to release the child to that person. Only a Church Manager can override this, with a reason that Churchit records. When the parents are paged, the restricted person doesn't get the page. The list shows **Active** or **Ended** for each restriction.

While the restriction is active, the restricted person can't open or change the child's details in the member portal, make a check-in pass for the child, or add a child to that household. If they're in the same family, they still see the child's name and age on **My Household**.

Churchit can block only a **Restricted Person**. When you type a name and exactly one person in the child's household has it, Churchit links that person when you save. Any other typed name only warns the volunteer. A staff or check-in role still lets them open the child's record, so check their roles too.

If Churchit links the wrong person, because someone else has the same name, clear **Restricted Person** and type more than the name, such as "John Smith, the father".

While any restriction on a child is active, the [self check-in kiosk](../ministries/event-check-ins.md#self-check-in-kiosk) doesn't find anyone in the household by phone number. Tell the parent who brings the child to use the Check-In Station, or a pass from the member portal.

While any restriction on a child is active, even one with a typed name, Churchit sends no [details link](member-portal.md#send-details-link) for the child, and links sent earlier stop working.

The child gets no new login either: you can't invite the child to the portal, and a login with the same email isn't linked to the child at sign-in. A login the child already has keeps working, so clear **Portal User** on the child if the restricted person could use it.

Messages for the child don't go to the child's own email or phone while any restriction on the child is active. Sign-up confirmations, serving requests, receipts and Church Emails go to the Adults of the household instead, but never to the restricted person, or to an email or phone number that person also uses. If no such Adult is left, no one gets them. A child who has reached the Adult Age in People Settings still gets their own messages.

So check that the household lists the right Adults, each with an email or phone of their own. A typed name keeps messages from an Adult only when it's exactly their name in Churchit, so pick the **Restricted Person** if they have a record.

When a restriction starts, links that the child got earlier stop working: the calendar link from the Serving page, and the links that answer serving requests. Churchit then asks the Adults again about each request without an answer, with a new link. The child can't make a new calendar link while a restriction is active.

:::note[Example]
A court order says that a child's father may not collect her. The office adds a Pickup Restriction with the father as Restricted Person and "Call Pastor Tom at once" in What the Volunteer Sees. If the father comes with the pickup tag, the station shows the warning in red and doesn't let the volunteer release the child.
:::