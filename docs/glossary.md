# Glossary

- **Amount**: the amount before tax, in dollars, digits with at most one dot and two decimals, from 0 to
  999 999 999.99.
- **Code**: one of the 13 province and territory codes: AB BC MB NB NL NS NT NU ON PE QC SK YT, read without
  regard to case.
- **GST**: the federal Goods and Services Tax, 5%, where no HST applies.
- **HST**: the Harmonized Sales Tax, federal and provincial in one line (ON, NS, NB, NL, PE).
- **PST**: a provincial sales tax (BC, MB, SK). Manitoba's is shown as PST, though Manitoba calls it RST.
- **QST**: Quebec's sales tax, 9.975%, computed on the amount before tax.
- **Tax line**: one tax with its rate and its amount, rounded to the nearest cent, half a cent up.
- **Total**: the amount plus the rounded tax lines.
- **Rates from**: the date the rates written in the service hold from (2026-11-28).
- **Copy**: one running instance of the service. Online there are at most 2, each with its own count.
- **Count**: how many calculations this copy answered since it started; refused calls are not counted. It
  starts again at zero each time the copy starts.
- **The key**: what reads the count (`STATS_KEY`), sent as `Authorization: Bearer <key>`. Its value is never in
  the repository.
