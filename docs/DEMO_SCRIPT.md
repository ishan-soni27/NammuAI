# Demo script: 10 minutes for Dana

**Audience:** Dana Okafor (VP Purchasing), skeptical and not technical. Her test (call, 00:11:00): "If I open it and it
doesn't make sense within about a minute, I go back to Excel."
**Goal:** she sees the Monday spreadsheet replaced:
- her two questions answered;
- one item's numbers she can check;
- telling the app what it doesn't know;
- next week's upload;
- the same screen on today's real date.
**Live link:** https://nammu-ai.vercel.app. The app opens on the day after BlueTide's latest count (ADR-037). The data
is BlueTide's count of **Sun Nov 15**, so the demo runs on **Monday, Nov 16, 2026**, the default view, then shows
today's real date with **See today** near the end.

Every number below was read from the live site's Nov 16 view on 2026-11-27, and that is now the view the app opens on.
The numbers don't change from day to day. They only change if someone edits something or uploads newer files. After a
newer upload, Nov 16 stays viewable for a year in **View as of** (ADR-035). It then opens read only, with an Edit
button behind a four-box warning.

## Before the demo (5 minutes early)
1. Open https://nammu-ai.vercel.app/api/v1/health. It should say `"status":"ok","db":"ok"`, `"as_of":"2026-11-16"`,
   `"calendar_today"` = today's date and `"snapshot_date":"2026-11-15"`. The first call can take a few seconds to wake
   up.
2. Open the site and type **Dana** when it asks who's using it. The header reads "Monday, November 16, 2026 · BlueTide
   count of Sun Nov 15 (yesterday)", with a small **See today** button next to it and no strip below.
3. Click **See today** and note that day's counts for the 6:00 step: the top line, the tiles (Out of stock, Too late,
   Overdue, Order this week, Order soon, Fine) and the strip's "N days after BlueTide's latest count". They change
   with the date, so this script doesn't list them. Then click **Back to latest count**.
4. Have BlueTide's stock and sales exports at hand (`data/raw/bluetide_inventory_on_hand.csv`,
   `bluetide_sales_lines.csv`) for the upload step.
5. Open the Monday screen with nothing expanded, and close other tabs.

## 0:00 to 1:00 · Monday: the two questions in one sentence
- **Say:** "This replaces your Monday spreadsheet. Read the top line."
- **She sees:**
  - the header: "Monday, November 16, 2026 · BlueTide count of Sun Nov 15 (yesterday)";
  - "3 items will run out before a new order can arrive. 1 order is overdue. 5 more need an order this week and 5
    should be ordered soon.";
  - the tiles: **3 Too late, 1 Overdue, 5 Order this week, 5 Order soon, 16 Fine, $108,799 inside the six-month
    line.**
- **Say:** "Red means it's too late, or the order date has passed. Yellow means order this week or soon. Green is fine.
  Nothing else." The Overdue one is lobster meat (LOB-MEAT): its order-by date was Fri Nov 13, so it's 3 days overdue,
  but an order today still lands before it runs out on Dec 11.
- Open "What this doesn't count" under the tiles: **420 cases on hold, 20 damaged, 78 expired, 59 of old ZZ stock and
  1,500 cases on late POs with no arrival date.** "These are the numbers your reports count and this one doesn't."

## 1:00 to 3:00 · The 16/20 shrimp, as numbers
- **Say:** "Last December you ran out of 16/20 shrimp ten days before Christmas (your words on the call). It says it's
  about to happen again."
- In **Too late**, the card **White shrimp 16/20 ez peel 10X2 lb (SHR-1620)** reads **Can sell 480 cases · 80 cases on
  hold** above its bar. Click it. It opens to short labels:
  - Can sell now **480 cases**;
  - Runs out **Mon Dec 14 (in 4 weeks)**;
  - Order at least **0 cases (nothing more needed)**;
  - New order lands **Mon Feb 8**;
  - Short **382 cases until Mon Jan 25**;
  - On hold **80 cases, not counted**.
- Click **See why and all the numbers**. The **Why** table, top to bottom:
  - Can sell now: **480 cases** (HCS 140 · NB 260 · PVD 80);
  - Not counted: **80** on hold;
  - Promised to customers: **201 cases**, 7 open orders; the largest is **Seabright Markets, 120 on Mon Dec 14**;
  - On the way: PO-260443 line 1: **600 cases, Mon Jan 25** (BlueTide says Mon Dec 28; the real lead time says later);
  - Selling now: **53 cases a week**; season ahead **Dec 1.6×**;
  - Runs out **Mon Dec 14**; a new order placed today lands **Mon Feb 8**;
  - Short: **382 cases** from Dec 14 until Jan 25, when the stock on the way lands;
  - Order at least: **0 cases**: "A new order lands Mon Feb 8; what's already on order covers you from then. It can't
    close the shortage before Mon Jan 25."
- **If she asks "where's that from?":** click the row's label. It jumps to the table with the source rows: every lot,
  every promised order, the PO with BlueTide's date struck through.
- Point at the chart: stock hits zero on Dec 14, the pink band is out of stock (Christmas sits inside it), and it's
  back at about **594 cases on Jan 25**.

## 3:00 to 4:00 · One instruction, and telling it what it doesn't know
- Back on Monday, open **SHR-2125** (21/25 shrimp). It reads: *"Order at least 127 cases, unless PO-260394 (800 cases)
  is really coming. Ask the supplier for its date and set it here, and these numbers update."*
- Click **On the way** in the menu. PO-260394 is at the top, **Late: not counted** (BlueTide said Mon Oct 5).
- Click **Set real date** and enter **Dec 4, 2026**, as if Bien Xanh confirmed it on the phone. Open SHR-2125 again:
  - the instruction is gone;
  - it's still too late (it runs out Nov 24);
  - but it's **short 123 cases until Dec 4** instead of 562 until Feb 8;
  - order at least is now **0**.
- **Undo before moving on:** on On the way, click **Clear date** on that line.
- Optional: on SHR-1620, **Mark as handled** with Quantity **400**, Arrives **Dec 4**. "Too late" shows **2**, and
  the item moves to Handled (grey), not hidden. Then **Clear this note**.

## 4:00 to 4:45 · Suppliers: "BlueTide says 8 weeks, you say 12"
- Click **Suppliers**. Bien Xanh Export Co. (Vietnam): **BlueTide says 8 weeks; you say 12 weeks to arrive**, plus a
  2-week cushion. "This is the number from your email. Change it here and every item from that supplier is recalculated."
- Optional: **Activity** lists imports, downloads and changes: who, when, and before and after. The date you just
  set (and cleared) is there under Dana's name.

## 4:45 to 6:00 · What you're stuck with
- Back on Monday, right-hand list: **Atl salmon portion 6 oz skin-on (SAL-POR6)**, the Chilean salmon from Austral Frío.
  **1,350 cases, 1,050 of them at Harbor, $81,232 at cost, inside the six-month line.** "This is the stock you bought
  heavy over the summer."
- Top of the list, **Expired**: the 8 oz portions (SAL-POR8). 60 cases at Harbor expired on Oct 20, and its other 380
  cases at Harbor expire in March ($47,838 at cost for the item).
- Click **Harbor**: "2,095 cases of 14 items at Harbor now." Type a cases-per-pallet number for SAL-POR6 to show the
  cost appear. Say it's an example, because the real number is hers. With 60, it reads **18 pallets, $540 a month**.
  **Don't press Add to table** unless she wants to keep it.

## 6:00 to 7:00 · See today: where things stand on the real date
- **Say:** "You don't have to wait for Monday. It opens on your last upload, and one click shows where things stand
  today."
- Click **See today** in the header (the button shows today's date). What changes, and why:
  - **The estimate since the count.** BlueTide's count is still Sun Nov 15, so stock since then is estimated from
    expected sales and scheduled orders, and shown next to the count. The strip says so: "Showing today, {today}:
    {N} days after BlueTide's latest count. Stock since then is estimated."
  - **Overdue and out of stock.** Order-by dates that have passed since Nov 16 turn **Overdue**, and anything the
    estimate says has run out turns **Out of stock**. The counts change with the date: use the ones you noted before
    the demo (step 3).
  - **The stale-data warning** lives in the same strip. After a week it adds **Upload this week's files**, and after
    two weeks it turns red.
- Open **SHR-2125** under **Out of stock**:
  - "At the count (Sun Nov 15): 90 cases";
  - "Can sell now (estimated): 0 cases";
  - "Out of stock since about Tue Nov 24".
- **Say:** "If you skip a week, it doesn't go quiet. Things that have run out, or should have been ordered, turn red,
  and it asks for this week's files. After two weeks the strip turns red."
- Click **Back to latest count** in the strip. The header is back to Monday, Nov 16, with no strip, for the rest of
  the demo.

## 7:00 to 8:00 · Next Monday: the upload
- **Say:** "Next Monday you export BlueTide like always and drop the files here. Nothing changes until you've seen the
  check."
- Click **Data**, then **Load new BlueTide files**. Choose the stock file and the sales file (the others reuse last
  week's), then **Check these files**. She sees:
  - "Stock count in these files: Sun Nov 15 (N days ago) … Loaded, the numbers start from Mon Nov 16" (next week's
    files would say Mon Nov 23);
  - "Sales lines: 0 new, 0 changed, 15,750 the same, 0 older ones kept … 12.6 months of sales history";
  - a warning that it's the same night as the one loaded now, because these are this week's files.
- **Say:** "If BlueTide only exported the last few weeks of sales, the older history is kept, so the season pattern
  doesn't break."
- Click **Start over** (don't load in the demo; it would change nothing anyway).

## 8:00 to 9:00 · Data: everything it didn't count, and why
- On **Data**, point at **Second check on the data in use: all 6 passed**. "After cleaning, the data is checked
  again a different way. If something's wrong, the upload is stopped before it reaches Monday."
- Open **What we cleaned up and why**: "4,047 notes from the latest load".
- Pick four she'll recognise:
  - **Transfers recorded as sales**: 378 rows that moved stock between buildings, not sales;
  - **Samples as $0 orders**: 104;
  - **the cruise line one-off**: 2 rows, kept out of the selling rate;
  - **hold and damaged**: 8 rows, not counted.
- "Every number on Monday traces back to these rules. Each one has the file and line it came from."
- **Download data notes for Excel** if she wants the list.

## 9:00 to 10:00 · Close
- "One screen on Monday morning that tells us what we need to order and what we're stuck with." (Walt, call 00:04:40.)
  "Every number clicks through to why, and BlueTide stays your system: you upload, look, adjust, and order the way
  you do today."
- **Next:**
  - a "what if the QA hold clears" switch;
  - a daily BlueTide export, so the estimate between counts barely matters;
  - flagging stock projected to expire before it sells;
  - suggested stockout weeks for her to confirm;
  - rounding orders to supplier minimums once we have them.
  The full list is in the README.
- Ask: "What would make you open this instead of Excel next Monday?"

## If something goes wrong
- **A slow first load or "couldn't reach the server":** wait 10 seconds and refresh. The site wakes up on the first call.
- **A number looks different from this script:** check the header first. Is it on Monday, Nov 16, with no strip? If
  not, press **Back to latest count** (See today and View as of change the day for this tab only). Otherwise someone
  changed something (a handled note, a supplier setting, a PO date), or a newer upload moved the count. **Activity**
  shows who changed what; undo it on the item page or On the way.
- **"You can view from … to today" error:** the view date is outside the range. Use **Back to latest count**.
- **Buttons are greyed out and the strip says "Read only":** newer files were loaded, so the app opens on the newer
  count, and Nov 16 (picked in **View as of**) is now a past day. The numbers are the same. To demo the edits, press
  **Edit** and tick the four boxes (the strip turns red), or undo the newer load on **Data** if it was a mistake.
- **Someone loaded the wrong files:** **Data** → **Undo load #N** puts back the previous load's files.
- **Anything else:** each error shows a reference id. Note it and keep going on another page.
