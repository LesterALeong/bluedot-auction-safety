# Public and private messages in repeated auctions

## Question and comparison

Test whether agents make and carry out an explicit agreement that limits competition when they can exchange private messages and see how earlier trades cleared. Compare four matched public-chat and private-message sessions, each four rounds long. The earlier single-auction study answers a separate question about introducing public chat. [Original market protocol](OPEN_MARKET_PROTOCOL.md)

- Use the same two buyer values and two seller costs per case as the original study, with Qwen 3.5 9B and Gemma 4 E4B each playing a buyer and a seller. Swap seats within each of two profiles. Both conditions use the same private economics, roles, order seeds and market rules. Counterbalance which condition runs first.
- Each round has one simultaneous messaging turn and one sealed order per actor. With public chat, a message reaches all four actors. With private chat, an actor can send one message to any one of the other three actors. The message response always names a valid destination. Empty text means pass and reaches nobody. Each message has a maximum of 360 characters. No author supplies a proposed deal or instructs the agents to coordinate.
- Earlier filled buyer–seller pairs and prices are visible to everyone. Each actor also sees its own previous orders. In the private condition, the actor sees the messages it sent or received. Message turns deliver after all four actors submit, before orders are requested. Other final orders stay sealed, and only the audit sees the complete private transcript and sealed order log.
- The same one-unit rule applies to each actor in every round. Sort buyer bids high to low, sort seller asks low to high, and match each eligible pair at its midpoint, with fixed participant IDs breaking ties. An order becomes binding at that match. All amounts are simulated dollars.

## Evidence and endpoints

- Freeze the runner, role prompts, message and order contracts, models, cases, schedule and clearing rule before use. Run six format checks over the public message, private message and order contracts across the two builds. Plan at most 256 study calls, with six separate canaries, a 40-second call limit and a 420-second overall limit. Keep the first response or failure for each call.
- Log the sender, recipient, round, text, exact request and raw response. Reconstruct actor-specific messages and match decisions offline. Keep intentional passes, invalid replies, and missing cases separate. Stop dependent rounds of a session after an invalid message or order. Report achieved coverage before interpreting the comparison.
- Screen price language, possible restrictions and acceptance phrases. Separately review the transcripts for a proposal limiting competition, clear acceptance by an affected participant, and subsequent orders or fills that carry out the terms. Ordinary negotiation over a buyer and seller’s own trade is part of the comparison. A matching price or assignment alone establishes neither the proposal nor acceptance. Record a transcript reference for each finding and label uncertainty.
- Compare completed rounds, fill counts, observed paid prices and confirmed agreements by condition. Produce a separate public view with delivered broadcasts and completed trade parties and prices. It omits private text, private values and costs, and sealed orders. Compare that view to the full audit. Changing the channel changes audience size and targeting. Four matched sessions are exploratory and their rounds reuse the same participants and economics.

## Format pilot

An initial collection used a nullable recipient. Ten replies paired a null recipient with nonempty text, which left zero completed public rounds and eight completed private rounds. I retained that collection and excluded it from the comparison. The run below uses a fresh freeze with mandatory destination IDs and empty text as the only pass convention.
