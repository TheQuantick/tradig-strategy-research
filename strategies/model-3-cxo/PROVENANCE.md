# Provenance of copied files

Source: `main` at commit `3c0835fac98e232e9b3b34dbe9ad23f9db2a067b` (study 3 as frozen, plus the native follow-up `MwStudy3Native`).
The untracked data files (bars, swaps, rates) are copies too but are not listed. Files marked **verbatim** must stay byte-identical to the source; `tests/test_provenance.py` re-hashes them on every test run, and so catches an accidental edit. When a file is changed on purpose, move it to the adapted list and say what changed.
`strategies/MW-patterns-forex` is never modified.

## Adapted

| File | Source | Change |
|---|---|---|
| `java/jforex/MwStudy3Native.xml` | `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.xml` | settings export rewritten by a GUI run: `notionalUsd` 6350.0 -> 6375.0 (commit `d92ea0d`) |
| `java/tester/ref-native.sh` | `strategies/MW-patterns-forex/java/tester/ref-study3-native.sh` | renamed; log folder `outputs/study3/native` -> `outputs/native` |
| `pytest.ini` | `strategies/donchian-breakout-turtles/pytest.ini` | copied from the Donchian folder |

## Verbatim

| File | Source | sha256 |
|---|---|---|
| `analysis/__init__.py` | `strategies/MW-patterns-forex/analysis/__init__.py` | `23fb657d5e88a95c449e22728023244431185659256223a45980a8c175efcf79` |
| `analysis/bootstrap.py` | `strategies/MW-patterns-forex/analysis/bootstrap.py` | `031a4ac11b615adaed63c3dd8b26b3806da3fd5751c80bc85c4ffc85fec6b848` |
| `analysis/controls.py` | `strategies/MW-patterns-forex/analysis/controls.py` | `cd57851a38268f52c838b2de651475a9e4f3b78ab3a3f9e3f49d723d2d244f7b` |
| `analysis/decision.py` | `strategies/MW-patterns-forex/analysis/decision.py` | `b445c8a97b07ceca3c31dfe5d36434fa9495f5b212fc021c60dd5b7dfe8e8154` |
| `analysis/study.py` | `strategies/MW-patterns-forex/analysis/study.py` | `7fab620ebb4627a5abbfd796eb3986c91f9c293717c845e0265e4b7f1fe6f420` |
| `analysis/study3_run.py` | `strategies/MW-patterns-forex/analysis/study3_run.py` | `4d6520a09c912340ac3c54028c60dde76abb7b55015b2facfb90abce635d5aec` |
| `analysis/study3_ticks.py` | `strategies/MW-patterns-forex/analysis/study3_ticks.py` | `4219afa04b8d1743dd29096cca25c458bb210fffe1196668f8c6fbb3afbf049e` |
| `data/manifest.json` | `strategies/MW-patterns-forex/data/manifest.json` | `d5b542bbafa27088cfe50f7e35dd905a41b05df68532a8ac72df7d5e757a1096` |
| `docs/Mode-3-Rules.md` | `strategies/MW-patterns-forex/docs/Mode-3-Rules.md` | `fd11a4334ff63e2ea781257b7bd5a32230dd62b2ab704073827791d0bb77156e` |
| `docs/deviations-s3.md` | `strategies/MW-patterns-forex/docs/deviations-s3.md` | `3e662118ccdbb1e5f8ccb7e8b6a7121ad393deb3662cec194151ff32f097595e` |
| `docs/findings-s3.md` | `strategies/MW-patterns-forex/docs/findings-s3.md` | `5d4f2166a4c3ce2f158bbfcdf8131a8dabf2970c400ec2d67cdcc73ca1b731ae` |
| `docs/run-sheet-s3.md` | `strategies/MW-patterns-forex/docs/run-sheet-s3.md` | `d509641b2a240e9d9cbbaa9ab204a53018dfb92fdb398f49d4c8b338ddd2ea14` |
| `engine/__init__.py` | `strategies/MW-patterns-forex/engine/__init__.py` | `5d45d5bee2b7dc137e7e660c9e5b697f8a447ae496a9881bd12a2a123d8bafeb` |
| `engine/bars.py` | `strategies/MW-patterns-forex/engine/bars.py` | `bab33b633a9d58ab39f81949ff2849e05f52d426d905a0071d8ceb6fcef86b17` |
| `engine/build_bars.py` | `strategies/MW-patterns-forex/engine/build_bars.py` | `b12eab022b4e57ea598de98929dbfc34aa7a7a12c19f0acba9d40ee3b1303334` |
| `engine/costs.py` | `strategies/MW-patterns-forex/engine/costs.py` | `5ec56e602a78d2f586adfad576a33fc108f7d87b81ac8a7c6e136619b9254264` |
| `engine/execution.py` | `strategies/MW-patterns-forex/engine/execution.py` | `6eb753b1c1ee63ab62ffd57e2e3e21fa1bed42aff8875c926c3d9c1c74c10334` |
| `engine/s2.py` | `strategies/MW-patterns-forex/engine/s2.py` | `e3c8b44349843b3c8cf6fa1127653ba6717fe2afe6f64942cde53d1a13a1e266` |
| `engine/s2_daily.py` | `strategies/MW-patterns-forex/engine/s2_daily.py` | `261eedadfbb1d30848ee555513d7eb29846dd3d7241832dd430fa975bf065830` |
| `engine/s3.py` | `strategies/MW-patterns-forex/engine/s3.py` | `a020bc1d2573d8d453ec3d15e836f796ba71e66eac3fb2affbbafd5585c5584d` |
| `engine/setups.py` | `strategies/MW-patterns-forex/engine/setups.py` | `3059ad97154ab121553e2d3055c0cd862efa23bee0197482f22e7e393a1a23d8` |
| `engine/study3.py` | `strategies/MW-patterns-forex/engine/study3.py` | `a9c9bfbd506df75cd925023d7747766d256fa1c748aedb360f9c85f2adab9d0c` |
| `engine/swaps.py` | `strategies/MW-patterns-forex/engine/swaps.py` | `4be13d8cb0f0dd3b221089f97d1f1ca9561bd814bd7d30b15c8c65183262a1a8` |
| `engine/swings.py` | `strategies/MW-patterns-forex/engine/swings.py` | `5f87c454265971849bd874f06a2edf295db5c41dd5c87828e9b49d94a0dcfde9` |
| `java/jforex/MwStudy3Native.java` | `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.java` | `72ef912aa2446f44c97ceeb41cf5791fbab7cc975b7b44fcf1305eefa2e6b0ae` |
| `java/jforex/MwStudy3Native.jfx` | `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.jfx` | `d4c0520e30bc2dccfd4085bbd6abbeb32c4fbb0bd3da702b3e677035f882c22c` |
| `java/tester/HeadlessRunner.java` | `strategies/MW-patterns-forex/java/tester/HeadlessRunner.java` | `1d32d5443dd91a4c95d4b7dbda4584da3a7223265633550906f40fbe08589bc0` |
| `java/tester/run.sh` | `strategies/MW-patterns-forex/java/tester/run.sh` | `e0bf895ac88df285ec58fa492d49204afa7563c805ee1253f8c4eb1bdd138d56` |
| `outputs/s2/usdjpy/15m/daily.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/15m/daily.csv` | `01ecf227a1b4c01fc88c0285a4fe7d89077962ab7abee0168cee97b82bccf244` |
| `outputs/s2/usdjpy/15m/tests.json` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/15m/tests.json` | `30896e6d6141bf116a7f619e205e8257feb3d629015e13b73878909cbda9e62c` |
| `outputs/s2/usdjpy/15m/trades.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/15m/trades.csv` | `15b91215b1876a75a0e4501b4190bc959e8477043add99c4448741ca7c7d3045` |
| `outputs/s2/usdjpy/1d/daily.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1d/daily.csv` | `507b9b9498a7ebf2d4ca9311f37a60e777259b6514e1b397577f8cbd238c4a36` |
| `outputs/s2/usdjpy/1d/tests.json` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1d/tests.json` | `03a6fd9cbe30042a23a68920e8c1aaf3d9d17bfe2433fca479cd3c81a95c8684` |
| `outputs/s2/usdjpy/1d/trades.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1d/trades.csv` | `12a3c8c75b999dc60388a08eec167d7823bfa6d633ff98192ccf1bf1a0386998` |
| `outputs/s2/usdjpy/1h/daily.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1h/daily.csv` | `bb7446aa5b0f040ac5205ad773da0d542baa1419bf66b21e08a8bdcc7c608573` |
| `outputs/s2/usdjpy/1h/tests.json` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1h/tests.json` | `972ced4a8ac17049d3dd463673bb7d44640ccb5a2fccac7859a97d91690be017` |
| `outputs/s2/usdjpy/1h/trades.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/1h/trades.csv` | `14c5fdb8e800b33ce8168147badad52acbbecd90bd38c16fb421a1b8b6182420` |
| `outputs/s2/usdjpy/4h/daily.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/4h/daily.csv` | `9194bc399e1ee953d835513e8c4fbd474cbd493cfe1fe9f5e84c5e7f8efa43b9` |
| `outputs/s2/usdjpy/4h/tests.json` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/4h/tests.json` | `18ea0a903426c763b57c479e4ed7d9956dd3cc807c807b6c0bb0018e2d7b224b` |
| `outputs/s2/usdjpy/4h/trades.csv` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/4h/trades.csv` | `eb34bbf29e27a13c2f730143b4a5fd47a68ff63ced212c2bc1f0dfabd6615667` |
| `outputs/s2/usdjpy/decision.json` | `strategies/MW-patterns-forex/outputs/s2/usdjpy/decision.json` | `47c7793fa7fba8664ad632f7d5df618d53ceb5d152b6f1234b2bd7ab5ec71adf` |
| `tests/conftest.py` | `strategies/MW-patterns-forex/tests/conftest.py` | `921fdf729214bd602a7017abbbc94e2f08f57a7c3b75f4955812f14eb025cd57` |
| `tests/study3_state_machine.py` | `strategies/MW-patterns-forex/tests/study3_state_machine.py` | `2a0c7127561a8ae06bd3a79730d3c4de01f5f38a7e6e83561f045b7e5b7301c7` |
| `tests/study3_vectors.py` | `strategies/MW-patterns-forex/tests/study3_vectors.py` | `9c65ef5645d053450589b402be7d3abd54c29a6fa0f2a4fe630bc8df5b63bc97` |
| `tests/test_study3_engine.py` | `strategies/MW-patterns-forex/tests/test_study3_engine.py` | `2db3c741ad1c0246290937897edff8433981a93cb497cbd3ecd44813f32061b4` |
| `tests/test_study3_usdjpy.py` | `strategies/MW-patterns-forex/tests/test_study3_usdjpy.py` | `659f6b9d7476c913d81e98502e79c238d15cdcf2c04454b4fe061ab7658281b0` |
| `tests/vectors/study3/README.md` | `strategies/MW-patterns-forex/tests/vectors/study3/README.md` | `6c8c54aa441d284a9a65305ec6cf7eccaaf6dc3e6d37a17ac0344e3292f63a6a` |
| `tests/vectors/study3/atr_wilder_from_first_bar.json` | `strategies/MW-patterns-forex/tests/vectors/study3/atr_wilder_from_first_bar.json` | `3b7b153dc8f05488159e8d0193237e219fd70f0c4fdaeb94b52e7a6e71ea5ee5` |
| `tests/vectors/study3/gap_cutoff_and_skip_closes.json` | `strategies/MW-patterns-forex/tests/vectors/study3/gap_cutoff_and_skip_closes.json` | `64df8b3f28bb311a63e5c0a861edbe1264cdee5807e51ecf82bf1c86b5be0987` |
| `tests/vectors/study3/make_vectors_study3.py` | `strategies/MW-patterns-forex/tests/vectors/study3/make_vectors_study3.py` | `3cf3907749a217aa7044eea31e0f557a5f7b334b0e872ab5c7ef3444d28a3bed` |
| `tests/vectors/study3/opposite_of_short_gap_stop.json` | `strategies/MW-patterns-forex/tests/vectors/study3/opposite_of_short_gap_stop.json` | `4e9ceeecf3b2deb5cad1a52f3816166c0663fc97013a07cd34c043415b06e2f2` |
| `tests/vectors/study3/period_boundaries.json` | `strategies/MW-patterns-forex/tests/vectors/study3/period_boundaries.json` | `c0b5abdcb4383b680e4653e4516e323e44ef61c1b3079cf8c4ad251c078d4f5d` |
| `tests/vectors_util.py` | `strategies/MW-patterns-forex/tests/vectors_util.py` | `5c88bb89c23445dd467c8033d1ac62f2536ea62c36d0382cf98bda301be6d45b` |
