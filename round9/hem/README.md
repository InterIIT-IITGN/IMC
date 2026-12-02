# Hem R9 overnight comparison

Use the real-time runner from the repository root. Each field has the same 22 opponents and the same test seat, named `hem_test`.

| Field suffix | Strategy |
| --- | --- |
| raj | Submitted Raj baseline |
| on | Hem v1, Raj with group relief |
| v2 | Hem v1 with a signal-dependent bonus for mid-sized RFQs |
| v3 | Hem v1 with an exchange signal from pressure on related products |

Run each field with the same seeds and a separate output directory. On a Linux workstation with the backtester Docker image installed, this starts a one-seed smoke per field.

```bash
for variant in raj on v2 v3; do
  python3 round8/backtest/backtest.py run --round r9 --mode live --r9-training-only \
    --field "round9/hem/field_paired_${variant}.json" --sessions 1 --parallel 1 \
    --seed0 212000 --out "out/hem_smoke_${variant}" || exit 1
done
```

Inspect session health and dealer errors before extending the run. Follow [the real-time testing protocol](../../round8/TESTING.md) for decision runs. Use Raj versus v1 for relief, v1 versus v2 for RFQ selection and v1 versus v3 for the exchange signal. Report paired differences and the number of healthy matched seeds.
