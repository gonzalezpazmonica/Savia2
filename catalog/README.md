# Local methods

Six Capabilities that work without a connection. For the rest, see [the open catalogue](../docs/CATALOG.md). Each folder has a procedure and a card with its inputs, output, limit and control case.

| ID | What it adds | How it is checked |
|---|---|---|
| `view-as-of` | Reconstructs what was on record at a cut-off date | Local program pinned by digest, with a dated case |
| `review-premises` | Identifies conclusions that lose their grounds | Cases `plan` and `archive`, with an external key |
| `contrast-sources` | Separates evidence, repetition and contradiction | The minimal case has a single independent source |
| `meeting-agreements` | Separates commitments from proposals without inventing owners | T2 is an agreement and T1 stays open |
| `reviewable-change` | Designs a patch and a specific check | The change must respect the scope of the card |
| `evaluate-capability` | Compares usefulness and cost per receiver | Missing cost data do not prove a saving |

Five are guides for a receiver. `view-as-of` is the only one that runs code. None of them restricts how Savia2 maintains Cortex.

## Import a method of your own

If it can be public, propose it to the [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog/blob/main/CONTRIBUTING.md). To keep it private, import it here:

1. Start from a real case and its simplest alternative. Decide beforehand which failure would make you withdraw the method.
2. Write a folder like [meeting-agreements](meeting-agreements/capability.json): a new identifier, a numeric version, a `SKILL.md`, inputs and output, provenance, a compatible licence and a case that can refute the promise. Use synthetic examples.
3. Run `./savia cap inspect PATH`. Read the whole guide, its effects and the original licence.
4. Run `./savia cap install PATH --digest DIGEST`. This saves a copy of the card and the guide in your profile. An update needs a higher version and another review. Only analysis guides without external effects are accepted; scripts and binaries are ignored.
5. Compare the results with a baseline on the receiver you chose. Installing is not passing that test.

If it stops being suitable, `./savia cap retire ID --reason 'Cause'`. Restoring needs the same digest and a reason, and does not revive earlier mandates. `./savia cap export meeting-agreements ../my-capabilities` copies a local guide to a new folder.

## Check an answer

Give the receiver only the guide and [the case](review-premises/examples/archive.json). Ask for the JSON structure specified. The checker runs separately.

```bash
./savia cap grade archive < work/answer.json
```

It compares structure, decision and sources for each claim. `plan` is a second case. Their answer keys are public, so hold back other cases for a formal grading. Passing one case does not qualify the model for new fields.

## Change a built-in method

They change like code. After reviewing the change and its tests, regenerate `index.json` with `python3 -B -m s2.catalog --reviewed` and check the difference. Never update digests to make a failure disappear.
