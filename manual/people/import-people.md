---
title: Import People
emoji: 📥
sidebar_position: 15
---
When your church moves to Churchit, you can bring your people with you from another church system or a spreadsheet. Churchit makes a Person for each row and a Family for each household, and keeps the ID each person had in the old system. That way, when you import a newer file from the same system, Churchit updates those people instead of adding them again. Church Managers and System Managers can import people.

Each import goes through Frappe's **Data Import** tool, in the Data folder of the People sidebar. It reads the file, shows you a preview, then adds the people in the background.

:::note[Example]
Your church used Planning Center. You export the people as a CSV file, make a Data Import with the type Planning Center Import, and upload the file. The preview asks you to map the Name Prefix "Mr." to Mr. After the import, 350 people and 140 families are in Churchit, and Possible Duplicates lists 4 pairs to check.
:::

## Import from Planning Center

1. In Planning Center People, open the gear menu and click **Import & Export CSV**, then **Start Export**. Download the CSV file from the email (open the ZIP file if needed).

2. In Churchit, open **Data Imports** in the Data folder and click **Add Data Import**. Set **Document Type** to **Planning Center Import**.

3. For the first import, keep **Import Type** as **Insert New Records**. For a later import, choose **Insert or Update Records**.

4. Save, upload the file without changing it, and click **Next**.

5. If Churchit doesn't know a value, map it to one of your church's values or skip its rows.

6. Click **Import**.

The Household Primary Contact becomes the family's Primary Contact. Anyone with Child set becomes a Child, and everyone else an Adult.

## Import from Rock RMS

Rock RMS can't export everyone at once, so you make a report once and export it each time.

1. In Rock, open **Tools**, then **Reports**, and add a report for the Person entity.

2. Add these fields, with each **Column Header** set to the name here: Id, Family Id (the Primary Family Id field), Family Name, Family Role (the Age Classification field), Title, First Name, Nick Name, Middle Name, Last Name, Suffix, Gender, Birthdate, Anniversary Date, Marital Status, Connection Status, Record Status, Inactive Reason, Is Deceased, Email, Mobile Phone, Home Phone, Work Phone, Home Address Street 1, Home Address Street 2, Home Address City, Home Address State, Home Address Postal Code and Home Address Country. Id, Family Id and First Name are required.

3. Run the report and click **Export to Excel**.

4. In Churchit, add a Data Import with **Document Type** **Rock RMS Import**, as for Planning Center.

5. Map any values Churchit doesn't know, such as the Connection Status Attendee to Regular Attender, and click **Import**.

Rock has no head of household, so Churchit makes the first Adult in each family the Primary Contact. You can change it on the Family.

## Import from Breeze

1. In Breeze, click the gear icon, then **Manage Account**, **View More** and **Export**. Choose **People** and download the spreadsheet.
2. Make sure the Birthdate column uses the format mm/dd/yyyy.
3. In Churchit, add a Data Import with **Document Type** **Breeze Import**, as for Planning Center, and upload the file without other changes.
4. Map each Status to a Membership, for example Attender to Regular Attender, and click **Import**.

The Head of Household becomes the Primary Contact, a Child stays a Child, and a Spouse or Adult becomes an Adult. For anyone else, Churchit goes by age: someone of adult age becomes an Other Adult. Set the remaining roles on the Family.

## Import from a spreadsheet

1. Add a Data Import with **Document Type** **People Import**, save, and click **Download Template**. The usual columns are already ticked, and you can tick more if you need them, such as Envelope Number or Medical Notes.

2. Put one person on each row, with a **Person ID**, and give everyone in a household the same **Household ID**. Set **Primary Contact** to Yes for one person in each household, and **Household Role** to Adult, Other Adult or Child.

3. If the people come from another system, type its name in **Imported From**.

4. Upload the file, check the preview and click **Import**.

## The preview and after the import

- A row that can't be imported stops the import, for example one with no first name, an address in a country Churchit doesn't know, or a state its country doesn't have. (States can be a code or a full name: IL and Illinois both become Illinois.) Correct the file, or click **Skip Row**. A value Churchit doesn't know also stops the import until you map it. A note, such as an invalid email that Churchit leaves out, doesn't stop it.

- If the same person is in a file twice, they're imported once, with a note.

- An update changes only the fields that have a value in the file. New emails, phones and addresses are added, and the old ones are kept. **Update Existing Records** updates only people who were imported before.

- Each imported person has the Source Import, and Imported From and Imported ID show where they came from.

- Churchit compares each new person with the people already there and adds Possible Duplicates for you to review. Merge any that are the same person.

When AI is turned on, **Suggest Mapping** at the top right of a Data Import matches the headings Churchit doesn't know to its fields. Only the headings go to the AI, never a row. Check each pair, click **Use This Mapping**, and save.

## Undo an import

You can remove the people and families that one import added, for example if the columns were wrong. Do it soon, before people add attendance or gifts to the new records. You need the right to delete people and families, which a Church Manager has.

1. Open the [People](person.md) list and filter on **Source** equals Import, **Imported From** equals the system, and **Created On** the day of the import. Make sure the list shows everyone (click 500 at the bottom).
2. Tick the box in the list header to select all, click **Actions**, then **Delete**, and confirm.
3. Do the same in the [Families](family.md) list.

Frappe won't delete a person who is named on a later record, such as someone who attended an event after the import, or a family that still has a person in it. It lists whatever it didn't delete.

If there are more than 10 records, they're deleted in the background and you get a message when it's done. The addresses of deleted families stay in the Address list, where a System Manager can delete them.

:::caution[Undoing an update import]
Undoing doesn't change people back if an update import changed them.
:::
