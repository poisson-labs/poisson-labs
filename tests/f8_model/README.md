# F8's tests: the chat's model

These tests hold the lab's model access, `poisson_labs.model`: the default open model through
Ollama, any model API, the modes and `/model`, and the two calls a model answers (ROUTE and
WORD). The checks are numbered F8.1 to F8.27. There is no product code here.

When a test and the code disagree, find out which is wrong. Never bend a test to fit.

No test calls a real model, a real Ollama or a real provider, pulls a model, spends, or reaches
the network. Ollama and the providers are stood in by servers on ports of this machine. A call
to any other address is refused and written down, and so is every attempt to start a program.

## Run them

    PYTHONPATH="$PWD/src" python -m pytest tests/f8_model

One Python at a time, 3.11 to 3.13. macOS or Linux. A run takes about five minutes: three tests
wait out the lab's own limits (60 s with no progress in a pull, 20 s for ROUTE, 30 s for WORD).

| needs | tested with |
|---|---|
| `pytest` | 9.2.0 |
| `anthropic`, the official package (the extra `poisson-labs[anthropic]`) | 2.14.0 |
| `openai`, the official package (the extra `poisson-labs[openai]`) | 3.59.0 |
| `trustme`, for the stand-in providers' certificate | 1.2.1 |
| `poisson-graph` (the chat's `/downstream` asks F7) | 0.1.0 |
| `mcp` (`/doctor` reads its installed version) | 2.3.0 |
| `git` on PATH, and the sandbox's maker: `examples/downstream-sandbox/make_sandbox.py`, or `POISSON_SANDBOX_MAKER` | |
| the chat and the words (`poisson_labs.chat`, `poisson_labs.words`) | for `test_f8_lab.py` and for F5's glossary |

The two provider packages are used as they are. Their requests are read off the wire.

## What `poisson_labs.model` must offer

Objects are frozen and built with keywords.

- **Its names:** `DEFAULT_TAG`, `DEFAULT_BYTES`, `DEFAULT_MODEL_LAYER`, `DEFAULT_MANIFEST`,
  `OLLAMA_ADDRESS`, `PULL_MARGIN_BYTES`, `ROUTE_SECONDS`, `WORD_SECONDS`, `KEY_VARIABLES`;
  `Choice`, `Usage`, `RouteRequest`, `RouteResult`, `WordRequest`, `WordResult`, `Model`;
  `choose(*, environ, state_dir)`, `route_system_text(commands, glossary)`,
  `word_system_text(glossary)`, `cost_line(usage, choice, prices)`.
- **The four names the chat calls** (see `tests/f4_chat/README.md`), each called with the
  keywords `environ` and `state_dir`:
  - `first_run_step() -> Step`: the first-run step's three lines, then its question, or a
    state's line in place of the question, with no question. The header `setup · the model` is
    the chat's.
  - `command(args) -> Step`: `/model` and its forms; `args` are the words typed after it.
  - `doctor_lines() -> tuple[str, ...]`: the model's three lines in `/doctor`.
  - `home_line() -> str`: the home prompt's model line.
  - `Step` holds `lines` (a tuple of single lines, printed as they are), `question` (a `[y/N]`
    question, or `None`) and `yes` (a callable, or `None`). The chat calls `yes()` when a `y`
    is typed at a terminal and never otherwise. It starts the pull in the background, comes
    back at once, and returns the lines to print.
- **A fifth name:** `download(*, environ, state_dir) -> Download`, with `lines` (lines to print
  now, each handed out once: `… is ready …`, `the pull stopped at …`, the line for a model whose
  digest differs, the not-enough-space line for another model), and `pct` and `size` (`40`,
  `"2.5 GB"`) while a download is under way, `None` otherwise. It is how the chat learns that a
  pull ended, and what F5's still-downloading line is filled from.
- **The fields of the objects passed in** (matching the chat's stand-in, which takes any
  keywords):
  - `Command`: `name` (with its slash: `/downstream`), `forms` (a tuple of the forms a model may
    use, each whole: `/downstream --file PATH`), `line` (its one line in the menu).
  - `LastAnswer`: `kind`, `label`, `names` (a tuple; F8 sends at most 40, each at most 80
    characters).
  - `RouteResult.command` carries its slash, or is `none`; then `args` is `()`.
- **`environ` is read when a call is made**, not copied at `choose`: the tests hand over
  `os.environ` itself and change a key between two calls.
- **`state_dir` holds `model.json`** directly: `$XDG_STATE_HOME/poisson-labs`.
- **The price table** is `poisson_labs/model/prices.toml`, rows under `[[price]]` with
  `provider`, `model`, `input_usd_per_mtok`, `output_usd_per_mtok`, `as_of` (a TOML date) and
  `source` (an `https://` address), and optionally the cache and long-prompt rates.
  `cost_line`'s `prices` is that list of rows, read with `tomllib` and `parse_float=Decimal`.
  Its date is printed as `2026-11-20`.
- **The inserted lines of the two prompts:** one line a command,
  `NAME: its one line. Forms: form | form`; one line a glossary word, `word: what it names`
  and, where F5 gives one, ` (never: …)`.
- **A model's request** holds the question, the commands or the tool's lines, and the data
  given, and nothing else. The data is JSON between `<data>` and `</data>`, which the user text
  ends with; nothing in it can close the block.
- **The schema sent.** An API request's schema may leave out only the limits a provider's
  structured output refuses (`maxLength`, `maxItems`, `minItems`); the lab checks every reply
  against the whole schema. Ollama gets the whole schema.
- **The output cap.** `api openai` sends `max_completion_tokens: 1024` and no `max_tokens`; an
  OpenAI-compatible address gets `max_tokens: 1024`; Anthropic keeps `max_tokens: 1024`.
- `route` and `word` give `none` and no sentences back for anything that goes wrong (the tests
  also take a raised exception that holds no key and nothing of the model's as the same).

## What some checks cover

- **F8.15**: `/downstream`, `/learn`, `/help` and `/exit` print byte for byte the same in the
  three modes; `/doctor` prints the same but for F8's three lines; `/model` is left to F8.17;
  none of the six sends a model request.
- **F8.22**: no test here checks a one-time code in a request; the rest of F8.22 is held.
- **F8.27**: WORD's first rule line says to use no numbers. `test_f8_no_numbers.py` holds it,
  and `f8_no_numbers.py` takes out of the run the seven F8.20 tests that held the earlier rule
  line.

## How they work

- **In pytest's own process**, for everything that calls `poisson_labs.model` directly. Each
  test has a box (`f8_support.Box`): a home folder, a state folder, a PATH folder holding an
  `ollama` that writes a file if anything runs it, three stand-in servers, and the watch
  (`f8_guard.py`). The environment is patched and handed over as `os.environ`.
- **The watch** is an audit hook and three replaced functions. It refuses every program start
  and every connection that is not to a listed port of this machine; it answers a lookup of
  `api.anthropic.com` or `api.openai.com` with the stand-in's port and refuses every other
  name; it says how much space is free and writes down which path was asked; it says whether
  `/Applications/Ollama.app` is there. `uname -p` and `file -b`, which Python's own `platform`
  module starts when a provider's package asks it about the machine, are refused and not
  counted.
- **The stand-in servers** (`f8_support.Fake`): Ollama's four calls (`/api/version`,
  `/api/tags`, `/api/pull` as a stream a test scripts, `/api/chat`), the Messages API and chat
  completions. The providers' stand-in is behind TLS with a certificate under an authority of
  the tests' own, which the box names in `SSL_CERT_FILE`; that is how the packages come to
  trust it, and nothing else. A stand-in can answer, hold a connection and say nothing, or send
  the head of a reply and stop.
- **After every test that has a box**, what must hold in every scene is checked
  (`Box.problems`): no program was started and `ollama` was never run (F8.5); nothing left this
  machine (F8.4); `qwen3:4b` was named alone in no request and no file (F8.1); a key reached
  only its own provider, in a header, and is in no file (F8.10, F8.11); Ollama was asked only
  its four calls and a provider only the two model calls (F8.19).
- **In a child process** (`Box.child`, with `f8_site/sitecustomize.py`), for what must be seen
  from outside: which modules were loaded, and an extra that is not installed.
- **The lab run whole** (`test_f8_lab.py`): `poisson` in a child process with its chat, its
  words and its model access, in a copy of the sandbox, in script mode (`Box.script`) and
  typed at a terminal with the output on a pipe (`Box.typed`). There the watch lets the chat's
  other parts start `git`, writes each start down, and the tests hold that none was `ollama`.

## What is held loosely, on purpose

- The home prompt's line with the open model in use is held to name the tag; only the no-model
  line, the not-running line and the API line are held to the character.
- A reason line other than "Ollama is not running" is held to start `no model: ` and to name
  what is missing.
- The lines `/model ollama` prints before its question are held to name the tag, the size and
  the free space, and the question to end `[y/N]`.
- The line for a form `/model` does not take is held to name every form.
- A percent is tested where rounding down and rounding to the nearest agree.
- With no `--key-env`, the request may carry no `Authorization` header, or one whose value is
  not a value of any environment variable (OpenAI's package will not send none).

## The files

| file | checks |
|---|---|
| `test_f8_default.py` | F8.1 to F8.3 |
| `test_f8_ollama.py` | F8.4 to F8.7 |
| `test_f8_api.py` | F8.8 to F8.14 |
| `test_f8_modes.py` | F8.16 to F8.18 |
| `test_f8_calls.py` | F8.19 to F8.25 |
| `test_f8_lab.py` | the lab run whole: F8.15, and the chat's side of F8.3, F8.4, F8.6, F8.7, F8.12 to F8.14, F8.16, F8.17, F8.19 to F8.23 |
| `test_f8_headers_and_ollama_host.py` | custom-header variables shut out, `OLLAMA_HOST=0.0.0.0` as this machine, and the programs a provider's package has Python start |
| `test_f8_no_numbers.py` | F8.27, WORD's system text under the ban on numbers |
| `f8_no_numbers.py` | the F8.20 tests that F8.27 replaces, taken out of the run |
| `f8_support.py` | the fixed text the tests compare against, the stand-in servers, the box, readers of a request off the wire |
| `f8_guard.py` | the watch |
| `f8_site/sitecustomize.py` | the watch, a missing extra and the loaded modules, in a child |
| `f8_call.py` | `main(ARGS)` |
| `conftest.py` | imports the module at the start of every test, so a missing module fails each test plainly; checks every scene afterwards |

F8.26 is a check made by hand, not by these tests.
