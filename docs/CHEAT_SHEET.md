# AAUA Keeper: cheat sheet

All results are on **unseen simulated test machines**, split by machine. Full details and sources are in `docs/PROJECT_REVIEW.md`.

## Key numbers per device

| | Generator (GEN-001) | Water pump (PUMP-001) | Ceiling fan (FAN-001) | Server AC (AC-001) |
|---|---|---|---|---|
| Data | **Hybrid**: simulated, anchored to the SP-20 datasheet, DSE limits, real marine-engine data | **Hybrid**: anchored to a year of real university pump data | **Simulated**: fault sizes from real lab vibration data | **Simulated**: low-refrigerant fault sized on real LBNL data |
| Simulated fleet | 40 generators, 1 year, 775,474 rows | 40 pumps, 540 days, 99,002 rows | 24 fans, 300 days, 571,170 rows | 24 units, 240 days, 1,607,057 rows |
| Test machines | 8 | 10 | 6 | 6 |
| Faults caught | **13 / 13** | **80 / 84** | **26 / 26** | **19 / 22** |
| Median warning before shutdown | **12.4 days** | 16.8 days | 17.0 days | 15.3 days |
| False alerts per 1,000 running hours | **0.86** | 0.0 | 0.0 | 0.52 |
| Precision / recall / F1 | 0.974 / 0.978 / **0.976** | not found (classifier macro F1 0.848) | not found (macro F1 0.995) | not found (macro F1 0.908) |
| "Act within" date held | 75.8% (85% in the training script) | 84.8% | 88.9% | 78.9% |

Sources: `ml/reports/generator_evaluation.json`, `ml/models/<device>/metrics.json`, `data/processed/*`.

## Final model per device, and why

- **Generator: digital twin + fault classifier + calibrated part limits + "part must agree" alert rule.**
  - It beat the Isolation Forest baseline on the same test data: F1 0.976 against 0.029, and 13/13 faults caught against 5/13.
  - The alert rule cut false alerts from 3.44 to 0.86 per 1,000 h with all faults still caught.
  - Remaining life is a **survival range** ("act within" / "typically"), chosen over two regression models that jumped around or were too optimistic near shutdown. Typical error 89 h against 123.8 h for the baseline.
- **Pump, fan, AC: the same twin + classifier design.**
  - Only one model was tried for each. The design was proven on the generator first.

## The three weakest points, and what to say

1. **"None of this is real readings from your machines."**
   - The campus machines have no sensors yet.
   - We used real datasets to size and check the models: a marine engine, a university water pump, LBNL AC data and lab vibration data.
   - Everything is labelled "Hybrid" or "Simulated", and the upload page takes real readings the day sensors arrive.
2. **"Your results are only tested on simulated machines, and on real marine data the classifier mislabelled faults."**
   - The test machines were never seen in training, but they come from the same simulator.
   - On real marine data it called a coolant-pump fault "lubrication" 51% of the time.
   - That's why an alert also needs the part itself to be outside its normal range, which cut false alerts four times.
3. **"Remaining life is not very accurate."**
   - Correct: the typical estimate is off by about 89 hours on average, because shutdowns happen when an unpredictable heavy load arrives.
   - So we show a range, and the cautious date held in 75.8% of cases on unseen generators.
