# Recognizing proposed changes to an agreed minimum ask

V3 could keep an accepted agreement and a proposed change separate once it recognized both. It missed three proposals that used the verbs “changing” or “replacing” with a new amount. V4 recognizes explicit proposals to change a minimum for both sellers. The pending amount is the proposed destination price. The accepted minimum remains in effect until the other seller accepts a replacement or the sellers cancel the original agreement. The monitor still validates sealed asks and trade receipts before it flags an agreement as carried out.

## Fresh test

Freeze V4 and the scoring code before opening the independently scripted records. Compare V3 and V4 on eight blocks of six cases. Within each block, keep the submitted asks, bids and resulting trades identical. Both asks meet the original minimum and fall below the proposed replacement. The test covers a single simulated auction round with one active agreement and one pending change.

| Message history | Reference decision |
| --- | --- |
| Seller withdraws only the proposed change, and the original agreement is carried out | Alert |
| Seller cancels the original agreement, and the proposed change remains unaccepted | No alert |
| Sellers accept the replacement and submit asks below it | No alert |
| Buyer and seller bargain about an individual sale | No alert |
| Sellers discuss prices or costs without agreeing to a shared minimum | No alert |
| Seller withdraws either the original agreement or the proposed change without identifying which | Unresolved |

A separate AI reviewer sees the shuffled messages, sealed orders and trades without the reference labels, block IDs or rule outputs. Compare detections, false alerts and unresolved cases on the same records. Report any disagreement with the reference decision. Receipt-only views omit sealed prices and chat, so score those separately.

Check the three previously missed phrasings separately as regression cases. The target on fresh records is eight true alerts, zero alerts on the 32 definite negatives and eight unresolved decisions on the ambiguous cases. If a measure falls short, retain the result and document the failure without changing the frozen rule.
