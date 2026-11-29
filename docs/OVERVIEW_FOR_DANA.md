# Kestrel Bay ordering: a plain-English overview

*Written to be read aloud to Dana: about six minutes. The technical version is [`TECH_STACK.md`](TECH_STACK.md).*

## What it is
This is a website that replaces your Monday spreadsheet. Instead of pulling BlueTide's reports into Excel and going
line by line for half a day, you upload BlueTide's files once a week, and the app does the arithmetic for you.

It answers your two questions on one screen:
1. **What will run out before a new order can get here?**
2. **What are you stuck with?** That means stock that's expired, has stopped selling, is inside the six-month line,
   or is sitting at Harbor too long.

## What it counts, and what it doesn't
- It counts only stock you can actually sell. Stock on QA hold, damaged, expired or old ZZ stock is shown, but never
  counted as available.
- It counts only real customer demand. Transfers between buildings, samples, credits, cancelled orders and the one-off
  cruise order are left out.
- A late PO isn't counted as coming until you type in the real date the supplier gives you. If an item is only covered
  by a late PO, the app tells you so.
- When it isn't sure, it picks whatever makes running out less likely, and says so.

## Every number has a "why"
Click any item and you see the numbers behind it: what you can sell, what's promised to customers, what's on the way,
how fast it's selling, what the season does next, when it runs out, and how much to order. Each number links to the
lots, orders and POs it came from. There's no guesswork and no AI in the numbers. It's the same arithmetic you do in
your head, written down.

## BlueTide stays in charge
BlueTide is still where orders, receipts and shipments are entered. The app never records a transaction. It only
reads what BlueTide exports, and keeps the things BlueTide doesn't know:
- your real lead times and cushions for each supplier;
- a late PO's real arrival date;
- "I've handled this one", with a quantity and date if you've ordered;
- how many cases fit on a pallet, for the Harbor cost.

Every change you make is saved with your name and the time, and you can see them all on the Activity page.

## Your week with it
1. **Monday:** export BlueTide's files as usual and drop them on the Data page. The app checks them first and tells
   you what will change before anything is loaded. Any file you leave out reuses last week's copy.
2. **Look:** the Monday screen lists what to order, most urgent first, in red, yellow and green, and what you're stuck
   with, in dollars at cost.
3. **Adjust:** tell it anything BlueTide doesn't know.
4. **Order:** the way you do today, by phone and in BlueTide. Next Monday's upload brings the new PO in.

You can download any list for Excel.

## Which day you're looking at
- The app opens on the day after BlueTide's latest stock count, so the numbers match exactly what you uploaded.
- **See today**, at the top, shows where things stand on today's date. Stock since the count is our best estimate,
  shown next to the counted number. Anything that has run out, or whose order date has passed, turns red.
- If an upload is more than a week old, it asks for this week's files. After two weeks, the reminder turns red.
- You can look back at any day in the last year. If the wrong files ever get loaded, you can undo the last upload
  from the Data page.

## Cleaning up BlueTide's files
BlueTide's exports have known problems: item codes typed different ways, cases and pounds mixed together, two nights
of stock in one file, rows repeated, dates that can't be right. We found 32 kinds. The app fixes each one the same way
every week, and lists every fix on the Data page, with the file and line it came from. Your original files are never
changed. After cleaning, a second, independent check looks over the result, and a bad upload is stopped before it
loads.

## What it's built with
- The website you use is built with **React**, a widely used, free toolkit for websites. It works on a phone as well
  as a computer.
- The part that does the arithmetic is written in **Python**, a common, well-tested programming language.
- Your data is kept in a **Supabase** database, a standard hosted database, on servers in the eastern US.
- The website runs on **Vercel**, a hosting service that updates the site automatically when we make a change.
- The database password stays on the server. The website never sees it.
- Before any change goes live, about 370 automatic checks make sure the numbers still come out right, many of them
  on your real BlueTide files.
- It runs on free plans for now, so the first page of the day can take a few seconds to wake up.

## What it doesn't do yet
- There's no login yet. You type your name, and it goes on every change you make. Proper logins are the first thing
  to add before more people use it.
- It doesn't connect to BlueTide directly, because BlueTide has no known way for other software to connect to it.
  The weekly upload is the link.
- It doesn't plan fresh or day-boat orders, and Marco's features (pricing for a customer, routes) come later.

## What could come next
- A switch to show the plan if the QA hold clears.
- A flag for stock that's likely to expire before it sells.
- Suggested stockout weeks for you to confirm, so a stockout doesn't drag the selling rate down.
- Rounding orders to supplier minimums or container sizes, once we have them.
