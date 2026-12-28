# Results

All numbers come from `benchmarks/results.py`, which runs the finished kit.

## The test

- **UK:** homes from Open Climate Fix, uk_pv, 2021 to 2023. 128 homes in some areas (50 of them for the satellite) were used to build the kit and set its limits. The numbers below are from homes in **other areas**.
- **Netherlands:** 174 homes in Utrecht, 2014 to 2017. Nothing was built or set with them.
- A loss of a known size was added to the real production from a random day after the first year. It counts as found when the kit first notices a new loss within 4, 8 or 12 weeks.
- "Alerts per home and year" were counted on the same homes **without** added losses. Some of them may be real problems: nobody marked real faults in this data.
- Homes with too few readings around the chosen day, or with another alert within 12 weeks of it, were left out of the loss test. So the number of homes differs a little between methods.
- "Same weeks last year" is the rule many people use: the last 28 days against the same days a year before, with an alert at 30%, 40% or 50% less.

## Losses that start in one day

**Found within 4 weeks**

| | Homes | Alerts per home and year | 10% loss | 15% loss | 20% loss | 30% loss | 50% loss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UK, satellite | 48 | 0.17 | 15% | 58% | 79% | 94% | 98% |
| UK, NASA | 113 | 0.22 | 5% | 26% | 57% | 88% | 96% |
| UK, 'same weeks last year' -30% | 83 | 1.08 | 2% | 10% | 17% | 41% | 80% |
| UK, 'same weeks last year' -40% | 109 | 0.58 | 0% | 3% | 6% | 16% | 62% |
| UK, 'same weeks last year' -50% | 125 | 0.34 | 2% | 2% | 2% | 2% | 34% |
| Netherlands, satellite | 107 | 0.22 | 14% | 39% | 58% | 72% | 85% |
| Netherlands, NASA | 107 | 0.33 | 12% | 25% | 50% | 75% | 84% |
| Netherlands, 'same weeks last year' -30% | 110 | 0.32 | 4% | 7% | 9% | 20% | 48% |
| Netherlands, 'same weeks last year' -40% | 119 | 0.15 | 0% | 1% | 2% | 9% | 35% |
| Netherlands, 'same weeks last year' -50% | 121 | 0.10 | 0% | 0% | 0% | 0% | 16% |

**Found within 8 weeks**

| | Homes | Alerts per home and year | 10% loss | 15% loss | 20% loss | 30% loss | 50% loss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UK, satellite | 48 | 0.17 | 42% | 81% | 92% | 98% | 98% |
| UK, NASA | 113 | 0.22 | 15% | 60% | 85% | 95% | 96% |
| UK, 'same weeks last year' -30% | 83 | 1.08 | 11% | 26% | 36% | 75% | 93% |
| UK, 'same weeks last year' -40% | 109 | 0.58 | 2% | 8% | 16% | 41% | 93% |
| UK, 'same weeks last year' -50% | 125 | 0.34 | 2% | 3% | 4% | 13% | 82% |
| Netherlands, satellite | 107 | 0.22 | 27% | 64% | 77% | 89% | 91% |
| Netherlands, NASA | 107 | 0.33 | 24% | 44% | 70% | 84% | 90% |
| Netherlands, 'same weeks last year' -30% | 110 | 0.32 | 9% | 19% | 27% | 47% | 64% |
| Netherlands, 'same weeks last year' -40% | 119 | 0.15 | 0% | 1% | 8% | 27% | 63% |
| Netherlands, 'same weeks last year' -50% | 121 | 0.10 | 0% | 0% | 0% | 2% | 47% |

**Found within 12 weeks**

| | Homes | Alerts per home and year | 10% loss | 15% loss | 20% loss | 30% loss | 50% loss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UK, satellite | 48 | 0.17 | 69% | 92% | 94% | 98% | 98% |
| UK, NASA | 113 | 0.22 | 31% | 80% | 92% | 96% | 96% |
| UK, 'same weeks last year' -30% | 83 | 1.08 | 13% | 39% | 53% | 87% | 94% |
| UK, 'same weeks last year' -40% | 109 | 0.58 | 6% | 13% | 23% | 54% | 95% |
| UK, 'same weeks last year' -50% | 125 | 0.34 | 2% | 6% | 8% | 21% | 91% |
| Netherlands, satellite | 107 | 0.22 | 39% | 85% | 94% | 99% | 99% |
| Netherlands, NASA | 107 | 0.33 | 36% | 71% | 86% | 96% | 98% |
| Netherlands, 'same weeks last year' -30% | 110 | 0.32 | 13% | 29% | 43% | 68% | 80% |
| Netherlands, 'same weeks last year' -40% | 119 | 0.15 | 0% | 5% | 15% | 40% | 80% |
| Netherlands, 'same weeks last year' -50% | 121 | 0.10 | 0% | 0% | 0% | 6% | 69% |


## Other kinds of loss

A morning loss of 20% is only about 10% of the whole day, so it is harder to find.

**A loss that grows slowly over 12 weeks, like dirt, found within 12 weeks**

| | Homes | Alerts per home and year | 10% loss | 15% loss | 20% loss | 30% loss | 50% loss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UK, satellite | 48 | 0.17 | 4% | 48% | 75% | 92% | 96% |
| UK, NASA | 113 | 0.22 | 13% | 22% | 41% | 80% | 95% |
| Netherlands, satellite | 107 | 0.22 | 10% | 33% | 66% | 86% | 96% |
| Netherlands, NASA | 107 | 0.33 | 20% | 35% | 48% | 72% | 94% |

**A loss only in the morning, like new shade in the east, found within 12 weeks**

| | Homes | Alerts per home and year | 10% loss | 15% loss | 20% loss | 30% loss | 50% loss |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UK, satellite | 48 | 0.17 | 2% | 23% | 52% | 88% | 96% |
| UK, NASA | 113 | 0.22 | 8% | 17% | 34% | 74% | 93% |
| Netherlands, satellite | 107 | 0.22 | 8% | 26% | 48% | 87% | 96% |
| Netherlands, NASA | 107 | 0.33 | 23% | 31% | 42% | 69% | 91% |

## Date and size

For losses of 20% found within 12 weeks:

| | First day, usual error | Size, middle 80% of homes |
| --- | --- | --- |
| UK, satellite | 0 days | 0.5 points too small to 4.0 too big |
| UK, NASA | 1 day | 1.4 too small to 4.4 too big |
| Netherlands, satellite | 1 day | 0.7 too small to 5.4 too big |
| Netherlands, NASA | 2.5 days | 1.7 too small to 7.6 too big |

The size is usually 1 to 3 points too big, because a loss is noticed sooner when the roof was already a little low.

## Does the first suggestion fit?

`benchmarks/kinds.py` adds five typical problems to the 48 UK homes for the satellite and asks the kit 16 weeks later. Cases that were not found as a loss are not counted.

| Problem added | Cases | First suggestion right | In the list |
| --- | --- | --- | --- |
| One of three strings stops | 43 | 42 | 43 |
| Morning shade | 36 | 36 | 36 |
| Inverter stops for hours at a time | 43 | 43 | 43 |
| Output limited to half | 43 | 42 | 43 |
| Dirt that grows to 30% in 12 weeks | 43 | 31 | 43 |

The rules were written while looking at the Dutch homes. The problems are simple and made by us, so expect less on real ones.

## What to keep in mind

- **The losses were made by us.** There is no number for real faults or for their causes.
- **The final test was run twice.** After the first run, alerts in winter were too many (0.26 to 0.39 per home and year). The kit then learned direct sun and cloudy light separately. That change was chosen and set on the tuning homes only, and brought 0.17 to 0.33. One mistake in the end date of repaired losses was fixed at the same time.
- An early test compared the method with neighbours. Five nearby systems together with last year's data were as good as this kit, or better. Most owners do not have that data.
- Only two countries with much cloud. No homes in sunny or snowy countries, and no large solar parks.
