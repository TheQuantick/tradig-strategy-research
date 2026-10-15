# Provenance of copied files

Source: tag `mw-s1-freeze`, commit `68f9e78e5099e3b0c5ab22a123a1ab38e55dd0ab` (study 1's frozen engine, validated against Java).
Files marked **verbatim** must stay byte-identical to the tag; `tests/test_provenance.py` re-hashes them on every test run.
Adapted files are listed with what changed. `strategies/MW-patterns-forex` is never modified.

## Verbatim

| File | Source at the tag | Treatment | sha256 at the tag |
|---|---|---|---|
| `engine/__init__.py` | `strategies/MW-patterns-forex/engine/__init__.py` | verbatim | `5d45d5bee2b7dc137e7e660c9e5b697f8a447ae496a9881bd12a2a123d8bafeb` |
| `engine/swings.py` | `strategies/MW-patterns-forex/engine/swings.py` | verbatim | `5f87c454265971849bd874f06a2edf295db5c41dd5c87828e9b49d94a0dcfde9` |
| `engine/setups.py` | `strategies/MW-patterns-forex/engine/setups.py` | verbatim | `3059ad97154ab121553e2d3055c0cd862efa23bee0197482f22e7e393a1a23d8` |
| `engine/costs.py` | `strategies/MW-patterns-forex/engine/costs.py` | verbatim | `5ec56e602a78d2f586adfad576a33fc108f7d87b81ac8a7c6e136619b9254264` |
| `tests/vectors_util.py` | `strategies/MW-patterns-forex/tests/vectors_util.py` | verbatim | `9286cbf22160d6dc608c693deac9dc41ffae8e2199d34cf6d46a94242812226a` |
| `tests/vectors/.gitkeep` | `strategies/MW-patterns-forex/tests/vectors/.gitkeep` | verbatim | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `tests/vectors/README.md` | `strategies/MW-patterns-forex/tests/vectors/README.md` | verbatim | `73d87fb6ca7ad5ea0501901303c5ae2c4eaa71fd5427abec3091c08c7bf7f3d4` |
| `tests/vectors/cancel_expiry.json` | `strategies/MW-patterns-forex/tests/vectors/cancel_expiry.json` | verbatim | `89f1e4f68c3b47f833edb78b510d667c7d12c3d067ba74d7c7d8d71b41933475` |
| `tests/vectors/cancel_new_tp.json` | `strategies/MW-patterns-forex/tests/vectors/cancel_new_tp.json` | verbatim | `8141e40a42d292b8e621c7b94a831472435ad65c7fe1bbc5533420c49da8282c` |
| `tests/vectors/cancel_stop_close.json` | `strategies/MW-patterns-forex/tests/vectors/cancel_stop_close.json` | verbatim | `7d7e61361e372fcfe8adf7d8bf3e3fe99fc4cd708fd0a0b458ea8ddfcf9dfd77` |
| `tests/vectors/confirm_on_extreme_bar.json` | `strategies/MW-patterns-forex/tests/vectors/confirm_on_extreme_bar.json` | verbatim | `e83078c5e922b4d455c58c6084aa8c6fba72ac79a520d1851cb479ce69e711ff` |
| `tests/vectors/discarded_twin_setup.json` | `strategies/MW-patterns-forex/tests/vectors/discarded_twin_setup.json` | verbatim | `d266381d3c2152c8a93e574ed5e3d8af48d5433b004c636538f58025b48715f6` |
| `tests/vectors/double_bottom_basic.json` | `strategies/MW-patterns-forex/tests/vectors/double_bottom_basic.json` | verbatim | `47b5d0416a2347e53c219a69d3770a79aa551eb21a3cd4e8b634802a27c119dc` |
| `tests/vectors/equal_highs.json` | `strategies/MW-patterns-forex/tests/vectors/equal_highs.json` | verbatim | `144af3e30580d1e64e70d5746919286539912d5ea82622bb33746318d631eece` |
| `tests/vectors/expiry_default_60.json` | `strategies/MW-patterns-forex/tests/vectors/expiry_default_60.json` | verbatim | `6c5e8c9d4fb20856679352b5f78c206f63a213cbb854ad32be343e8419df4775` |
| `tests/vectors/head_and_shoulders_top.json` | `strategies/MW-patterns-forex/tests/vectors/head_and_shoulders_top.json` | verbatim | `57993480055ed71afa057882395c906be9e1c0b62a5d34447338b71e228b836e` |
| `tests/vectors/hs_head_equal_shoulder.json` | `strategies/MW-patterns-forex/tests/vectors/hs_head_equal_shoulder.json` | verbatim | `7f1f8fed920637690d9128b9db7be447fc3013e8642ee02416edb3a296e61b32` |
| `tests/vectors/hs_head_just_above.json` | `strategies/MW-patterns-forex/tests/vectors/hs_head_just_above.json` | verbatim | `6fa4a73d6b5a5219853a2589bed1e2bdcbbfeea727347e818797aa3c3c861a90` |
| `tests/vectors/inverse_head_and_shoulders.json` | `strategies/MW-patterns-forex/tests/vectors/inverse_head_and_shoulders.json` | verbatim | `3167fcd4e01fd2113607ed0aee0b034ed34642df7231c38e2e7b26ae1db11e32` |
| `tests/vectors/make_vectors.py` | `strategies/MW-patterns-forex/tests/vectors/make_vectors.py` | verbatim | `bddddff7e4b4564ebb40463b7b55d1ff863864ca7901548fc33402b84292727d` |
| `tests/vectors/multi_day_rollover.json` | `strategies/MW-patterns-forex/tests/vectors/multi_day_rollover.json` | verbatim | `859d2c35ce355e2d4056d3cbe00b976fa96e8a45346d28b5a4712278c3dfd832` |
| `tests/vectors/same_bar_reversal.json` | `strategies/MW-patterns-forex/tests/vectors/same_bar_reversal.json` | verbatim | `51095a7c95ca70d80d9530a738d9b0f6766a7c317823c9fb8471f4159f91544c` |
| `tests/vectors/short_stop_spread.json` | `strategies/MW-patterns-forex/tests/vectors/short_stop_spread.json` | verbatim | `bd4d3d967331221b96c600bb26aecb1ea7855dacf3a65ed25940bbe704b326c7` |
| `tests/vectors/sigma_theta_warmup.json` | `strategies/MW-patterns-forex/tests/vectors/sigma_theta_warmup.json` | verbatim | `a6ba519bbf98dd923aced13c92f9955b1989aff6e30841767ebb6138f0b3ee2a` |
| `tests/vectors/signal_on_activation_bar.json` | `strategies/MW-patterns-forex/tests/vectors/signal_on_activation_bar.json` | verbatim | `1a3232d665782258456bc9ccceb8ce93ddef48030bbe980968e0c052328ae117` |
| `tests/vectors/stop_gap_weekend.json` | `strategies/MW-patterns-forex/tests/vectors/stop_gap_weekend.json` | verbatim | `f0c5a58c4455070fc4357fe15ebc5d68e1f9f52af5658b04700a1e054bf193c4` |
| `tests/vectors/study_start.json` | `strategies/MW-patterns-forex/tests/vectors/study_start.json` | verbatim | `db2571bbb2127fcbed05b6ceeeec73621dd6d052e5eaef438213dec2c5df44c3` |
| `tests/vectors/time_stop_default_60.json` | `strategies/MW-patterns-forex/tests/vectors/time_stop_default_60.json` | verbatim | `638d3530fdc830fc06517e5fcbd78deaf8439913a2196c843046b1adf94b8b2b` |
| `data/swaps/AUDJPY_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/AUDJPY_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `a33eda180059001ea096d59866afba4e9c26fe34f74baf66e9eab2befb3d8c9c` |
| `data/swaps/AUDUSD_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/AUDUSD_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `d4ce8fcba03885a491c95c9a0daf050be2338818b03172aef294dd9a7d0365c0` |
| `data/swaps/EURGBP_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/EURGBP_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `c5fc4cd66f7f1a28c692c882fd7fc843dc0c6f8f7c22232051c3cd1cc2e440df` |
| `data/swaps/EURJPY_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/EURJPY_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `8f85fb831a2fe4daddd3cf4024eba3167a3975496fbfe7919b6b516835704b36` |
| `data/swaps/EURUSD_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/EURUSD_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `d59d279b873ee185a7ce71243c0f449ae6c8f6d20128212d37316850674f0f2a` |
| `data/swaps/GBPUSD_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/GBPUSD_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `b633f45c2a201173fc17e2c3335bcde74b9c6d396e76f376eafeabe42f5a556c` |
| `data/swaps/NZDJPY_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/NZDJPY_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `de62c3668f68b327f0158b7363b60dfcd558887cf50c74f27f092fb265cbecc0` |
| `data/swaps/NZDUSD_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/NZDUSD_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `d57b1ce7c44edcf52bcfb1616ff7322b744dba81e30ae1d2e9d31964805442b2` |
| `data/swaps/USDCAD_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/USDCAD_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `7fb3edfb369d4bee476dbd512edcc30753c3338d3058b5f6970395785852f177` |
| `data/swaps/USDCHF_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/USDCHF_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `62996286923c10f4e7ad2f3e817067be3c8456aee886a2b92c9987083d74b97b` |
| `data/swaps/USDJPY_swaps.parquet` | `strategies/MW-patterns-forex/data/swaps/USDJPY_swaps.parquet` (gitignored; hash from the tag's `data/manifest.json`) | verbatim | `d530868726de185ffaaf7fbee17a7eca160379fe2898266ecef3d1172af84815` |
| `java/tester/HeadlessRunner.java` | `strategies/MW-patterns-forex/java/tester/HeadlessRunner.java` | verbatim | `1d32d5443dd91a4c95d4b7dbda4584da3a7223265633550906f40fbe08589bc0` |

## Adapted

| File | Source at the tag | What changed |
|---|---|---|
| `engine/bars.py` | `engine/bars.py` | Reads per-timeframe JForex exports (`bars/{PAIR}_{TF}.parquet`) instead of aggregating 15m bars; drops bars with zero bid or ask volume and reports weekday ones; keeps `NY`, `Bars`, `COLUMNS`, `sha256` and the manifest check. |
| `engine/build_bars.py` | `engine/build_bars.py` | Accepts the 15m, 1h and 4h JForex CSV names; writes one parquet per pair and timeframe; no grid check beyond the timeframe's own. |
| `engine/s3.py` | `engine/s3.py` | Study start is a UTC instant (`STUDY_START_MS`) instead of New York time. |
| `engine/quality.py` | `engine/quality.py` | Checks per pair and timeframe on the per-timeframe bars. |

## Not copied

- `engine/execution.py`: replaced by a new module with the same step order plus the trend and gap steps (design D2).
- `engine/swaps.py`: only the swap table is needed, and `engine/costs.py` reads it.
