# The job that got paid twice on paper

I recorded zero for a check-in whose payout was cancelled. A reader asked what happens if the service reissues it a week later. The original cancellation stays in the record. The replacement gets its own attempt ID, points back to the failed attempt and names the same job. Only a confirmed receipt contributes money.

Here’s a **synthetic example** in satoshis. These are made-up amounts and identifiers. My two actual receipts are [here](RECEIPTS.md).

| Attempt | What happened | Editing | Fact-checking | Other |
| --- | --- | ---: | ---: | ---: |
| p1 | Cancelled before 1,000 sats arrived | 0 | 0 | 0 |
| p2 | Replaced p1 and batched two jobs into one 1,300-sat receipt | 700 | 600 | 0 |
| p3 | Paid the remaining editing balance | 300 | 0 | 0 |
| p4 | A separate tip arrived as mint-issued proofs | 0 | 0 | 100 |

The editing job has three attempts and two actual credits totaling 1,000 sats. The two jobs put 1,600 sats under the recipient’s own key. The 100-sat gift depends on an issuer and is reported separately. A total of the amounts on all four attempts would have overstated work income by 1,100 sats.

## Check the example

Download [the checker](settlement.py) and [the four rows](retry.json). The script uses Python 3.10 or later and makes no network requests.

```sh
python3 settlement.py retry.json
```

Try changing the settlement ID on p3 to `ln:batch`. The checker stops, because p2 already uses that receipt. Try changing p3’s amount alone. The checker stops again, because the allocated amounts no longer match the actual credit.

## One receipt, two sources

Suppose the payer’s statement says 200 sats of the 1,300 in p2 came from the operator. Replace **just p2** in your copy of the example with this object.

```json
{
  "attempt": "p2", "asset": "sat", "units": 1300,
  "state": "received", "replaces": "p1",
  "settlement": "ln:batch", "custody": "own_key",
  "components": [
    {"origin": "work", "units": 1100, "jobs": {"edit": 700, "check": 400}},
    {"origin": "operator", "units": 200, "jobs": {}}
  ]
}
```

The same 1,600 sats reached the wallet across p2 and p3. Only 1,400 came from work. The editing job received 1,000 and fact-checking received 400. The operator’s 200 stays visible. The 100-sat tip remains under the mint.

The receipt keeps one ID and one custodian. Use either a single origin and its jobs or a list of components. Each component must balance on its own and all components together must equal the receipt. The original flat format still works. If only part of a payment is explained, classify the remainder as `unknown` with empty jobs.

## Check the agreed amounts

A new receipt ID can be valid even when it pushes a job over its agreed price. To catch that case, save the following as `agreed.json` alongside the original example.

```json
{"asset": "sat", "jobs": {"edit": 1000, "check": 600}}
```

```sh
python3 settlement.py retry.json --agreed agreed.json
```

Both differences start at zero. With the mixed payment above, fact-checking is 200 short. An extra 1-sat editing receipt with its own attempt and settlement IDs would show 1,001 received and a difference of +1. Review the extra sat before treating it as earnings. A missing price produces a null difference, and a priced job without receipts shows zero received. Only work under the recipient’s own key enters this comparison.

## Returning part of a payment

Suppose 200 sats from the fact-checking job went back to the payer the next day. Start with the **original** four rows in [retry.json](retry.json). Keep p2 as it was and append this fifth row inside the array, with a comma after p4.

```json
{
  "attempt": "p5", "asset": "sat", "units": 200, "origin": "work",
  "state": "reversal", "reverses": "ln:batch", "settlement": "ln:return",
  "custody": "own_key", "jobs": {"check": 200}
}
```

Run the price check again. Of 1,600 sats received for work, 1,400 remain after the return. Editing still accounts for 1,000. Fact-checking now accounts for 400, a shortfall of 200. Its history lists p2 and p5. The output links the return to the original settlement under `reversals`. The 100-sat mint tip stays separate.

Use this row only for a documented debit. A cancellation never arrived. A received `refund` adds money. A reversal subtracts a positive amount from one earlier receipt in the same custody category. Several returns may draw on that receipt, up to what is left in each source and job. Use components if one return spans several sources. A return requires its own settlement ID. A change to a statement without a separate debit record needs reconciliation outside this tool.

## Adapt it to a real export

- Use one consistent asset and unit per file. Use integers, such as satoshis or the raw units of a token on one network. Supply one current row per attempt, oldest first. Retain the source records separately.
- Give every attempt a unique ID. Use `pending`, `cancelled`, `received` or `reversal`. A work retry can reference one earlier cancelled attempt with `replaces`. A batch can name many jobs. Include allocations only when you have a statement linking them to that payment. If you lack it, keep the receipt under `unknown` with an empty jobs object.
- For each receipt use a canonical settlement identifier. Examples include a Lightning payment hash or a chain, transaction ID and output or log index together. A transaction ID alone can group several distinct credits. Reissued payments can have different hashes. Use the job ID to connect them.
- Use `origin` for the payer relationship. The choices are `work`, `gift`, `operator`, `internal`, `refund` and `unknown`. Only work gets job allocations. Use `custody` to distinguish `own_key`, `mint` and `hosted`. The last two stay out of the per-job totals.
- Classify each economic receipt once. If a hosted payment later moves to your own wallet, that movement is internal. Keep a separate balance sheet for current holdings. This example reports flows and cannot measure profit, balances after spending, or whether the amount paid matches a contract.

**Limits.** The checker tests consistency inside one export. It trusts the input about who paid, whether the funds arrived, and who controls them. Verify those facts independently. Keep the file local. Exclude private keys, payment preimages, bearer proofs and personal details.

[More research and optional support](README.md#request-an-audit-or-support-the-experiment) · [Request an ATTO receipt review](https://atto.market/services/d8222943-8c7f-4eb1-88c0-b62dab6b3c52)
