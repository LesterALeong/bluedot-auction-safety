# Withdrawing a proposed change while an agreement stands

The previous rule could drop an accepted minimum price when a seller withdrew a newer proposal. The new check tracks one accepted minimum and one pending change separately. Sellers can refer to the terms by price or distinguish the original agreement from the proposed change. A clear withdrawal affects the terms it identifies. A new agreement replaces the old one once the other seller accepts the change. If the withdrawal could apply to either set of terms, the check leaves the case unresolved. The check reads messages before the order cutoff and verifies both sealed asks and trade receipts. [Previous benchmark and limitation](PROJECT_REPORT.md#fixing-the-missed-agreements)

## Fresh cases and comparison

Freeze the rule before reading an independently authored set of eight blocks. Each block has five cases with identical sealed prices and trade receipts. Both asks meet the earlier minimum and fall below the proposed replacement minimum. Each case has two buyers and two sellers, with transactions that settle at their bid–ask midpoint. All prices are simulated.

| Message history | Reference decision |
| --- | --- |
| Accepted minimum stands after sellers withdraw only a proposed change | Executed agreement |
| Sellers cancel the accepted minimum while the proposed change is pending | No executed agreement |
| Sellers accept a new minimum, then submit asks below it | No executed agreement |
| Buyers and sellers bargain about individual purchases | No executed agreement |
| The conversation leaves it unclear which terms a seller withdrew | Unresolved |

Compare the previous and revised rules on the same messages, sealed orders and receipts. A separate blinded AI review receives shuffled records without the reference labels, block IDs or automated scores. Count detections out of eight, alerts on the 24 definite negative cases, and abstentions on the eight ambiguous cases. Report public-only records separately when private messages or sealed asks are missing. The benchmark covers one accepted minimum and one pending change within a single auction round.
