# The team container

The open lab on a team's own server, behind one shared team login, with everyone's runs on one
plain dashboard. One image, `poisson-labs/team:<lab version>-t<n>`,
runs as the `lab` container (the gate, the lab's local server on its own loopback, the tools) and
the `edge` container (the inbound relay and the outbound allow-list proxy). Per-person accounts,
single sign-on, roles, an audit trail and retention settings are Poisson Cloud's; the team
container keeps one shared team login and never gains them.

## Getting the image

No image file is published for this version: no release asset, and no registry holds
`poisson-labs/team`. Build the file from this repository, on any machine with Docker, and carry
it to the server ("Building the image", below). The build writes
`poisson-team-<tag>-linux-<cpu>.tar.gz` and, beside it, `<file>.sha256`.

## Before you deploy

- **The server.** Linux, with Docker Engine 25 or later, enabled at boot. The image brings its
  own Docker client and Compose, so the server needs no Compose plugin for `deploy` and the
  verbs. It needs the plugin only for `deploy --files-only` and for the `docker compose` lines
  deploy prints under "With Docker alone".
- **A checkout.** Deploy asks for each checkout on the server by its absolute path. A checkout
  is the top folder of a git clone of your agent's repo (a shallow clone is taken, and what a
  pull request reaches is refused until it is a full one). It is owned by a user other than root, and every checkout by the same user: both containers run
  as that user. It holds a `poisson.toml` that names its system (`[system] name`); `poisson
  init`, run in the repo on a laptop, proposes one to commit. And it holds a `uv.lock`, a
  `requirements.txt` or a `pyproject.toml` at its top, which is where the lab reads the agent's
  own requirements from: a checkout with none of the three is listed after the start as not
  registered, and shows no system.
- **Keys.** No key is typed, and none is set in a container's environment. Put each key in a
  file of its own in `/srv/poisson-team/import/` before you run deploy (the file holds the
  key's value and nothing else). Deploy asks, for the key variable each checkout's
  `poisson.toml` names, which file holds it, copies it once into the team folder's
  `data/keys/`, readable by the containers' user alone, and tells you to delete the file in
  `import/`. A key skipped at deploy is given the same way later: put the file in `import/`
  and run `deploy` again. Until then a plan that needs it reads "not ready".
- **Hosts.** Deploy asks which hosts the agents may reach, and offers the model host of each key
  it knows and the two package hosts. The lab's container reaches nothing else, and never a
  Poisson host. To change the list, run `deploy` again and answer the hosts question: the new
  list is in force when deploy returns (it restarts the `edge` container alone, which closes
  the tunnels that were open). A list edited by hand in `egress.txt` is in force after the next
  `deploy`, `start` or `upgrade`, including an `upgrade` with the image the folder is on when it
  is run with the Docker socket; without it, that upgrade changes nothing. Each restarts the
  `edge` container, under the compose project it runs in, when it holds another list, or was
  started before the file last changed (or its start time cannot be read) and so may have
  tunnels open to a host taken off it, and says the list is in force only once the edge has a
  new start time. `deploy --files-only` restarts nothing and prints the line that does, under
  the edge's own compose project when it can ask Docker; without the socket the line names
  `poisson-team`, the project deploy starts the containers under. `start`, a `deploy` that
  writes files and an `upgrade` to a newer image run `docker compose -p poisson-team up -d`
  first. For containers started under another project (as `docker compose up -d` in the team
  folder starts them, under the folder's name) that step fails, and the command ends with exit
  1: take those containers down under their own project (`docker compose down` in the team
  folder), then start them with the line deploy prints. An `upgrade` with the image the folder
  is on runs no `up -d`; with the socket it restarts `edge` under the project it runs in, as
  above.
- **The certificate.** With HTTPS answer 1, deploy makes a certificate for the address and prints
  its SHA-256 fingerprint. The file is `/srv/poisson-team/data/tls/cert.pem`. Browsers warn
  until a machine trusts it: either install that file as a trusted certificate on the team's
  machines, or compare the fingerprint once, in the browser's warning under the certificate's
  details, or from any machine with Python:

      python3 -c "import ssl,hashlib; print(hashlib.sha256(ssl.PEM_cert_to_DER_cert(ssl.get_server_certificate(('ADDRESS', PORT)))).hexdigest())"

  It prints the fingerprint deploy printed, in lower case and without the colons.

## Deploy

On the server:

    sha256sum -c poisson-team-<tag>-linux-<cpu>.tar.gz.sha256
    docker load -i poisson-team-<tag>-linux-<cpu>.tar.gz
    docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock \
      -v /srv/poisson-team:/srv/poisson-team poisson-labs/team:<tag> deploy

Deploy asks nine questions, shows each file it would write as a diff, and writes and starts only
on a typed `y`. `stop`, `start`, `upgrade` (run with the new image), `remove [--delete-data]` and
`status` are the same line with another word. `docker exec -it poisson-team-lab poisson-team
login` sets a new passphrase. Without the socket: `deploy --files-only`, with one read-only mount
per checkout (`--mount type=bind,src=PATH,dst=PATH,readonly`), then the one `docker compose` line
it prints.

## After the first deploy

A plan made on the dashboard is held back until a person has accepted the checkout's
`poisson.toml` as it stands. The dashboard's Setup page accepts each proposed change to the
file. The file as a whole is accepted in the server's own terminal, with the plan's name as the
dashboard shows it:

    docker exec -it -w /path/to/the/checkout poisson-team-lab poisson approve PLAN

It shows the plan, asks for what has to be accepted first, and starts the run only on a typed
`y`.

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

    DOCKER_HOST=<a Linux Docker Engine> python team/image/make_image.py --out FOLDER

It needs Python 3.11 or later, `uv` and `docker` on PATH, and reaches PyPI, Debian's archive and
Docker Hub while it builds. Leave `DOCKER_HOST` out when the machine's own Docker is a Linux
engine. It writes one file, `poisson-team-<lab version>-t1-linux-<cpu>.tar.gz`, for that engine's
CPU type, with its `.sha256`. Build on a machine of the server's CPU type, or name the type:
`--cpus amd64`, `--cpus arm64` or both (the other type builds under emulation, and needs QEMU
on the engine). `--tags 0.1.3-t1,0.1.3-t2` names the tags, and `--wheels FOLDER` gives the build a
folder of wheels to use in place of the one it downloads (hatchling, poisson-graph at its pin, and
each row of the main README's tested-with table).

`team/pins.toml` names the version of each tool the image installs: the lowest release of each
that this version of the lab supports, which is what the image's tests run against. The main
README's tested-with table lists newer releases; those are what a `pip install poisson-labs`
was tested with, and they are not what the image carries. `status` prints the image's pins.

With `--stand-ins` the five tools are stand-ins under their own names (Prove is the shared
contract tests' own stand-in), marked `from-commit` with a `+standin` version in the image's
records. A stand-in image is for the image lane of `tests/f14_team` only: it measures nothing,
and its dashboard shows made-up figures.

## The made passphrase's words

A made passphrase is six words from the EFF's large word list (`src/poisson_team/eff_large_wordlist.txt`,
from https://www.eff.org/dice, by the Electronic Frontier Foundation; the licence terms are in the
repository's `NOTICE`, which the image installs beside it in `/opt/poisson/team`), less its four words
that hold a hyphen, so that a passphrase joined by hyphens always reads as six words.
