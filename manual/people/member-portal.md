---
title: Member Portal
emoji: 🏠
sidebar_position: 4
---
The member portal is where members see and correct their own records (see [Member Portal](../website/member-portal.md) in the Website manual for a tour of all its pages). This section explains the parts that staff manage: logins, households and the member directory.

## Portal accounts

Members need a login to use the member portal. There are two ways to get one:

- **Invite**: staff click **Actions**, then **Invite to Portal**, on the Person (see [Logins](logins.md)).

- **First sign-in**: when your church lets people sign up on the website, or a System Manager adds a Website User, Churchit connects the new login to a Person at its first sign-in. It looks in the login's church for one living person with the same primary email (not a Shared From row) and no login.

- A child with an active [Pickup Restriction](family.md#pickup-restrictions) gets no login either way. Someone who signs in with the child's email gets a Visitor of their own, and you can't merge a Visitor who has a **Portal User** into the child until the restriction ends.

If there's no match, Churchit adds the person as a Visitor with the Source Portal, who shares nothing in the directory. If several people match, it connects nobody and lists them under Possible Duplicates, where you can merge them, or you can set the **Portal User** on the right person. Staff logins are never connected this way.

## My Household

Members see their household on the **My Household** page of the member portal: the Family photo and name, the mailing address and the living members with their Household Role, and the age of each Child.

- Members click **Edit** beside their own name to change their details. An Adult can also edit each Child under the Adult Age.

- An Adult named in an active [Pickup Restriction](family.md#pickup-restrictions) for a child can't edit that child or add another one.

- An Adult can click **Change photo** to put a new photo on the family. The photo is public, so other members see it in the directory.

- An Adult can click **Add a child** (younger than the Adult Age), and type the first name, last name, birthday and gender. The child joins the household as a Visitor with the Source Portal, the role Child and the relationship Son or Daughter. If the child may already be in Churchit, a Possible Duplicate opens for staff to check.

- Members can't add another adult or remove anyone, and the page tells them to contact the church office.

## My Details

On **My Details**, members can change their name, gender, birthday, allergies, emails and phone numbers (including which ones are primary), marital status, anniversary and photo. The birthday goes into the Birth life event, so Birth Date and Age follow, and the anniversary goes into the Wedding life event. Members can't change their addresses there, so they need to tell the church office.

- **Hide me from the member directory** leaves them out of the member directory, the printed Church Directory and the bulletin's birthdays and anniversaries.

- They also choose whether the directory shows their email, phone, address and birthday.

- **Leave me out of the church's AI features** keeps them away from Churchit's AI features. This part says whether the church uses AI now, so a member can choose before AI is turned on. A parent can tick it for a child. Only the person, a parent of a child, or a System Manager can clear it again.

Under **Household Addresses**, **My Details** also shows the addresses of the member's Family. That way, a member with no address of their own sees that the church already has their household's address, and that mail goes there.

## Send Details Link

To let a person correct their details without a login, open the Person and click **Actions**, then **Send Details Link**. Churchit emails a link to an **Update Your Details** page, where the person can change their name, gender, birthday, allergies, emails, phones, marital status, anniversary and directory choices. They can't change addresses.

The link works once, for 7 days. To send a new one, click Send Details Link again. You see this action only if you can change the person and they have a primary email, and the site must have an outgoing email account. The person's timeline shows when you sent it.

You can't send one for a child with an active [Pickup Restriction](family.md#pickup-restrictions), and a link you sent earlier stops working. Anyone who has the link can open it, and that could be the restricted person. Change the child's details in the desk instead.

:::note[Example]
Before printing the new directory, the office sends a details link to every family without a login. Each family checks its phone numbers and birthdays and clicks Save, so the office doesn't have to retype anything.
:::

## Member directory

The **Directory** page of the member portal lists the people of the member's church, so members can find each other. To turn it on, tick **Member Directory** in **People Settings**.

- It lists people whose Status is Active and whose Membership is filled in and is not Visitor or Contact, such as Members and Regular Attenders. People who have died and people who hide from the directory are left out.

- The same people can open it, even if they hide themselves from it. Anyone else sees a note to contact the church office.

- Each family is one entry, with its photo and names. The primary email, primary phone, mailing address and birthday (day and month only) show only if the person chose to share them.

- If someone shares their email, phone or address but has none of their own, the family's shows instead, from the Family's **Household Phone and Email** and **Home Address**.

- **Save contact** adds an entry to the phone's contacts, with only what the entry shows.

- Only public photos show, so when you attach a photo in the desk, clear **Private** if members may see it.
