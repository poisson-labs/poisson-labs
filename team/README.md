# The team container

The open lab on a team's own server, behind one shared team login, with everyone's runs on one
plain dashboard. One image, `poisson-labs/team:<lab version>-t<n>`,
runs as the `lab` container (the gate, the lab's local server on its own loopback, the tools) and
the `edge` container (the inbound relay and the outbound allow-list proxy). Per-person accounts,
single sign-on, roles, an audit trail and retention settings are Poisson Cloud's; the team
container keeps one shared team login and never gains them.

## Deploy

On a Linux server with Docker Engine 25 or later and the Compose v2 plugin:

    docker load -i poisson-team-<tag>-linux-<cpu>.tar.gz      # after checking its sha256
    docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \
      -v /srv/poisson-team:/srv/poisson-team poisson-labs/team:<tag> deploy

`stop`, `start`, `upgrade` (run with the new image), `remove [--delete-data]` and `status` are the
same line with another word. `docker exec -it poisson-team-lab poisson-team login` sets a new
passphrase. Without the socket: `deploy --files-only`, with one read-only mount per checkout
(`--mount type=bind,src=PATH,dst=PATH,readonly`), then the one `docker compose` line it prints.

## What is here

| Path | What |
|---|---|
| `src/poisson_team/` | the package, standard library only: `deploy` and the verbs, `gate`, `edge`, `login`, `shim`, `health`, `lab`, `envs` |
| `compose.template.yaml` | the two services deploy writes into the team folder's `compose.yaml` |
| `pins.toml` | the chosen pins: the five tools and poisson-labs, their environments and marks |
| `Dockerfile` | the image, built from a context `image/make_image.py` prepares |
| `uv-requirements.txt` | uv, one version, by its wheels' hashes |
| `image/make_image.py` | builds the image files for each tag and CPU type, each with its sha256 |
| `image/record.py` | runs inside the build: the tools' environments, the shim, and the image's `pins.toml`, `tested-with.txt`, bill of materials and Prove's wheelhouse requirements |

`poisson_team` is installed into the image only (`/opt/poisson/team`, on the lab environment's
path). It is not in the poisson-labs wheel.

## Building the image

    DOCKER_HOST=<a Linux Docker Engine> python team/image/make_image.py --out FOLDER \
        --wheels <a folder holding hatchling, poisson-graph 0.1.0 and the tested-with wheels> \
        --tags 0.1.0a1-t1,0.1.0a1-t2 --cpus amd64,arm64 [--stand-ins]

`team/pins.toml` names the version of each tool a build installs. With `--stand-ins` the five
tools are stand-ins under their own names (Prove is the shared contract tests' own stand-in),
marked `from-commit` with a `+standin` version in the image's records; the image lane of
`tests/f14_team` is proven against such an image.

## The made passphrase's words

A made passphrase is six words from the EFF's large word list (`src/poisson_team/eff_large_wordlist.txt`,
from https://www.eff.org/dice, by the Electronic Frontier Foundation; the licence terms are in the
repository's `NOTICE`, which the image installs beside it in `/opt/poisson/team`), less its four words
that hold a hyphen, so that a passphrase joined by hyphens always reads as six words.
