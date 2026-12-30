# Solar AI Kit

*The third kit of [AI Kits by Ali](https://learnaiwithali.com/ai-kits/): AI toolkits that publish their accuracy and cost.*

**Full write-up:** [learnaiwithali.com/projects/solar-ai-kit](https://learnaiwithali.com/projects/solar-ai-kit/)

Are your solar panels giving you what the sun allowed? This kit reads the file from your inverter, compares it with sunlight measured from space, and tells you what is lost, since when, and what it cost.

It learns what is normal for **your** roof from its own past year, on your own computer. Code makes every decision. An AI assistant or your own AI key is optional, for plain words.

## Does it work?

Tested on real homes that were not used to build it, in the UK and the Netherlands. A loss of 20% was hidden in their real production:

| 20% of production lost | Found in 4 weeks | in 8 weeks | in 12 weeks | False or unexplained alerts per home |
| --- | --- | --- | --- | --- |
| **Solar AI Kit**, Netherlands | **58%** | **77%** | **94%** | about one in 4 to 5 years |
| Same weeks last year*, Netherlands | 9% | 27% | 43% | about one in 3 years |
| **Solar AI Kit**, UK | **79%** | **92%** | **94%** | about one in 6 years |
| Same weeks last year*, UK | 6% | 16% | 23% | about one in 2 years |

It also finds the day the loss began, usually to within a day or two, and its size to within about 5 points. **Small losses are hard:** a 10% loss is found within 12 weeks in 39% (Netherlands) to 69% (UK) of homes. All numbers, also the bad ones: [docs/RESULTS.md](https://github.com/AliHaider5577/solar-ai-kit/blob/main/docs/RESULTS.md).

*\*An alert when four weeks are 30% (Netherlands) or 40% (UK) below the same weeks a year before. A stricter limit gives fewer alerts but finds almost nothing.*

> Status: early version (0.2).

**Do you have solar panels?** [Try the kit on your own roof and tell me what it found](https://github.com/AliHaider5577/solar-ai-kit/issues/new?template=result.yml). Bad results help too.

## Install

Needs Python 3.10 or newer.

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install solar-ai-kit
```

It is small: it needs only numpy and certifi.

## Use

Try it on a real home:

```bash
curl -LO https://raw.githubusercontent.com/AliHaider5577/solar-ai-kit/main/examples/home.csv
solar-kit check home.csv --place 52.6,-0.27 --panels 3.92,30,265 \
  --unit wh --timezone UTC --price 0.25 --currency GBP --out report
```

```
1 finding: about 1,082 kWh lost, 270.39 GBP
  Since 2022-04-27: about 25% less than normal. Made 3,311 kWh, normal is 4,393 kWh, lost 1,082 kWh, 270.39 GBP. Still going
```

![Production per week of a real home against what is normal for it: from April 2022 the gap grows](https://raw.githubusercontent.com/AliHaider5577/solar-ai-kit/main/docs/example.png)

`report` then holds `report.html` with a chart, `findings.csv` for spreadsheets and `results.json` for programs.

**Your own system** needs three things:

1. **A file** with a time column and a production column, hourly or more often, for at least 8 months, better more than a year. You can give several files at once, for example one per month. Daily totals are not enough.
2. **The place**: latitude and longitude, for example `--place 45.46,9.19`.
3. **The panels**: size in kWp, tilt in degrees and direction, for example `--panels 4.2,35,S`. For an east-west roof, give it twice: `--panels 2.1,20,E --panels 2.1,20,W`.

| Option | What it does |
| --- | --- |
| `--unit` | `kwh` or `wh` per step (default `kwh`), `kw` or `w` for power, `total` for a counter that only goes up, `today` for a counter that starts again every day |
| `--timezone Europe/Rome` | Time zone of the times in the file |
| `--column` | Name of the production column, if there is more than one |
| `--price 0.25` | What one kWh is worth to you, to show the money |
| `--since 2026-12-01` | Only show findings that reach this date or later, for a weekly check |
| `--strictness` | `sensitive` finds more and gives more false alarms, `careful` the opposite |
| `--sunlight` | `satellite` or `nasa`, see below (default: the satellite where it reaches) |
| `--json` | Short output for programs |
| `--strict` | Exit code 1 if there is a finding |

## What to check first

```bash
solar-kit facts FILES --place 45.46,9.19 --panels 4.2,35,S --timezone Europe/Rome
```

`facts` adds what can be measured about each loss: whether it is bigger in the morning, at midday or in the afternoon, in clear sun or under clouds, whether it came suddenly or grows, and whether the output stops or is cut off at one level. From that it suggests what to look at: part of the panels, shade, dirt, an inverter that stops, or a limit. Still no AI.

We added five typical problems to 48 real UK homes. The first suggestion was the right one in 194 of 208 cases. These were clean, made-up problems; real ones are messier. Slow dirt is the hardest: it was first in 31 of 43.

## With your AI assistant

```bash
solar-kit skills
```

This adds two skills to the project folder, for Claude Code and Codex: **solar-check** runs the check and reports it, **solar-explain** answers "why could this be, and what do I tell the installer?" The assistant never reads the long production file, which saves tokens.

## With your own AI key

Put one key into a file named `.env`, as in [.env.example](https://github.com/AliHaider5577/solar-ai-kit/blob/main/.env.example) (Gemini, OpenAI or Claude), and use `explain` like `facts`:

```bash
solar-kit explain FILES --place 45.46,9.19 --panels 4.2,35,S --timezone Europe/Rome
```

- It shows the highest possible cost and asks before it sends anything. The same question is never paid twice. `solar-kit usage` shows what you really used.
- Only the measured facts are sent: dates, percent, kWh and pattern. Not your readings, place, file name or money. If you add `--notes system.md` with your own notes, those are sent too.
- The AI can only choose among the checks that fit the measurements, and the kit shows them word for word. Text with a number that was not measured is thrown away, and so is a sentence that calls a cause certain or impossible.
- `--provider local --url ...` uses a model on your own computer.

Tested live: the command line, the skill in Claude Code, and Gemini (one finding: 722 tokens, $0.0003). Codex was not tested. OpenAI, Claude by API key and local models were tested against a stand-in server only.

## Where the sunlight comes from

| | Satellite (default) | NASA |
| --- | --- | --- |
| Reaches | Europe, Africa, east of South America | The whole world |
| How recent | About 2 days behind | **About 3 months behind** |
| Detail | 5 km | 100 km, so it misses more |
| Terms | Free for **non-commercial** use, up to a daily limit | Free |

So outside Europe and Africa the kit can only look back, not at the last weeks. No key or account is needed.

**Privacy:** your readings never leave your computer. To get the sunlight, the kit sends only a rough place: rounded to about 5 km for the satellite, and the middle of a 100 km square for NASA, which also gives the air temperature. The data is kept in `.solar-kit`, so it is asked only once.

## Good to know

- **It finds changes.** A problem that was always there looks normal. That is why the report also compares your system with the homes in our test.
- **A finding is a reason to look, not proof of a fault.** Dirt, snow, new shade, a limit set by the grid company or work on the roof can look the same. The kit cannot see the cause.
- **The losses in the test were made by us.** We found no open data with real, marked faults, so nobody can say yet how well it does on those.
- Tested only on homes in the UK and the Netherlands. Sunnier places should be easier, but that is not measured.
- If the inverter writes nothing at all while it is off, those days count as "no readings", not as a loss. The report says how many there are.
- Nearby systems are a very good comparison too, if you have their data. This kit is for people who don't.

## How it works

The kit works out where the sun was in every hour and how much of the measured sunlight fell on your panels. From the past year it learns which share your roof really turns into electricity for each part of the sky, separately for direct sun and cloudy light. That covers shade from a tree or chimney. Every week it then compares the last 4 and 12 weeks with that normal. When production is too low, it looks for the day the loss began and follows it until it ends. The same file and sunlight always give the same answer.

The test code is in [benchmarks](https://github.com/AliHaider5577/solar-ai-kit/tree/main/benchmarks). The data of the homes is not included.

## Develop

```bash
git clone https://github.com/AliHaider5577/solar-ai-kit.git && cd solar-ai-kit
pip install -e ".[dev]"
ruff check . && pytest
```

## Author

Built by [Ali Haider](https://learnaiwithali.com), with AI assistance.

## Licence and sources

The code is MIT. The data has its own terms:

- `examples/home.csv` and the UK test: [Open Climate Fix, uk_pv](https://huggingface.co/datasets/openclimatefix/uk_pv), CC BY 4.0. The example is one system, changed from half-hours to hours.
- Dutch test: [Visser, Elsinga, AlSkaif and van Sark, 2022](https://doi.org/10.5281/zenodo.10953360), CC BY 4.0.
- Sunlight: EUMETSAT CM SAF SARAH3 through [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), and the NASA Langley Research Center [POWER](https://power.larc.nasa.gov/) project.
