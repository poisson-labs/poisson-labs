# The team image: one image, run as the `lab` container, the `edge` container and the
# short-lived deploy container. Its context is prepared by
# team/image/make_image.py (team/README.md); it is built for linux/amd64 and linux/arm64 and
# handed over as one file per CPU type with its sha256.
#
# Our build reaches Debian's archive, PyPI and the base image's registry, at build time
# only. A running container installs nothing: its root file system is read-only.
ARG BASE=python:3.12-slim-trixie@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b
FROM ${BASE}
ARG TAG
SHELL ["/bin/sh", "-eu", "-c"]

# Debian's git (2.44 or later), openssl, CA certificates, and the docker CLI with its
# Compose plugin (deploy drives the server's own Docker). No recommends, so no
# compiler, no SSH server and no browser.
RUN apt-get update \
 && apt-get install -y --no-install-recommends git openssl ca-certificates docker-cli docker-compose \
 && rm -rf /var/lib/apt/lists/* \
 && docker compose version >/dev/null \
 && git --version

# uv: one pinned binary, from its wheel, by its hash.
COPY uv-requirements.txt /stage/uv-requirements.txt
RUN python -m venv /stage/uv \
 && /stage/uv/bin/pip install --quiet --no-cache-dir --disable-pip-version-check --require-hashes -r /stage/uv-requirements.txt \
 && mkdir -p /opt/poisson/bin /opt/poisson/tools \
 && cp /stage/uv/bin/uv /opt/poisson/bin/uv \
 && rm -rf /stage/uv

# The lab's environment: poisson-labs from this commit, its requirements at the tested-with
# versions (constraints.txt), and the tools whose pins resolve beside it.
COPY wheels /opt/poisson/wheels
COPY requirements.txt constraints.txt tools.json marks.json /stage/
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1
RUN /opt/poisson/bin/uv venv --quiet --python /usr/local/bin/python3 /opt/poisson/lab \
 && /opt/poisson/bin/uv pip install --quiet --python /opt/poisson/lab/bin/python --find-links /opt/poisson/wheels \
      -c /stage/constraints.txt -r /stage/requirements.txt

# poisson_team, the tools' own environments, the shim, and the records: pins.toml,
# tested-with.txt, the bill of materials, and the requirements a system's environment takes
# from the wheelhouse.
COPY team /opt/poisson/team
COPY record.py /stage/record.py
RUN python /stage/record.py --tag "${TAG}" --stage /stage \
 && rm -rf /stage

ENV PATH=/opt/poisson/bin:/opt/poisson/lab/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    POISSON_TEAM_IMAGE=poisson-labs/team:${TAG} \
    PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["poisson-team"]
