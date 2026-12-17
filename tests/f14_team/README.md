# The team container's tests

These tests hold the team container's automated checks: TC.1 to TC.53, TC.55, TC.56 and TC.70.
They cover the package `poisson_team` in `team/src/poisson_team/`, `team/Dockerfile`,
`team/compose.template.yaml`, `team/pins.toml`, `examples/team-sandbox/`, the image, and the
dashboard behind the gate.

Every test starts by importing `poisson_team` (`conftest.py`), so when the package is missing each
one fails for that one reason. No fixture imports, starts or fails anything: each hands the test a
function to call.

## Running

    PYTHONPATH="$PWD/src" python -m pytest tests/f14_team

From the repo's top, one Python at a time, 3.11 to 3.13, macOS or Linux. The tests put
`team/src` on the path themselves. They need, for that Python: `pytest`, `poisson-contract-tests`
(this repo's `contract-tests/`), `poisson-graph` 0.1.0, `mcp` 2.3.0 and `playwright` 1.65.2
with its Chromium, Firefox and WebKit; and on PATH `git`, `openssl` and the Docker CLI with its
Compose plugin (compose.yaml is read through `docker compose config`; no daemon is asked for it).
No test reaches beyond loopback and the Docker daemon, calls a model, reads a key, or spends.

There are three lanes.

- **In process** (`test_f14_deploy`, `_hosts_change`, `_first_deploy`, `_gate`, `_login`, `_edge`,
  `_cloud_line`, `_runs_spend`, `_shim_clock`, `_needs`): `poisson_team` driven in the test's own process or as child Pythons,
  in front of the real local server serving the contract fixture
  (`tests/contract/local_server.py`'s `start_backend`), with the `docker` command and socket
  faked (`fake_docker.py`). About five minutes.
- **Browser** (`test_f14_browser`): the same, with the dashboard's pages in Playwright on this
  machine. About two minutes.
- **Image** (`test_f14_image`, `_running`, `_journey`, `_contract`, `_real_tools`; marker `image_lane`): real
  Docker and the image files that `team/image/make_image.py` builds. Each test fails with one
  line naming what it waits for until all of these are there:

  | variable | what it is |
  |---|---|
  | `POISSON_TEAM_IMAGES` | a folder holding `poisson-team-<tag>-linux-<cpu>.tar.gz` and `<file>.sha256` for tags `…-t1` and `…-t2`, both CPU types |
  | `POISSON_TEAM_REAL_IMAGES` | a folder holding the file of the image with the real tools (built without `--stand-ins`) for the engine's CPU type, and its `.sha256`; `test_f14_real_tools` reads it |
  | `POISSON_TEAM_SANDBOX_MAKER` | `examples/team-sandbox/make_sandbox.py` |
  | `DOCKER_HOST` | a Linux Docker Engine (not Docker Desktop, which shows a bind mount's files as owned by their reader and refuses `-v P:P:ro`) |
  | `POISSON_TEAM_REACH` | where this machine reaches that engine's published ports (default `127.0.0.1`) |
  | `POISSON_TEAM_TEST_PORT` | the port question 3 is answered with (default `28443`) |
  | `POISSON_TEAM_RESTART_DAEMON` | a command line that stops that engine's daemon as a power cut would (its containers killed, none stopped gracefully) and starts it again, for TC.15 |

  TC.25 (`test_f14_contract`) needs the run's working folder to be the same path on this machine
  and on the Docker host (the run is on the Docker host, or shares its folders with it). The image
  lane takes about twenty minutes on one CPU type, most of it TC.25's two contract runs.

## What the tests call

- `poisson_team.gate.serve(*, data, team, listen, lab_port, clock, log)`: the gate over the data
  folder `data` (the team folder's `data/`; the local server's home is `data/lab`),
  `team = {"name", "address", "port", "https", "month_cap_usd"}`, listening at `listen`
  (`(host, port)`, port 0 for a free one), the local server at `127.0.0.1:lab_port`, the time
  through `clock()`, each sign-in line through `log(line)`. Gives `.port` and `.close()`. A
  connection starts with the edge's PROXY v1 line.
- `poisson_team.edge.relay(*, listen, gate)` and `poisson_team.edge.proxy(*, listen, egress,
  resolve, log)`: `resolve(host, port)` gives the `(address, port)` a tunnel's host is reached at;
  the proxy reads `egress` at every CONNECT. Each gives `.port` and `.close()`.
- `python -m poisson_team deploy|stop|start|upgrade|remove|status [--folder DIR]` (the image's
  entrypoint is `poisson-team`), `login`, `health`, `lab`; `POISSON_TEAM_DATA` names the data
  folder (default `/data`); the shim is `python -m poisson_team.shim`.
- Docker is reached through the `docker` command on PATH and the socket `DOCKER_HOST` names
  (default `unix:///var/run/docker.sock`); the image deploy runs as is named by
  `POISSON_TEAM_IMAGE`. The fake answers the CLI's `info`, `version`, `image inspect`, `run`,
  `compose up|ps|stop|start|down|restart|config`, `inspect`, `logs`, and the socket's `/_ping`,
  `/version`, `/info`, `/images/{name}/json`, `/containers/json`, `/containers/{name}/json`.

## What the tests hold

- **The made certificate.** macOS and iOS refuse a TLS server certificate valid over 825 days,
  even a user-trusted one (Apple's support note 103769). The made certificate is valid 825 days
  at most; re-running deploy makes a new one once fewer than 30 are left; `status` says how many
  are left. TC.36, `test_r1_…`, TC.16, TC.55.
- **Networks.** A container only on an internal network publishes nothing (observed on Docker
  Engine 28.3.2). The lab container publishes nothing and has no route out. `test_tc50_tc52_…`,
  TC.70.
- **Proxy settings.** curl and git ignore upper-case `HTTP_PROXY`, so compose.yaml sets both cases
  of `HTTPS_PROXY`, `HTTP_PROXY` and `NO_PROXY`. `test_r3_r15_r16_…`.
- **compose.yaml.** No `version:` key. The server needs Docker Engine 25 or later with the
  Compose v2 plugin, enabled at boot (tested on 28.3.2 with Compose 2.38.2, and on 28.5.2).
  `test_compose_…`.
- **The cookie over the made certificate.** Held in Chromium, Firefox and WebKit with
  `ignore_https_errors`; the click-through itself is checked by hand (TC.71). `test_r5_…`.
- **Deploy and Docker.** Deploy reads the host name from `docker info`'s Name; tests a port by a
  `--rm --network host` run of the same image; names the image by its image ID. With
  `--files-only`, questions 1 and 2 have no default, port 443 is not checked, and the image is
  named by its tag with no digest. The image carries the `docker` CLI and Compose plugin, pinned.
  TC.1, TC.6, TC.7, `test_compose_…`.
- **The image lane** runs on a Linux Docker Engine only (`image_lane.Lane`).
- **The hosts list in force.** After the containers are up, `deploy`, `start` and `upgrade` read
  the list the running edge container holds (`docker exec poisson-team-edge cat
  /team/egress.txt`) and, when it is not `egress.txt`, restart the edge alone. The fake Docker
  gives a container its mounted file as Docker does. `test_f14_hosts_change`, and on the image
  lane `test_a_hosts_list_changed_by_deploy_…` (running), which asks the proxy from inside the
  `lab` container.
- **The image with the real tools** is built by `team/image/make_image.py` without `--stand-ins`
  and checked by `test_f14_real_tools`: the five tools at `team/pins.toml`'s versions, Prove and
  each of its requirements in the wheelhouse by the hash written, and an environment built from
  the wheelhouse with no network.
- **The first deploy's words.** A host name that is a container's id is not offered as a default
  for questions 1 and 2; deploy names the certificate's file; behind the gate a plan held back
  for a key says where a key goes on a team's server; `team/README.md` has a "Before you deploy"
  section. `test_f14_first_deploy`.
- **A baseline on the image lane** is priced, as every live plan is, from measured conversations.
  The image's Prove is a stand-in that runs none, so a test that plans one calls
  `image_lane.measured_on_record()` after deploy: one finished conversation of each scenario in a
  filed smoke job with no run, by `tests/contract/measured.py`'s rules, read when the lab's
  container starts again.
- **TC.15** restarts only a daemon the run owns, and refuses one holding containers outside
  `poisson-team`. The restart is a power cut: the daemon and its containers killed at once, then
  started; the running job must end `failed` with the local server's line. (A graceful restart
  would end it `stopped` by `person`.)
- **TC.55** runs in two halves: the clock moved three years on in this process, and the Poisson
  hosts recorded on the image lane. The made certificate is checked at its renewal date.
- **Two browsers (TC.37)** are two clients with their own cookie jars, in two client containers of
  the team image on the `outside` network; the pages' words are read with Playwright on this
  machine (TC.41, TC.45).
- **TC.25** runs the shared contract tests through the container loader (`container_loader.py`).
  Every test's outcome must be the same as on a laptop.
- **The server's terminal (TC.46).** compose.yaml sets
  `POISSON_LAB_PUBLIC_ADDRESS=https://<address>[:port]` (no port at 443) and
  `POISSON_TEAM=<name>`; under `POISSON_TEAM` the chat sends no person's name. TC.46, TC.47,
  `test_n7_…`.
- **Keys as files.** The local server reads keys from files in `POISSON_LAB_KEYS_DIR`, the keys
  call says `where: "file"`, and only the Prove child gets one. The one exception to TC.5 is the
  agent's own process tree under Prove. TC.5, `test_n19_…`.
- **Deploy's screen.** A question is `<words> [<default>]: ` or `<words>: `; question 5 with echo
  off, then `again: `; question 6 one path a line; question 7 one key a line, `[skip]`; question
  8's hosts joined by `, `; a refusal is one line, then the question again; the files are shown
  as unified diffs; `upgrade` prints `<name> <old> → <new>`. TC.1, TC.2, TC.6, TC.11.
- **The gate.** A page without a session is a 303 to `/_team/login?next=`; any other path,
  dashboard files included, is a 401 with the no-session document; a wrong passphrase is a 401
  with its sentence; a refusal by the limits is a 429; a sign-in is a 303 to a local `next`; sign
  out is `POST /_team/logout`; the log line is `<UTC time> <address> signed in|refused`. TC.26
  to TC.31.
- **Checkouts with `--files-only`.** Deploy reads each checkout from its own file system; the
  team adds a read-only mount per checkout to the line; a checkout it cannot see is refused
  naming the mount. TC.7.
- **Deploy again** prints the current checkouts as kept, then asks question 6 for more; question
  5 offers `[keep]`. TC.8.
- **The month's spend.** An ended job started this calendar month (UTC) counts at its spend, or
  at its cap when that is null; a queued or running job counts at its cap; a job from another
  month counts nothing. TC.48, TC.49.
- **The image's records.** `pins.toml` is `schema = "poisson.team.pins/1"` with one `[[pin]]` per
  distribution (`name`, `version`, `env`, `tool`, `mark`, `[pin.files]`). `tested-with.txt` holds
  `name | version` rows, a pre-release or from-commit one marked, and one `Python` row. The tools
  are `poisson-prove`, `poisson-trace`, `poisson-tasks`, `poisson-break`, `poisson-graph`. The
  image lane is proven against an image whose five tools are stand-ins under those names.
  TC.18, TC.19.
- **The sandbox.** `python make_sandbox.py FOLDER` writes `FOLDER/cs-agents` (branches `main`
  and `offer-compensation`) and `FOLDER/fake-model/` (`serve.py` on TLS 443, `host.txt`, its TLS
  files). `image_lane.Lane.sandbox`, TC.70.
- **Another machine's comparison (TC.44).** The one way to get it wrong, the container reading a
  store other than its own, is caught by TC.24's mounts and TC.43.

## The checks, and their tests

| Check | Tests (file) |
|---|---|
| TC.1 the nine questions | `test_tc1_*` (deploy) |
| TC.2 only `y` writes | `test_tc2_*` (deploy): six answers, not a terminal, the screen |
| TC.3 exactly the team folder's paths | `test_tc3_*` (deploy) |
| TC.4 two containers, health, five lines | `test_tc4_deploy_starts_…` (running); `test_tc4_health_not_reached_…` (deploy) |
| TC.5 no secret anywhere | `test_tc5_*` (deploy, running) |
| TC.6 each refusal asked again | `test_tc6_*` (deploy); `test_tc24_a_checkout_owned_by_root_…` (image) |
| TC.7 `--files-only` | `test_tc7_*` (deploy) |
| TC.8 deploy again | `test_tc8_*` (deploy) |
| TC.9 `stop` with a job running | `test_tc9_*` (running) |
| TC.10 `stop` and `start` | `test_tc10_*` (running) |
| TC.11 `upgrade` | `test_tc11_*` (running) |
| TC.12 an older image | `test_tc12_*` (running) |
| TC.13 `remove` | `test_tc13_*` (running) |
| TC.14 `remove --delete-data` | `test_tc14_*` (running) |
| TC.15 a daemon restart | `test_tc15_*` (running); `restart: unless-stopped` in `test_tc24_the_lab_runs_as_…` (deploy) |
| TC.16 `status` | `test_tc16_*` (running) |
| TC.17 what the image holds | `test_tc17_*` (image) |
| TC.18 `pins.toml` | `test_tc18_*` (image) |
| TC.19 `tested-with.txt`, doctor, the bill of materials | `test_tc19_*` (image) |
| TC.20 read-only root, nothing installed | `test_tc20_*` (running); `test_tc11_*`'s `docker diff` |
| TC.21 one Prove, the shim | `test_tc21_*` (image, shim_clock) |
| TC.22 building an environment | `test_tc22_*` (image) |
| TC.23 both CPU types | `test_tc23_*` (image) |
| TC.24 the user, capabilities, mounts | `test_tc24_*` (image, deploy) |
| TC.25 groups O and L in the container | `test_tc25_*` (contract) |
| TC.26 nothing without a session | `test_tc26_*` (gate) |
| TC.27 the hash | `test_tc27_*` (login) |
| TC.28 the cookie | `test_tc28_*` (gate) |
| TC.29 the limits and the log | `test_tc29_*` (gate) |
| TC.30 `login` | `test_tc30_*` (login, running) |
| TC.31 sign out | `test_tc31_*` (gate) |
| TC.32 no browser Cookie to the local server | `test_tc32_*` (gate) |
| TC.33 Origin | `test_tc33_*` (gate) |
| TC.34 client words, the stop route, codes, names | `test_tc34_*` (gate) |
| TC.35 TLS, mode 3 | `test_tc35_*` (gate, deploy) |
| TC.36 the made certificate | `test_tc36_*` (deploy) |
| TC.37 two clients, byte for byte | `test_tc37_*` (journey) |
| TC.38 no list of people | `test_tc38_*` (gate, running) |
| TC.39 cloud calls as on a laptop | `test_tc39_*` (cloud_line) |
| TC.40 no data call of the gate's own | `test_tc40_*` (gate) |
| TC.41 the dashboard behind the gate | `test_tc41_*` (browser) |
| TC.42 the 10 newest | `test_tc42_*` (cloud_line) |
| TC.43 no store outside, no import | `test_tc43_*` (gate), `test_tc38_tc43_*` (running) |
| TC.44 another machine's comparison | `test_tc44_*` (cloud_line, journey) |
| TC.45 two browsers, one run | `test_tc45_*` (runs_spend, browser) |
| TC.46 the server's terminal | `test_tc46_*` (needs, running) |
| TC.47 links name the public address | `test_tc47_*` (runs_spend) |
| TC.48 over the month's cap | `test_tc48_*` (runs_spend, running) |
| TC.49 what the month counts | `test_tc49_*` (runs_spend), `test_tc48_tc49_*` (running) |
| TC.50 only tunnels leave | `test_tc50_tc52_*` (deploy), `test_tc51_*` (edge), TC.70's direct-socket check (journey) |
| TC.51 the proxy's refusals | `test_tc51_*` (edge) |
| TC.52 the relay, one published port | `test_tc52_*` (edge), `test_tc50_tc52_*` (deploy), TC.70 (journey) |
| TC.53 no cloud address; `poisson login` | `test_tc53_*` (needs, running) |
| TC.55 three years on, no Poisson host | `test_tc55_*` (shim_clock); the recording address in TC.70 (journey) |
| TC.56 the handover | `test_tc56_*` (login), `test_tc30_tc56_*` (running) |
| TC.70 journey T | `test_tc70_*` (journey) |

Not automated here: TC.71, a check by hand on a fresh server and two real machines, because what
it holds is a person's look at the browser's warning, the steps and the words.
