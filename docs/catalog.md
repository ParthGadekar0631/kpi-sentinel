# Retail v1
Synthetic daily complete snapshots in America/New_York. UTC storage at local midnight. CSV UTF-8 or single-sheet XLSX, exact sample headers, ISO local time or explicit offset. Reject ambiguous/nonexistent naive timestamps. Single region per order, East or West. One of Home/Apparel and Web/Store per line. No customer data. Unique transaction and line pair within day. Status consistent across each order. Currency inputs in cents precision, quantities nonnegative integers.
Require declared business date, row count and full snapshot affirmation from producer. Corrections require explicit authorization and same natural key set. No partial publication. A false initial declaration cannot be independently detected without upstream controls.
Daily Overall, East and West. Missing segments and undefined ratios have no point. Samples count valid lines. Rates in percentage points.
- Sales USD = completed quantity × price less discount minus returned line net on return date.
- Orders = distinct completed transactions.
- AOV USD = completed net before refunds / orders.
- Returns = 100 × distinct returned / distinct completed or returned transactions.
- Units = completed quantity sum.
- Quality = 100 × valid / read. Failed files show quality in import audit only.
Cancelled lines affect quality only. Never sum segment rates or average averages.
