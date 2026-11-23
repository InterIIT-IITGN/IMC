# Final 500-session test: every teammate bot, slow and fast builds

Generated 2026-11-20 11:36. Chunks of 100 sessions; seeds 123000+. Synthetic = generator fitted on intervals 1-150, 400 intervals. Holdout = real intervals 151-289 (139 intervals). Every bot has the TRAIN roster as its prior; mixed6 rival crowd, war x4 field.


## fast builds, synth: 500 sessions

| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | paired vs kalp_final (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | +11.8k | 1.4k | 34% | -78.3k | 1,190 | 3.48M | 2% |  |
| harsh | +11.5k | 1.4k | 36% | -90.8k | 1,155 | 3.35M | 1% | -0.3k (-0.6) |
| akshit | +31.3k | 1.1k | 7% | -37.0k | 1,947 | 5.39M | 31% | +19.5k (+25.4) |
| bhavay | +31.8k | 1.1k | 7% | -28.3k | 1,914 | 5.34M | 30% | +19.9k (+25.1) |
| bhavay_close | +31.2k | 1.0k | 6% | -27.8k | 1,896 | 5.25M | 24% | +19.4k (+24.9) |
| sayeed_new | +12.2k | 1.3k | 33% | -79.4k | 1,090 | 3.09M | 0% | +0.4k (+0.6) |
| sayeed_old | +12.7k | 1.6k | 34% | -104.3k | 1,134 | 3.36M | 11% | +0.8k (+1.1) |
| raj_v1 | -27.2k | 1.6k | 78% | -154.0k | 622 | 2.46M | 0% | -39.1k (-35.1) |
| raj_kA_end | -26.4k | 1.6k | 76% | -157.9k | 648 | 2.53M | 0% | -38.2k (-33.6) |

Close timing (bhavay_close - bhavay, same sessions, both in the arena): -554 PnL (se 571, t -1.0); fills -17, notional -0.088M.

## fast builds, holdout: 500 sessions

| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | paired vs kalp_final (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | -22.9k | 0.2k | 100% | -34.3k | 173 | 0.36M | 0% |  |
| harsh | -21.9k | 0.2k | 100% | -35.5k | 219 | 0.39M | 0% | +1.0k (+3.4) |
| akshit | -10.6k | 0.2k | 98% | -20.6k | 376 | 0.68M | 36% | +12.3k (+41.8) |
| bhavay | -11.2k | 0.2k | 99% | -22.2k | 352 | 0.62M | 34% | +11.7k (+41.1) |
| bhavay_close | -12.1k | 0.2k | 98% | -23.4k | 361 | 0.64M | 26% | +10.8k (+37.6) |
| sayeed_new | -22.9k | 0.2k | 100% | -36.1k | 232 | 0.44M | 0% | +0.0k (+0.2) |
| sayeed_old | -19.1k | 0.3k | 100% | -36.6k | 224 | 0.50M | 3% | +3.8k (+10.7) |
| raj_v1 | -52.2k | 0.5k | 100% | -82.9k | 263 | 0.94M | 0% | -29.3k (-59.0) |
| raj_kA_end | -49.3k | 0.5k | 100% | -75.6k | 301 | 1.01M | 0% | -26.4k (-52.3) |

Close timing (bhavay_close - bhavay, same sessions, both in the arena): -877 PnL (se 318, t -2.8); fills +9, notional +0.022M.

## slow builds, synth: 300 sessions

| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | paired vs kalp_final (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | +11.9k | 1.9k | 37% | -78.3k | 1,170 | 3.43M | 2% |  |
| harsh | +11.4k | 1.9k | 38% | -90.8k | 1,160 | 3.36M | 0% | -0.5k (-0.7) |
| akshit | +31.9k | 1.5k | 7% | -37.0k | 1,976 | 5.49M | 29% | +20.0k (+19.7) |
| bhavay | +31.9k | 1.4k | 8% | -21.8k | 1,911 | 5.35M | 27% | +19.9k (+18.5) |
| bhavay_close | +32.1k | 1.4k | 5% | -27.8k | 1,932 | 5.37M | 27% | +20.2k (+18.9) |
| sayeed_new | +13.0k | 1.8k | 34% | -79.4k | 1,099 | 3.13M | 0% | +1.1k (+1.4) |
| sayeed_old | +12.4k | 2.2k | 35% | -104.3k | 1,136 | 3.39M | 14% | +0.5k (+0.5) |
| raj_v1 | -28.0k | 2.1k | 80% | -154.0k | 633 | 2.50M | 0% | -39.9k (-27.2) |
| raj_kA_end | -27.1k | 2.2k | 75% | -157.9k | 652 | 2.53M | 0% | -39.0k (-25.4) |

Close timing (bhavay_close - bhavay, same sessions, both in the arena): +224 PnL (se 725, t +0.3); fills +21, notional +0.018M.

## slow builds, holdout: 300 sessions

| bot | mean PnL | se | losing | worst | fills | notional | 1st on PnL | paired vs kalp_final (t) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| kalp_final | -22.9k | 0.3k | 100% | -34.3k | 172 | 0.36M | 0% |  |
| harsh | -22.1k | 0.3k | 100% | -35.5k | 219 | 0.39M | 0% | +0.8k (+2.0) |
| akshit | -10.8k | 0.3k | 98% | -20.6k | 372 | 0.67M | 32% | +12.1k (+31.7) |
| bhavay | -11.1k | 0.3k | 99% | -20.6k | 354 | 0.62M | 35% | +11.8k (+31.9) |
| bhavay_close | -11.9k | 0.3k | 98% | -23.4k | 369 | 0.66M | 28% | +10.9k (+28.7) |
| sayeed_new | -23.0k | 0.2k | 100% | -36.1k | 231 | 0.44M | 0% | -0.1k (-0.3) |
| sayeed_old | -19.0k | 0.4k | 100% | -36.6k | 221 | 0.49M | 5% | +3.9k (+8.3) |
| raj_v1 | -51.3k | 0.6k | 100% | -79.0k | 264 | 0.94M | 0% | -28.4k (-44.0) |
| raj_kA_end | -49.5k | 0.7k | 100% | -75.3k | 302 | 1.02M | 0% | -26.6k (-39.4) |

Close timing (bhavay_close - bhavay, same sessions, both in the arena): -849 PnL (se 416, t -2.0); fills +15, notional +0.038M.

## Slow vs fast builds (same seeds; outputs should be identical)

- synth: 300 common sessions; largest absolute difference in PnL / fills / notional over all bots: 0
- holdout: 300 common sessions; largest absolute difference in PnL / fills / notional over all bots: 0
