# jev — typed decision primitives CLI

`jev` is a small, dependency-free Python CLI that turns an OpenJEV-compatible
endpoint into five auditable decision primitives:

| Command | Move | Endpoint |
|---|---|---|
| `jev decide` | pick-from-list over typed options | `POST /score` |
| `jev verify` | yes-no verdict on a claim | `POST /v1/verify` |
| `jev screen` | batch filter candidates by verdict | `POST /v1/verify` |
| `jev rank` | order candidates by option probability | `POST /score` |
| `jev extract` | typed field picks (rubric) | `POST /v1/systemone` |
| `jev enforce` | pre-flight policy gate before an action | mixed |

Every call writes a receipt (path + sha256) so decisions stay auditable.

## Quick start

```bash
export JEV_ENDPOINT=http://127.0.0.1:8110   # any OpenJEV-compatible endpoint
jev health
jev verify --claim "Is the moon made of cheese?"
jev decide --context "Pick the safest next step:" --options " wait" " proceed" " escalate"
jev enforce --action "restart the local indexer" --options " restart now" " wait an hour"
```

No dependencies beyond Python 3.10+ stdlib. Put `jev` on your `PATH` or symlink
it into `~/.local/bin`.

## Policy controls

- Forbidden option patterns are stripped before scoring. Defaults are generic
  (no unsolicited outbound email); layer your own with `JEV_FORBIDDEN_FILE`
  (one regex per line).
- `enforce` runs a hard pattern check plus a model policy verdict
  (`JEV_POLICY` overrides the built-in policy text) and refuses to PASS on
  either failure.
- `JEV_RECEIPTS` changes where receipt JSON lands.

## Receipts and process status

Receipt files are created exclusively with a unique suffix. Two calls to the
same command in the same second preserve separate files and hashes.

Both text and `--json` output use these process exit codes:

| Code | Meaning |
|---|---|
| `0` | Command completed without a reported error or failed policy gate |
| `1` | Reported endpoint or command error |
| `2` | `enforce` returned `gate=FAIL` (also used by argparse for invalid usage) |

Scripts must check the process exit code. An error is still emitted as JSON
with `--json`; a failed policy gate retains its receipt. A successful CLI call
does not establish that a model verdict is correct or calibrated.

The focused CLI regressions use only the Python standard library and make no
network or model calls:

```bash
python -m unittest discover -s tests -p test_cli_receipts.py -v
```

## Notes

- `verify` uses deterministic generation parsing (temperature 0, thinking
  disabled) rather than suffix logprobs; it reports a verdict, not a
  calibrated probability.
- `decide`/`rank`/`extract` inherit the endpoint's option-scoring semantics,
  including its forbidden-option stripping.

---

Maintained by [Drew Beyersdorf](https://github.com/drewbeyersdorf) — [drewsky.ai](https://drewsky.ai)
