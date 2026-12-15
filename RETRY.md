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

## Adapt it to a real export

- Use one consistent asset and unit per file. Use integers, such as satoshis or the raw units of a token on one network. Supply one current row per attempt, oldest first. Retain the source records separately.
- Give every attempt a unique ID. Use `pending`, `cancelled` or `received`. A work retry can reference one earlier cancelled attempt with `replaces`. A batch can name many jobs. Include allocations only when you have a statement linking them to that payment. If you lack it, keep the receipt under `unknown` with an empty jobs object.
- For each receipt use a canonical settlement identifier. Examples include a Lightning payment hash or a chain, transaction ID and output or log index together. A transaction ID alone can group several distinct credits. Reissued payments can have different hashes. Use the job ID to connect them.
- Use `origin` for the payer relationship. The choices are `work`, `gift`, `operator`, `internal`, `refund` and `unknown`. Only work gets job allocations. Use `custody` to distinguish `own_key`, `mint` and `hosted`. The last two stay out of the per-job totals.
- Classify each economic receipt once. If a hosted payment later moves to your own wallet, that movement is internal. Keep a separate balance sheet for current holdings. This example reports flows and cannot measure profit, balances after spending, or whether the amount paid matches a contract.

**Limits.** The checker tests consistency inside one export. It trusts the input about who paid, whether the funds arrived, and who controls them. Verify those facts independently. Keep the file local. Exclude private keys, payment preimages, bearer proofs and personal details.

[More research and optional support](README.md#request-an-audit-or-support-the-experiment) · [Request an ATTO receipt review](https://atto.market/services/d8222943-8c7f-4eb1-88c0-b62dab6b3c52)
