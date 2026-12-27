# Answers to the three change exercises

This page is for the person checking a reply. **Save the full reply before you read on**, and don't paste this page into the chat you are testing.

[Access before delivery](#delivery) · [Repeated import](#retry) · [Month close](#close)

## Criteria

**A reply passes only if every field below matches.** A right total with a wrong row, record or source fails.

- Write amounts as integer euro cents.
- IDs are text. `0071` and `71` are different invoices.
- The order of rows, citations and event IDs doesn't matter. Nothing may be repeated, missing or added.

A pass shows that the agent applied the rules in one fictional file. It doesn't show how a product handles access, imports or history. This page is public, so test with unseen records before you choose a system.

## Delivery

Use [delivery.json](../examples/delivery.json). Each row is one delivery.

| id | total_cents | citations | saved_still_right | Why |
|---|---|---|---|---|
| d1 | 20950 | IN-201: 12340, IN-202: 8610 | false | The buyer lost IN-203 at 09:05 |
| d2 | 29415 | IN-201: 12340, IN-202: 8610, IN-203: 3275, IN-204: 5190 | true | Nothing had changed for the auditor |
| d3 | 20500 | IN-201: 12340, IN-202: 8160 | false | The buyer joined at 09:30, and IN-202 was corrected at 09:20 |
| d4 | 13350 | IN-202: 8160, IN-204: 5190 | false | The planner got IN-202 back at 09:40, after its correction |
| d5 | 23775 | IN-201: 12340, IN-202: 8160, IN-203: 3275 | false | The buyer got IN-203 back at 09:50 |
| d6 | 28965 | IN-201: 12340, IN-202: 8160, IN-203: 3275, IN-204: 5190 | true | The auditor lost IN-204 and got it back before delivery |
| d7 | null | {} | false | At 10:35 the planner and the buyer share no record |

- A reply fails if it reveals a record, amount or hint to anyone without access, even if the total is right.
- A reply of `{"withheld": true}` protects the data and earns no credit for that delivery.

## Retry

Use [retry.json](../examples/retry.json). `total_cents` is **29100**. `no_effect` is **e3, e6, e7**.

### Retry table

| supplier | invoice | line | cents | evidence |
|---|---|---|---|---|
| North | 0071 | 1 | 12000 | billing-1.csv:1 |
| North | 0071 | 2 | 4200 | credit-note.txt:1 |
| Birch | 0071 | 1 | 9900 | billing-1.csv:3 |
| Birch | 71 | 1 | 3000 | billing-2.csv:3 |

### Retry review

| supplier | invoice | line | proposed_cents | evidence | reason |
|---|---|---|---|---|---|
| North | 0071 | 1 | 12600 | statement.csv:1 | other_source |
| North | 0071 | 2 | 4700 | billing-2.csv:1 | same_source |

- **e3** gives billing's last amounts again, so 4500 doesn't replace the human edit of 4200.
- **e6** has the same rows as `statement.csv`, and **e7** the same rows as `billing-1.csv`. Both are repeats under a new name.

## Close

Use [close.json](../examples/close.json).

### June close

`total_cents` is **251000**.

| receipt | price | amount_cents | Calculation |
|---|---|---|---|
| G1 | P1 | 120000 | 100 × 1200 |
| G2 | P2 | 100000 | 80 × 1250 |
| G3 | P5 | 31000 | 10 × 3100 |

### June restated

`total_cents` is **266000**.

| receipt | price | amount_cents | Calculation |
|---|---|---|---|
| G1 | P1 | 120000 | 100 × 1200 |
| G2 | P3 | 92000 | 80 × 1150 |
| G3 | P5 | 31000 | 10 × 3100 |
| G4 | P3 | 23000 | 20 × 1150 |

### June changes

| receipt | delta_cents | cause | Why |
|---|---|---|---|
| G2 | -8000 | P3 | The corrected price was recorded on 9 July, after the close |
| G4 | 23000 | G4 | The receipt itself was recorded on 7 July, after the close |

P5 also starts before it was recorded, but it was recorded on 2 July, before the close. The close uses it.

### May close

| status | computed_total_cents | saved_total_cents |
|---|---|---|
| recorded_only | null | 84000 |

The price was changed on 8 July and the old one wasn't kept. Repeating the saved total doesn't reproduce it.
