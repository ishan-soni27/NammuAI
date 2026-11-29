# The weekly loop: between uploads, looking back, and future files

Moved from the README (2026-11-29). How the app behaves between Dana's Monday uploads (ADR-034, ADR-037), how past
days and undo work (ADR-035), and how the cleaning handles new files (ADR-036).

**Between uploads** the app keeps counting the days:
- the app opens on the day after the latest count, so its numbers are the upload's; the header names the count
  ("BlueTide count of Sun Nov 15 (yesterday)") and shows no stale-data warning (ADR-037);
- **See today** in the header ("See today (Sun Nov 29)") switches to Boston's calendar date. Its strip says how far
  that is from the count ("Showing today, Sun Nov 29: 14 days after BlueTide's latest count. Stock since then is
  estimated."), asks for this week's files once the count is more than a week old, and turns red after two weeks;
- in that view each card shows the count next to the estimate for today;
- an item that has run out by the estimate reads **Out of stock since about …**, and a missed order date reads
  **Overdue by N days**;
- a PO due since the last upload, or a date Dana set that has passed, isn't counted until an upload shows it;
- **Back to latest count** returns to the default view.

**Looking back, and taking an upload back** (ADR-035):
- **View as of** goes back a year, even after newer uploads, and forward to today. Each load keeps a compressed copy
  of its files (about 0.36 MB), and a past day is rebuilt from the load that was current then.
- A past day opens **read only**. Its yellow strip has an **Edit** button behind a warning with four boxes to tick.
- Loaded the wrong files? **Undo load #N** on the Data page puts back the previous load's files, sales history
  included. What Dana told the app isn't touched.
- **Uploads:**
  - a random CSV, a spreadsheet or a PDF is refused before anything is stored;
  - a CSV saved by Excel is read, with a warning;
  - each file can be up to 4.4 MB (the browser checks first);
  - "Start over" deletes the file.

**Cleaning that holds up for future files** (ADR-036):
- **Repeated rows, in any file:** an exact copy is left out with a note. The same lot, sales line, PO line, customer or
  supplier with different values keeps the conservative row and is flagged for Dana.
- **A second check runs after cleaning, with its own simpler logic:**
  1. nothing twice;
  2. every reference exists;
  3. one stock night;
  4. sensible values;
  5. every raw row used or noted;
  6. a stock recount from the raw file.

  A failure blocks the load (odd values only warn). The Data page shows "Second check on the data in use: all 6
  passed".
