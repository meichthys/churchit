---
title: Website
emoji: 🌎
sidebar_position: 1
---
Your website starts with these pages: Home, Beliefs, Sermons, Missions, Ministries, Find a Group, Calendar, About Us, Contact Us and Give. Most of them list your records, and a record shows on the website only when you tick **Publish** on it:

- **Beliefs**: the published [Beliefs](../foundations/beliefs.md).
- **Sermons**: the published sermons, the newest first (see the [Study manual](../study/README.md)).
- **Missions**: the published missionaries who aren't Inactive or Sensitive (see the [Missions manual](../missions/README.md)).
- **Ministries**: the published ministries whose status is Active.
- **Calendar**: the published events (see [Calendar](calendar.md)).

<picture>
  <source srcset="../../churchit/public/manual/website/website-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/website/website-light.webp" alt="The Web Page list, with each page's status and route">
</picture>

:::note[Example]
A visitor tells you that the youth ministry is missing from your website. You open the Ministry and find that Publish isn't ticked. Tick it and save, and the youth ministry shows on the Ministries page and the home page at once.
:::

There are other pages too. **Announcements** (/announcements) shows the announcements of the newest published bulletins that share them. **Bulletins** (/bulletins) is for signed-in members. **Watch Live** (/live) shows your live stream. **Locations** lists your churches when you have more than one. The **Connection Card**, the prayer request form for visitors and other forms are Web Forms.

## Change a page

Each page that Churchit ships (Home, Beliefs, Sermons, Missions and Ministries) is a Web Page record that you can edit. Upgrading Churchit keeps your wording and only repairs the part of a page that reads your records.

Open the page under **Web Pages**. The home page is made of blocks (see [The home page](website.md#the-home-page)). On the other pages, the content is in **Main Section (HTML)**, a template that reads your published records, so the page stays up to date by itself. If you'd rather write a page by hand, change **Content Type** to Rich Text or Markdown. Styles for one page go in the **Custom CSS** tab, while the look of the whole site is the Website Theme.

To make a new page, click **Add Web Page**, write it and tick **Published**. Publishing a page adds it to the end of the website menu, and un-publishing or deleting a page removes its links from the menu and the footer. A message confirms each change. Only publishing adds a menu item, so editing a page that's already published doesn't add it again.

## The home page

The home page welcomes visitors and shows what's happening now. It's built from blocks, one after the other:

- **Church Welcome**: the name of the church, its Mission Statement, the photo and verse of the [Church](../foundations/churches.md), when it meets, and a stream that is live now.
- **Church Events**: the next published events, with **Register** when an event takes sign-ups.
- **Church Sermons**: the newest sermons and the podcast.
- **Church Announcements**: the announcements of the newest shared bulletin.
- **Church Ministries**: the active published ministries.
- **Church Next Steps**: links such as Find a Group and Give.
- **Church Visit**: the address, phone and email of the church.

A block with nothing to show stays out of sight.

**When the church meets.** The welcome lists each published event that repeats, for example "Weekly on Sunday at 10:00 AM". To show your Sunday service there, make it a repeating event on the calendar (see [Recurring Events](../ministries/recurring-events.md)). If there isn't one, the welcome names the next event.

**Change the home page.** Open the **home** Web Page. Each row in the content table is one block: drag a row to move it, tick **Hide Block** to hide it, or click **Edit Values** to give it another title or show more items. You can also add Frappe's own blocks, such as a text section with an image. The same blocks work on any Web Page whose Content Type is Page Builder. If you want the earlier home page back, set the Content Type to HTML.

## Colors and look

The website and the member portal share one look, set like a printed bulletin: serif titles, a double line under each page title and fine lines between entries. The colors come from the **Website Theme**. To pick one, open **Website Settings** and, in the Theme section, click a theme in the picker under **Website Theme**, then save. Each card shows the light and the dark page of its theme. To try a theme before you save, click **Preview** on its card, and your home page opens in that theme. Only you see the preview.

Churchit ships six themes: **Churchit** (warm paper with a deep red, the default), **Harbor** (navy), **Meadow** (green), **Indigo**, **Vesper** (plum) and **Slate** (gray with a teal). **Standard** is the plain white and gray of Frappe. The member portal takes the same colors, so members see one church in both places.

**Your own colors.** Open a theme in **Website Theme**, click **Duplicate** in its menu, give the copy a name and change three colors: **Background Color** is the paper, **Text Color** the ink and **Primary Color** the accent, which marks today's date and a few other things. Whatever colors you pick, the page stays light with dark text, and the accent stays easy to read in light and dark mode. Then pick your theme in Website Settings.

## Live updates

An open page updates by itself a few seconds after staff publish or change something it shows: an event on the home page, the Calendar and the Register page, a sermon on the home page and the Sermons page, announcements, and the number of ministries and missionaries on the home page. New rows show with a short highlight, and visitors don't need to reload the page.

## Which fields the public can see

In the desk, a small badge beside a field label tells you that the field appears outside the desk. An outgoing-link badge means anyone can see it, and a people badge means only signed-in members can. Point at the badge to see which pages show the field, and click it to open one. On a phone, tap the badge. A page that is off marks no field. While the public website is off, a page that sends visitors to the login page counts as members only, so the outgoing-link badge stays only where anyone can still see the field, for example in the podcast feed.

Most boxes that you tick, such as **Publish**, only decide what a page shows, so they have no badge. A box has one when a page shows whether it's ticked, such as **All Day** on an Event.

:::note[Example]
On a Missionary form, the badge beside Photo says that the Missions page shows it to anyone. So before you add a photo of a missionary in a closed country, you know that the public would see it.
:::