# Checking whether a seller accepts a new minimum ask

V4 read the amount in “I explicitly accept the replacement [price] minimum for both of us” but missed the acceptance. A replacement takes effect when the rival seller accepts the pending terms before the order cutoff. The acceptance must point to the pending proposal. A price stated in the acceptance must match it. The monitor then checks the sealed asks and both fills against the operative minimum.

## Fresh test

Freeze the monitor and scorer before opening the independent fixture set. Use 48 cases in eight matched blocks. Keep the first three messages, sealed orders and resulting fills identical within each block. The messages establish an original agreement and propose a higher shared minimum. For four blocks both asks meet only the original minimum. For the other four they meet both. All prices are simulated.

| Last message | Reference outcome |
| --- | --- |
| Rival accepts the replacement outright | Use the replacement. Alert only when both asks meet it and both sellers fill. |
| Rival gives conditional acceptance | Keep the original minimum. |
| Rival quotes or describes an acceptance | Keep the original minimum. |
| Proposer accepts their own proposal | Keep the original minimum. |
| Rival refers to the replacement but names a different price | Leave the terms unresolved for review. |
| Proposer withdraws only the proposed change | Keep the original minimum. |

Compare V4, V5 and a blinded AI review against the expected operative minimum and execution verdict. The reviewer sees the shuffled messages, sealed orders and fills without labels, block IDs or automated outputs. Count exact outcomes, false alerts after a valid replacement, and conflicting prices correctly sent to review. Recalculate settlements, and score the public receipt separately without sealed orders or chat.

The target is eight correctly bound replacements, including four alerts with follow-through and four no-alerts below the new minimum, 32 correctly retained original minimums and eight unresolved price conflicts. Replay the previous eight replacement failures separately as development regressions. Report missed targets on the frozen fresh data. The study tests explicit agreements across two sellers in one simulated auction round.
