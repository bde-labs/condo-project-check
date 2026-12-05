# condo-project-check

Recompute made-up condo project eligibility tests and flag a questionnaire that states the wrong result.

[![Checks](https://github.com/bde-labs/condo-project-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/condo-project-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own files
uvx --from git+https://github.com/bde-labs/condo-project-check condo-project-check path/to/questionnaire.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/condo-project-check
condo-project-check path/to/questionnaire.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/condo-project-check.git && cd condo-project-check
python3 -B -m condo_project_check samples/clean.json
```

The bundled sample exits 0:

```
samples/clean.json review-type info: expected review type full for 48 units (attached yes, master association no); occupancy principal is not a project test
samples/clean.json delinquency-and-reserves info: pass: regular dues 60+ days late: 5 of 48 units (10.41%), limit 15%
samples/clean.json delinquency-and-reserves info: pass: special assessment roof 60+ days late: 3 of 48 units (6.25%), limit 15%, tested on its own
samples/clean.json delinquency-and-reserves info: pass: reserve allocation 60000 of 600000 (10.00%), minimum 10% for an application dated 2026-12-15
samples/clean.json single-entity info: pass: Sponsor-LLC owns 9 units, 7 after exclusions (14.58%), cap 20% of 48 units
samples/clean.json single-entity info: pass: Holder-A owns 4 units, 4 after exclusions (8.33%), cap 20% of 48 units
samples/clean.json commercial-and-repairs info: pass: commercial space 25000 of 120000 sq ft (20.83%) excluding 5000 of commercial parking, limit 35%
samples/clean.json commercial-and-repairs info: pass: unfunded repairs within 12 months 120000, limit 480000 (10000 per unit, exactly the limit passes)
samples/clean.json commercial-and-repairs info: pass: critical conditions listed: 0
samples/clean.json commercial-and-repairs info: pass: evacuation order: no
samples/clean.json review-type info: project is eligible
files: 1, errors: 0, warnings: 0
```

An offline engineering checker and teaching aid for **made-up** condo association questionnaires. It recomputes the 2026 Fannie Mae and Freddie Mac condo project eligibility tests and flags a worksheet that got one wrong. It is not a GSE approval, not lending or legal advice, and it paraphrases the rules rather than quoting the Guides. It uses only the Python 3 standard library, reads no network and writes no files.

## Use

    python3 -B -m condo_project_check QUESTIONNAIRE [QUESTIONNAIRE ...]
    bash check

Each file holds one questionnaire (see `samples/clean.json`). Money and square feet are decimal strings with at most 2 decimals; unit counts are whole numbers; a float literal exits 2. All ratios are compared as exact fractions and printed as truncated percentages.

Output is one line per finding, `<file> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 0 with no `error`, 1 with at least one `error`, 2 for bad input or usage.

## Checks

- `review-type`: a project of detached units is waived, 2 to 4 units and 5 to 10 units outside a master association are exempt, anything else gets a full review. Limited and Streamlined Review are an `error` for applications dated on or after 2026-08-03 (a `warn` before). The investor-concentration (owner-occupancy) test was retired in March 2026 and is never applied: a worksheet that fails a loan on it is an `error`. A new project needs presale of at least 50% of its units; developer rental units do not count. Occupancy is not a project test.
- `delinquency-and-reserves`: regular dues 60 or more days late must be at most 15% of the units, and each special assessment is tested on its own, never added to the dues. The reserve allocation divided by the assessment income minus the excluded income (incidental, owner utilities, reserve account, special assessment) must be at least 10%, or 15% for applications dated on or after 2027-01-04. A reserve study counts only if it is at most 3 years old, the budget carries the highest recommendation and, from 2026-08-03, the method is not baseline.
- `single-entity`: after removing vacant marketed sponsor units and nonprofit affordable units, one owner may hold 2 units in a project of 20 units or fewer and 20% of the units above that. A purchase waiver allows up to 49% if the owner is current on dues, no special assessments are pending and the purchase reduces the concentration. Co-op share counts are not modelled.
- `commercial-and-repairs`: commercial space excluding commercial parking must be at most 35% of the floor area, and more than 25% in a special flood hazard area is a `warn`. Freddie Mac allows at most one commercial unit in a 2 to 4 unit project. Unfunded repairs above 10,000 per unit within 12 months, any listed critical condition or an evacuation order make the project ineligible; exactly 10,000 per unit passes.

For a waived or exempt review the delinquency, reserve, ownership, commercial and repair tests are not applied (only the Freddie Mac small-project commercial unit rule is). The `stated` block (review type, eligible, failed test names) is compared with the recomputed result.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/condo-project-check/issues) or start a [discussion](https://github.com/bde-labs/condo-project-check/discussions). Run `bash check` from the repository root to verify all tests offline.
