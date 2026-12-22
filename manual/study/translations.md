---
title: Translations
emoji: 🈚
sidebar_position: 2
---
A Bible Translation holds the whole text of one translation of the Bible, such as the KJV. Every Bible reference in the app is read in a translation, whether it's in the Bible reader, on bulletins, on Scripture slides or in Bible Memory. Church Managers can add and change translations.

<picture>
  <source srcset="../../churchit/public/manual/study/translations-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="../../churchit/public/manual/study/translations-light.webp" alt="The Bible Translation list, with each translation's status, language and text source">
</picture>

A new site has no translations. The setup wizard asks which ones your church reads: search the Free Use Bible API's list by name or language, tick each translation you want, and choose one as your church's default. Churchit adds only the ones you tick.

- The default translation downloads its text during setup.

- Every other translation downloads its text the first time someone opens it, so that first time can take a little longer.

- Translations that aren't free, such as the NIV or the ESV, aren't in the list. To use one, import your church's licensed copy (see below).

We recommend the King James Version (KJV). The KJV and the Berean Standard Bible (BSB) are at the top of the list, and the KJV is already ticked if you set up Churchit in English.

The King James Version (KJV) is ready at once. Its text comes with Churchit, so your site doesn't store a copy. If you click **Download Again** on it, Churchit gets the newest text and keeps that copy on your site.

Until a translation is ready, the Bible reader shows a message instead of the text.

You can read a translation once its **Status** is **Ready**, and it then has a **Read** button that opens it in the reader. A translation that's still Downloading, or whose download Failed, isn't offered to readers. If a translation can't open, the reader shows another one with a short notice.

## Add a free translation

1. Open **Bible Translations** and click **Add Bible Translation**.

2. Choose **Free Use Bible API** as the **Text Source**.

3. In **Free Use Bible API ID**, search by name, language or ID, and pick the translation. Churchit fills in the **Abbreviation**, the name and the language if they're empty. The abbreviation shows everywhere in the app, so you can change it to a short name your church knows, such as WEB.

4. Save. The text downloads by itself within a minute or two, and the Status changes from Downloading to Ready. Churchit also fills in the translation's language and website if they're empty.

If the download fails, check the id and click **Download Again**. If a free translation has no text yet, click **Download** to get it now.

## Import a translation that your church has a license for

If a translation is under copyright, such as the NIV, ESV or NLT, your church must have a license to use it.

1. Prepare a CSV file with the columns book, chapter, verse and text, one verse to a row.
2. Add a Bible Translation, choose **User Import** as the Text Source and attach the file as a **private** file. Churchit refuses a public file and a file with no verses.
3. Save.

Only people who are signed in can see an imported translation, never website visitors. On a public page, such as a published sermon, a passage in an imported translation shows only its reference.

:::note[Example]
Your church has a license for the ESV. You import it from a CSV file and set it as the Default Bible Translation. Members read the ESV in the member portal and on the bulletin. A visitor who opens your website's Bible reader sees a free translation instead.
:::