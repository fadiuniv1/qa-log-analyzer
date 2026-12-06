# QA Log Analyzer

A lightweight command-line tool for quickly analyzing log files. It helps QA engineers, developers, and support teams surface errors, summarize severity levels, and group similar messages to reduce noise.

## Features

- Count occurrences of a keyword (default: ERROR)
- Regex, case-insensitive, and whole-word keyword search
- Generate a severity summary (custom levels supported)
- Group similar log messages (Top-N with optional minimum count)
- File stats (total, empty, unique lines)
- Time-range filtering with timestamps (since/until)
- JSON output and JSON schema output for CI ingestion
- Configurable summary exit codes
- Output format presets (text, json, table)
- UTF-8 tolerant log reading, including gzipped logs (`app.log.1.gz`)
- Simple, fast, dependency-free

## Quick start

```bash
python analyzer.py sample.log
```

## Usage

### Count a keyword

```bash
python analyzer.py sample.log --keyword WARNING
```

### Whole-word keyword match

```bash
python analyzer.py sample.log --keyword ERROR --whole-word
```

### Regex keyword search (case-insensitive)

```bash
python analyzer.py sample.log --keyword "error|failed" --regex --ignore-case
```

### Severity summary

```bash
python analyzer.py sample.log --summary
```

Custom levels:

```bash
python analyzer.py sample.log --summary --levels WARN,INFO
```

Custom exit codes:

```bash
python analyzer.py sample.log --summary --exit-codes ERROR=1,CRITICAL=3
```

### JSON output

```bash
python analyzer.py sample.log --summary --json
```

Format presets:

```bash
python analyzer.py sample.log --summary --format table
python analyzer.py sample.log --keyword ERROR --format json
```

`--format` and `--json` cannot be combined.

### Group similar messages

Reduce log noise by grouping repeated or similar messages. Normalization removes timestamps, numbers, UUIDs, hex values, and paths so patterns become clear.

```bash
python analyzer.py sample.log --group
python analyzer.py sample.log --group --top 5
python analyzer.py sample.log --group --min-count 3
```

### File stats

```bash
python analyzer.py sample.log --stats
```

### Time-range filtering

```bash
python analyzer.py sample.log --summary --since "2026-02-17T00:00:00" --until "2026-02-17T23:59:59"
python analyzer.py sample.log --keyword ERROR --since "2026-02-17" --include-untimestamped
```

### JSON schema output

```bash
python analyzer.py sample.log --summary --schema
python analyzer.py sample.log --group --schema
```

## Use in CI

The summary command returns a non-zero status when ERROR or CRITICAL lines are present, so it can gate a build on its own:

```bash
python analyzer.py build.log --summary --format json > report.json
```

Use `--exit-codes` to choose which levels fail the job and with which status:

```bash
python analyzer.py build.log --summary --exit-codes ERROR=1,CRITICAL=3
```

Exit codes must be between 0 and 255 and must name a level included in the summary. Status `2` is reserved for invalid arguments or unreadable input; any other configured status comes only from matched log levels.

## Shell completion (optional)

Version 0.2.0 can generate tab-completion scripts using [shtab](https://github.com/tqdm/shtab) by Casper da Costa-Luis (@casperdcl). The analyzer itself has no runtime dependencies; install shtab only if you want completion:

```bash
pip install shtab
python analyzer.py --print-completion bash > ~/.bash_completion/log-analyzer
source ~/.bash_completion/log-analyzer
```

Supported shells are shown by `--print-completion --help`. File paths are completed for the logfile argument, and `--format` completes from its preset choices. Without shtab installed, the flag prints an installation hint. Use `--version` to check the installed version.

## Run tests

```bash
python -m pytest -v
```

## Notes

- The tool reads logs using UTF-8 and ignores invalid characters.
- Use `-` as the logfile to read from stdin.
- `sample.log` is included as a small example file.

## License

MIT. See `LICENSE`.

