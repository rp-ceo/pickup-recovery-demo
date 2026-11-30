# Missed return pickups

The shopper still has the parcel and has to ask the store what to do. After a verified miss, send the shopper new pickup options before they need to contact support. An email reply or a link can select an eligible replacement. If the carrier cannot confirm the visit, keep the request open and tell the shopper who will check it.

**[Try your own ticket](https://rp-ceo.github.io/pickup-recovery-demo/review/Pickup_Operations.html#ticket)**. Write a shopper email, then change the carrier record to see how the decision changes. The same message can lead to a replacement offer, a status inquiry or a handoff to Support. The walkthrough opens on the first visit in each browser. Use **Quick guide** to reopen it.

Carrier activity shows the simulated requests and replies. The decision shows what the model inferred, which booking rule ran and whether the model changed the outcome. For example, a mention of an old buzzer can stop a repeat visit until Support verifies the address. **Inspect this decision** includes the actual tool results and, when the model contributed, the response the rules alone would have given. In **Before the visit**, a missing flat number prompts one question. The shopper approves the complete note and the agent checks the carrier’s receipt before confirming it. The **Pickup risk** menu also offers guided stories about a shopper who will be out and a parcel that needs a printed label. Use a fictional address in the demo.

The live case uses [MinishLab’s Potion Base 8M](https://huggingface.co/minishlab/potion-base-8M) in the browser. The additional recorded stories are under **Other cases**. Their model readings were recorded with Qwen. Both use the project's Python pickup rules.

The [14-case English and Spanish check](review/evaluation/tickets.csv) compares the two modes on the same shopper emails and carrier records. Rules alone chose the expected action in 12 of 14 cases. With the browser model, the workflow matched all 14. The difference came from one indirect complaint tested against two carrier records. Across eight custody reports, neither mode booked from the old button or a later email choice. These simulated cases do not establish accuracy or savings on merchant traffic. Run `python3 review/evaluation/check.py` to see the individual misses and counts.

To try your own message from the project folder, run:

```sh
python3 agent/demo.py P101 --message "The pickup didn't happen. Can you help?"
```

On Windows, use `py -3` and install the [requirements](#run-it-locally) first. The [local inbox](review/local_inbox/) keeps a conversation open across replies. The [pre-visit demo](https://rp-ceo.github.io/pickup-recovery-demo/review/Pickup_Operations.html#before-visit) shows how the carrier acknowledges new directions before dispatch.

## What changes for the shopper

1. A carrier reports a failed pickup, or a shopper writes first. Read the linked return. When the original window ends without a carrier update, open one inquiry. Tell the shopper when they will hear back, even if the carrier is still silent.
2. For a verified first miss, check the address, current availability and merchant terms. Offer a no-charge pickup only when the shopper owes nothing, the payer is known and the carrier quote fits the approved limit. Check the price again when booking.
3. Send a link and accept an unambiguous reply to the current offer, such as “Thursday works for me”. If the shopper has taken the parcel to a drop-off point, reports a partial collection, or a collection timestamp conflicts with the carrier status, withdraw the offer and ask Support to check who has the parcel.
4. Request the selected visit once. Send confirmation after the carrier accepts that appointment. An uncertain request goes to Support. The requested replacement may already be booked. Support checks it before arranging anything else.
5. A delivered confirmation resolves the scheduling question. A dispute or request to change the booking reopens the case and removes it from current autonomous successes. The first confirmation remains in the history. A later carrier scan verifies the physical collection. Both matter.

For an ordinary unclear reply, keep the current link usable and ask which time the shopper meant. A question can show the available times without booking. If two dates are explicitly acceptable, use the earlier available visit; a single rejected date gives the shopper an alternative to confirm. Evidence of a custody, address or payment problem stops booking.

The pilot gives the shopper up to 48 hours to reply. Each individual slot closes 30 minutes before its start or earlier if the carrier withdraws it. The other offered times can still be used. After expiry, check availability and get fresh consent before booking. A carrier inquiry has a separate 30-minute update promise.

If the shopper names a different return, the old link closes. Support verifies the correct return number. After a partial collection, the agent asks for the label on the remaining box. In the simulated confirmed-miss case, only `PKG-101` matches an outstanding parcel on the linked return. A match gets a fresh offer for that parcel. A size description or a simple “yes” leaves booking paused.

## Where language interpretation earns its cost

A failed-pickup event and a link can handle the straightforward case on their own. The open question is how many shoppers reply by email with a change, a question or several facts at once. A reply such as “Thursday works, but the courier just picked it up” should stop a booking.

The offline demo uses English and Spanish rules and a small set of labelled examples. It reads choices from the current email and can answer a question about an existing booking after checking its record and confirmation. An optional local language model suggests a category for replies the rules leave unresolved. An unavailable model leaves those replies open for clarification or review. Booking, charges and availability always use the same checks.

To measure what the model adds, have Support label unseen, anonymised emails before comparing the same reply workflow with and without the model. Score the final routing decision by language, unsafe actions, avoidable handoffs and cost per additional resolution. Count model outages separately. The comparison between the link and the link plus email rules measures the value of handling replies as a whole.

## Before the first visit

The driver comes to the shopper’s home to collect a return. Each branch starts with an observable clue. A missed visit requires carrier evidence. Silence triggers one inquiry and a timed update.

| What could stop the collection? | What the agent can do |
| --- | --- |
| Wrong entrance, missing flat number or an address change | Ask only for the missing detail. Confirm saved directions when acknowledged. For a new address, check coverage and cost, get consent and match the amended stop to the same booking, address and window. |
| Nobody will be home during the booked window | Check alternatives and fees, ask the shopper to choose, then verify the carrier accepted the exact change and released the original visit. |
| Box, label or paperwork is not ready | Read the instructions for this return. Check label-free options, unusual dimensions or service limits with the shop before switching methods. |
| Road closure, weather, vehicle trouble or a driver running behind | Ask dispatch whether the visit can still happen. Give the shopper a time for an update. If the carrier confirms a miss, open recovery. |
| The shop requested a pickup but the carrier has not confirmed a stop | Check the existing request. Keep one inquiry open. Missing information alone is insufficient to mark the pickup failed or request another driver. |
| The booking and parcel are ready | Keep the visit scheduled. Only a collection scan verifies the handover. |

These are examples for a pilot. Cause frequencies would come from carrier reason codes and shopper reports. Review conflicting accounts separately. The browser replays fictional exchanges and carrier acknowledgements. The sample deadlines, changes of window and delivery of directions require a carrier agreement and a timer in production.

For an unscripted pre-visit email, the optional local model suggests which record to check. It cannot change bookings. With Ollama running locally, try:

```sh
python agent/demo.py --triage-visit "I have to leave for work before the driver arrives" --ollama-model qwen2.5:1.5b
```

On a pre-visit email with an **AI reading**, open **See AI reading** for the recorded model output. The adjacent agent panel shows which check the workflow performs. In a six-message spot check after prompt tuning, four suggestions matched the expected check. The model misread a midday scheduling conflict and a vague follow-up as address issues. [Messages and outputs](agent/visit_model_examples.json). Validate on unseen merchant messages before using suggestions for routing.

The reminder, address review and attempted-pickup notice follow patterns in [FedEx pickup management](https://www.fedex.com/en-us/shipping/schedule-manage-pickups.html). In this simulation the carrier can amend a stop in place. A pilot must verify that capability with its carrier.

Carrier references: [collection windows](https://www.fedex.com/en-gb/customer-support/faq/sending/pickups/what-time-does-Fedex-pickup.html) and [packing, labels and documents](https://www.dhl.com/gb-en/home/express/help-and-support/frequently-asked-questions/sending-and-returns.html).

## REVER and the pilot carrier

A “Pick up failed” event can already open or update a Gorgias ticket for a connected merchant. The merchant would explain the link and email reply in its original pickup confirmation. Start recovery outreach after verifying the miss. The separate access check happens before dispatch. [REVER's Gorgias integration](https://docs.itsrever.com/guides/gorgias-integration)

The pickup API accepts preferred ranges of 08:00–12:00, 12:00–16:00 and 16:00–20:00, or no preference. It requires an existing logistics order and a supported provider/carrier. Its public request does not specify a calendar day. A pilot needs a separate agreement or carrier service for date availability and confirmation. Check returned details against the shopper's selection before making a promise. [CreatePickup](https://docs.itsrever.com/apis/admin/logistics/createpickup)

The logistics summary can return a pickup reference for a return. It does not document a lookup for an individual failed request or a safe amendment of a confirmed visit. For some providers, increasing `repickup_attempt` bypasses a duplicate guard to create a genuine new collection. Never increment it just because a response timed out. [Return logistics](https://docs.itsrever.com/apis/admin/logistics/getreversedeliveryinfo) · [Repeat-attempt field](https://docs.itsrever.com/apis/admin/logistics/createpickup)

## What the pilot could save

For illustration, assume one merchant schedules 10,000 home pickups a month and the carrier confirms 500 misses (5%). The table uses assumed staffed contacts per verified miss. Replace these rates with merchant data before deciding on an investment.

| Monthly flow | Staffed contacts per miss | Staffed contacts | Handling cost at €4 per contact |
| --- | ---: | ---: | ---: |
| A. Current handling | 0.90 | 450 | €1,800 |
| B. Proactive email with a rebooking link | 0.60 | 300 | €1,200 |
| C. Same email and link, plus reply handling | 0.45 | 225 | €900 |

The link would save 150 contacts and free €600 of staff time per month. Handling replies would save a further 75 contacts and free €300. Together that is €900, or 37.5 hours at 10 minutes per contact and €24 per staff hour. These figures describe capacity that could be redeployed. The language model has no measured savings in this estimate.

To estimate this agent’s contribution to the team target of 15% of all inbound return requests, multiply the share about missed pickups by the eligible share and the fraction of eligible requests resolved without staff. For example, 20% × 60% × 50% = 6% of inbound requests. These are illustrative inputs. Count prevented contacts separately. Compare model-assisted decisions with rules alone on the same tickets, tracking unsafe bookings, extra handoffs, repeat contacts and seven-day collection scans.

Compare the additional cost of each step with the staff time it releases. Count message delivery, monitoring, extra human work and any carrier charges above what the previous flow incurred. Account for setup separately. If the link works and the extra email handling costs more than €300 a month in this example, keep the link on its own. If the merchant already sends the same proactive link, measure that existing flow as the baseline and give the link no new savings credit.

## Pilot decision

Start with four weeks of data for one merchant and one carrier. Join scheduled pickups, verified misses, support contacts, staff time, promised updates, carrier invoices and collection scans on the return ID. This gives the home-pickup share, miss rate, contacts per miss and actual fee payer.

To test prevention, assign newly scheduled home returns for the same merchant and carrier to the current booking flow or the pre-visit check. Keep recovery identical. Count scan-verified first-visit collections in the 168 hours starting at the original pickup window, per 100 originally scheduled home returns with that full follow-up. The illustrative target is 95.0% to 95.5%. Report carrier-confirmed first misses and unknown first-visit outcomes separately. Keep missing scans, later reschedules and handoffs in the denominator. A scan after a failed first visit counts only toward recovery. Track original-window collections and time to collection as checks against delaying visits. For example, 50 additional first-visit collections out of 10,000 amount to 0.5 percentage points. The actual effect is unknown.

At a hypothetical €3.50 per incremental repeat visit, 86 additional visits would use up the €300 gross monthly capacity gain from reply handling. The actual fee and number of extra visits need invoices and a control group.

Where feasible, assign comparable returns concurrently to A, B and C. Measure B against A for the proactive email and link, and C against B for the reply workflow. Use the same eligibility rules, carrier terms and measurement window across groups. If volume only supports two groups, test A against B first, then B against C. A before-and-after comparison alone is vulnerable to seasonal changes. Test model assistance separately on the same unseen emails.

| Proposed gate | Count it this way |
| --- | --- |
| Link earns its cost | Compare staffed contacts per 100 scheduled pickups for B versus A and include additional messaging and carrier costs. Keep the link if it pays for itself, shoppers need less help and collection performance holds up. |
| Reply handling reduces staffed contacts by 25% | Compare C versus B. Count every staffed missed-pickup contact per 100 scheduled pickups, including repeat contacts. Track distinct shoppers who needed help and their follow-ups separately. |
| At least 50% recovered without staff in under 24 hours | Start at the earlier of the first shopper report or verified carrier failure. Fix eligibility rules before routing and include later handoffs and unresolved eligible cases after a full 24 hours of follow-up. Also divide staff-free closures of inbound missed-pickup tickets by all inbound tickets for this reason, including ineligible, pending and escalated tickets after 24 hours. A proactive recovery with no shopper help request contributes only to the separate recovery measure. Success needs an agreed visit, carrier confirmation and a delivered notice. |
| At least 95% of promised updates on time | Delivered by the promised time divided by all updates due. A missing delivery is late. |
| Physical pickup holds up | For recovery, compare the share of all confirmed misses with a collection scan within seven days of the first verified miss. Prevention starts its clock at the original pickup window. Include staff-owned cases. Also report the narrower rate after a rebooking. |
| Zero duplicate bookings or unauthorised charges | Pause automatic booking on the first occurrence. Test twice the observed peak and inspect overdue promises and the oldest open case. |

### Check collection and contact counts

Run `python3 agent/pilot.py agent/pilot_sample.json` for a two-return example. One parcel is collected at the first visit after a move to Friday. The other has no scan. The result is one first-visit collection and zero original-window collections across two scheduled returns. Replace the example file with a reconciled extract for one merchant and carrier. Set `as_of` to the export time. Cohorts younger than 168 hours are reported as pending. Without this field the input must be a fully matured export. Optional `first_visit_misses` entries contain a return ID and the time of a carrier-confirmed first failure using the same keys `return_id` and `at`. Conflicting records count as unknown. The other arrays are `scheduled` (return_id, group, start, end, visits_complete), `arrivals` (return_id, visit_id, at) and `scans` (return_id, visit_id, at). Use timestamps with offsets and include every actual attempted visit, including failed stops. Set visits_complete to true only for a return reconciled against the carrier manifest. A scan alone cannot identify a first visit. Repeated identical scans count once. Missing or inconsistent scan evidence remains in the scheduled denominator. A first visit after an agreed move can succeed outside the original window.

Case reports count incoming emails, slot selections, shoppers seeking help, repeat help messages and Support handoffs separately. A handoff by itself provides no evidence that a member of staff contacted the shopper. Join actual staff activity from the helpdesk before costing interventions. Use one shopper identifier across returns to measure distinct people at merchant level.

## Run it locally

To see the replay, extract the ZIP and open `review/Pickup_Operations.html` in a browser and select **Watch the recorded case**. To try your own messages, use Python 3.9 or newer. Open a terminal in the extracted project folder and install the time-zone data first.

**Windows (PowerShell)**

```powershell
py -3 -m pip install -r requirements.txt
py -3 agent/demo.py P101 --reply "Which one is earlier?"
py -3 -m unittest discover -s agent
```

**macOS or Linux**

```sh
python3 -m pip install -r requirements.txt
python3 agent/demo.py P101 --reply "Which one is earlier?"
python3 -m unittest discover -s agent
```

On a minimal macOS or Linux system without a time-zone database, run `python3 -m pip install tzdata`.

The [implementation guide](agent/README.md) covers the carrier contract, the simulated clock and the scope of the tests.
