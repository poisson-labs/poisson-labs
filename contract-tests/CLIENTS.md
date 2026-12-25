# The client driver

Group K (KT1 to KT15, since 1.2 KT16, and since 1.3.5 twelve of KT17 to KT30) holds what a client does that no backend test
can see: where it sends each call, what it never sends, and what it shows. A client
plugs in through one driver. The interface is `poisson_contract_tests.clients`.

```bash
pytest --pyargs poisson_contract_tests.tests --contract-client=my_client.contract:client
```

`--contract-client` may be given more than once, one per client.

## What a driver gives

| Name | What |
|---|---|
| `name` | a short name for reports |
| `word` | the client word it sends in `X-Poisson-Client`: `chat`, `cli`, `mcp`, `dashboard` or `action` |
| `scripts` | the scripts this client's surface must have: names from the table below, `everything` among them. Since 1.1.1; a driver without it is refused before any test runs |
| `session(world, script) -> str` | run one named script against the addresses in `world`, keeping nothing from an earlier session, and give back everything the client showed, as text. For the MCP server: the text of its tool results. Only a script the driver states is asked for |
| `machine(scratch)` | since 1.3.5, from a driver that states `sends`: a new made-up machine in this empty folder ("Signing in and sending", below) |
| `tools()` | the tools the MCP server lists; any other client gives an empty list |
| `source()` | the client's own source files, as paths |

`world` is a `World`: `home` and `home_token` (always), `cloud` and `cloud_token`
(`None` when signed out), `signed_in`, `folder` (the system's folder, a built
fixture's `repo`), `system` (its name) and, **added at 1.2**, `client_name`: the name the
MCP server's driver connects its client under, as that client declares itself in
`initialize` (`clientInfo.name`), or `None` to leave it to the driver (KT16). The driver points its client at those and
at nothing else. The planted key is in the process's environment and in the folder's
`.env`.

## The scripts

| Script | What the client does |
|---|---|
| `everything` | every call it can make, once round. For the MCP server: every listed tool |
| `verdict` | shows the newest comparison's verdict |
| `baseline` | shows the baseline |
| `where` | shows where the captured run's conversations end |
| `downstream` | asks the fixture's `node` downstream question (`orders-api`) |
| `cloud_feature` | asks for the timeline (C7), once |
| `jobs` | shows the jobs list |
| `sign_in` | signs in, and sends what the client sends |
| `sends` | no script `session` is asked for: the client signs in and sends on a machine of its own, which `machine` gives |

A driver states the scripts its surface must have, in `scripts`. A script it does not
state (the dashboard has no `sign_in`) is one its surface has no way to do: the test holds
that client to nothing for that script, and still runs, holding every other script and
client. A script it states is always held: a stated script the driver cannot run
(`session` raises `NotImplementedError`) fails the test and says which. What a surface
must have is the client's own to say; the list is in the driver, in the open, where
a review of the client reads it.

## Which client each test holds

| Tests | Clients |
|---|---|
| KT1, KT15, KT16 | the `mcp` client |
| KT2 to KT7 | the clients that can sign in: `chat`, `cli`, `mcp`, `action` |
| KT8 to KT14 | every client |
| KT17 to KT21, KT23 to KT25, KT27 to KT29 | the `chat` and `cli` clients whose driver states `sends` |
| KT30 | the `mcp` client, where its driver states `sends` |

A test whose clients are not among the drivers given holds nothing in that run. Run
group K once per client, or with every driver at once.

## The fake backend

The tests start `poisson_contract_tests.fake.FakeBackend`, one as the home address
and, when signed in, one as the cloud address. It answers every call of the contract
in the contract's shape from the fixture, records every request, spends nothing and
holds no key. The home fake answers 402 for a live cloud call; the cloud fake serves
them, and serves C1, C2 and C5 for the tests about sending. A driver never talks to
the fake itself: it only hands its client the addresses.

## An example

```python
import subprocess, sys
from pathlib import Path

class Cli:
    name = "poisson-cli"
    word = "cli"
    scripts = ("everything", "verdict", "baseline", "where", "downstream", "cloud_feature", "jobs")
    COMMANDS = {"everything": ["selftest"], "verdict": ["verdict"], "baseline": ["baseline"], "jobs": ["jobs"],
                "where": ["where"], "downstream": ["downstream", "orders-api"],
                "cloud_feature": ["timeline"]}

    def session(self, world, script):
        env = {"POISSON_HOME_ADDRESS": world.home, "POISSON_HOME_TOKEN": world.home_token}
        if world.signed_in:
            env |= {"POISSON_CLOUD_ADDRESS": world.cloud, "POISSON_CLOUD_TOKEN": world.cloud_token}
        done = subprocess.run([sys.executable, "-m", "poisson_labs", *self.COMMANDS[script]],
                              cwd=world.folder, env=env, capture_output=True, text=True)
        return done.stdout + done.stderr

    def tools(self):
        return []

    def source(self):
        return sorted(Path(__file__).parent.rglob("*.py"))

client = Cli
```

The variable names above are the example's. How a client is told its addresses is the
client's own.

## Changed at 1.2 (1.2.0)

Additions only. `World.client_name` is new, with a default, so a driver that never reads it runs
as before; KT16 holds that the MCP server sends that name as `made_by_name` on every plan it asks
for, and no person's name. `clients.MCP_TOOLS` is the MCP server's fourteen tools (1.1's nine and
`fix_check`, `pin`, `pins`, `production`, `agent_versions`; KT1). The fake backend's O3 can name a
person (`FakeBackend(person=...)`), answers `tools_waiting: []` in `GET /contract`, keeps
`made_by_name` on the plans it answers, and serves none of the open calls 1.2 adds. KT2 leaves O2
and O3 out: they go to the address being asked about.

## At 1.3 (1.3.0)

Nothing a driver gives changed, and no test of group K was new until 1.3.5. The fake backend answers contract 1.3,
with `limits.checkout` true, and lists the calls 1.3 adds with `served` false. A client that signs in
and sends is tested against the stand-in cloud, `poisson_contract_tests.cloud.Cloud`
([LOADER.md](LOADER.md), "Added at 1.3").

## Signing in and sending (1.3.5)

What KT17 to KT30 hold takes more than two addresses and a token: a sign-in, a yes given at a question,
a setting in the repository's file, jobs that end, and time. A driver that states `sends` gives
`machine(scratch)`: a `clients.Machine`, one made-up machine in an empty folder, with

- **`project`**, the system's folder, which holds its setup file; `system` and `system_id`, the two texts
  of that file; and `address_variable`, the variable a person sets to name another cloud address.
- **`cloud(...)`**, a stand-in cloud telling the time by the machine's clock, and **`later(seconds)`**, which
  is all that moves the clock but the client's own waiting.
- **What a person does:** `sign_in`, `sign_out`, `setting`, `send` by a result's name, `earlier`. Each gives
  back what was shown. What is typed is typed at a terminal, and a question no answer was given for is
  left with the end of input.
- **What happens by itself:** `job`, a job of the system's that ends now, and `passes`, whatever the client
  does that sends what is waiting.
- **What a test looks at:** `everything`, every command that changes nothing, or every tool of the MCP
  server; `kept`, every file on the machine but the token's own, and the words its programs were started
  with; `reached`, every host and port that was tried; `keychain_asked`.

Nothing on that machine may reach a network, an account or a real keychain: `reached` names what was
*tried*, and the tries that leave the machine are refused. The tests start no lab server themselves: how a
system is registered and a job made is the driver's own.

`harness/proof_sender.py` is the smallest such driver, and a client that does what the twelve hold.
