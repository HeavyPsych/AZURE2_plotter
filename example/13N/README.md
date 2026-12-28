# The example: ¹²C + p

A run of AZURE2 to try the app with, if you have none of your own. In **Runs**, click **Open the example**. You can also add it by hand:
the output folder is `example/13N/output`, the deck is `example/13N/13N.azr`.

It is the [13N test case of AZURE2](https://github.com/AZURE2DEV/AZURE2/tree/main/tests/13N): the compound nucleus ¹³N, made from ¹²C and a
proton. It is a calculation with the parameters that come with the test case, not a new fit.

## What is in it

| Data sets | What they are |
|---|---|
| 1, 2, 6, 7, 8 | Capture, ¹²C(p,γ)¹³N, over all angles |
| 9, 10 | Capture at 0° and 55° |
| 3, 4, 5 | Elastic scattering, ¹²C(p,p)¹²C, at 84.3°, 114.5° and 144.1° |
| 11 to 16 | Analyzing power of the elastic scattering against angle, at six energies |

There are also curves without data: capture from 0.1 to 3 MeV, and elastic scattering from 0.3 to 2.2 MeV at nine angles.

The [description by the authors of AZURE2](https://github.com/AZURE2DEV/AZURE2/blob/main/tests/13N/README.md) says where the analyzing powers
come from.

## Why some χ² are so large

The total is χ² = 336 522 for 593 points. That is not a mistake of the app: the reference of AZURE2 for this test case is 336 521. The analyzing
powers have an error of 10% of each value, so where a value is close to zero its error is too. One such point, in data set 11, gives 62% of the
total. Data set 8, with errors below 1%, gives another 28%. This makes the example a good one to find such data sets in **Results**.

## Where the files come from

- `13N.azr` and `data/` are copies of the files of AZURE2, which is distributed under the terms of the GNU General Public License v3, as this
  app is ([LICENSE](../../LICENSE)). One thing was changed, on 2026-12-28: the curves without data were added to the deck (`<segmentsTest>`).
  Four of its lines are switched off, because the deck gives target effects to the segments with those numbers.
- `output/` was calculated with AZURE2 1.0 on 2026-12-28, with menu entries 1 (with data) and 3 (without data). The χ² of
  14 data sets are those of the reference that comes with AZURE2, and the other two (12 and 16) differ by 1 in the last printed digit. The files of the external capture integrals are left out, because they are large and the app
  does not need them.
