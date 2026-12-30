# Contributing

Thanks for looking. You don't need to write code to help.

## Try it on your own solar system

This is the most useful thing right now. The kit was tested on homes in the UK and the Netherlands, with losses I added myself. I don't know yet how well it does on real faults or in other countries.

1. [Install the kit](README.md#install) and run `solar-kit check` on your own file.
2. Fill in the [results form](https://github.com/AliHaider5577/solar-ai-kit/issues/new?template=result.yml).

"It found nothing", "it was wrong" and "I couldn't get it to run" are all useful answers.

**Before you post, remove private details.** Issues are public. Don't post your address, your coordinates or your production file. The kit prints the name of your file, so check that too. A screenshot can also show these things.

**Stay safe.** A finding is a reason to look, not proof of a fault. Don't climb on the roof or open an inverter to check one. That's a job for an installer.

## Report a problem

[Open an issue](https://github.com/AliHaider5577/solar-ai-kit/issues/new/choose) with the command you ran (without your coordinates), what happened, what you expected, and the output of `solar-kit --version`.

If the kit can't read your file, the column names and two or three made-up rows in the same format are enough.

## Change the code

For anything bigger than a small fix, please open an issue first, so you don't do work that doesn't fit.

```bash
git clone https://github.com/AliHaider5577/solar-ai-kit.git && cd solar-ai-kit
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest
```

- Add a test for what you change.
- Code decides what is a loss. AI may only explain it.
- If you change how losses are found, say how the results in [docs/RESULTS.md](docs/RESULTS.md) change, also when they get worse.
- If AI helped you write the code, that's fine. Say so, and check it yourself first.

By contributing you agree that your work is published under the [MIT licence](LICENSE).
