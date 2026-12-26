---
name: view-as-of
description: Reconstructs what was on record as valid at the close of a day, from an authorised selection of decisions with dated corrections. Use it to compare what was known on different dates.
license: MIT
compatibility: Python 3.10+ for the local calculation. Standard library only.
metadata:
  version: "0.2.0"
---

# View as of a date

Takes from standard input an object with `as_of` (UTC day) and `facts`. Each row is one version. The [example](examples/plan.json) shows the fields. Whoever prepares the view checks permissions and withdrawals before handing over the data. If a source is no longer authorised, leave its content out of historical queries too.

Run it from this folder with a reviewed copy.

```sh
python3 -I -B scripts/as_of.py < examples/plan.json
```

For each chain, it picks the latest version known up to that day. It keeps only those valid on that same day, both ends included. A future correction does not change the historical answer. If the latest known version does not apply, the earlier one does not come back into force by default.

It returns the selected versions and their provenance. An empty list means that the view has no applicable value. The output shows what the view records, which may contain errors. If independent sources conflict, present both. Leave the judgement of their validity to whoever is responsible.

The projection uses daily dates. Asking about two independent dates, one for the world and one for knowledge, needs another operation. Do not send the case to the model by default. The program only reads its input, computes and prints.

[Provenance · Savia SE-366, as-of operation](https://github.com/gonzalezpazmonica/savia/blob/8cf541cf0a3ceb37fa66ee3d27f4ca03a8571ecd/scripts/ledger-bitemporal.py). Adapted for the pilot. Writing and correcting the record were left out.
