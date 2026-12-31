# NXray container image.
#
# Two stages: dependencies are installed into a virtualenv in the build stage
# and only that virtualenv is copied forward. The runtime image carries no
# pip, setuptools or wheel, so nothing in it can install packages, and pip's
# vendored bundle stays out of vulnerability scans.
FROM python:3.15-slim AS build

# Debian's security point-release fixes for the base OS packages, on every
# build rather than whenever Docker Hub refreshes the slim tag.
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/nxray

# Built at the path it occupies at runtime, so shebangs and the recorded
# prefix stay correct after the copy.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Dependencies first: this layer is rebuilt only when pyproject.toml changes.
COPY pyproject.toml README.md LICENSE ./
COPY app/__init__.py ./app/
RUN pip install --no-cache-dir .

RUN pip uninstall --yes pip setuptools wheel 2>/dev/null || true

# The maker of each MAC address the switch learns (app/oui.py) comes from the
# IEEE's public lists, downloaded here so each image carries them as of the day
# it was built. OUI_REFRESH changes on every release and beta build, so this
# step never comes from the build cache there. When the IEEE cannot be reached
# the copy committed in the repository is kept and the build goes on.
COPY scripts/update_oui.py app/oui.tsv.gz /tmp/oui/
ARG OUI_REFRESH=""
RUN echo "MAC maker list, refresh ${OUI_REFRESH:-local}" \
    && (python /tmp/oui/update_oui.py --out /tmp/oui/oui.tsv.gz \
        || echo "The IEEE could not be reached; keeping the MAC maker list from the repository")


FROM python:3.15-slim

# Same upgrade as the build stage; this is the stage that ships. nginx is
# for built-in HTTPS (NXRAY_ENABLE_HTTPS, off by default): it sits in front of
# the app only when that setting is on; see docker/entrypoint.sh. Debian's
# package enables a system service and log directories nothing here uses.
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled /etc/nginx/conf.d

# The Docker CLI and Compose plugin, for self-update (NXRAY_ENABLE_SELF_UPDATE,
# off by default; see app/update.py). Client only, no daemon, so having them
# here grants nothing: the privilege is the Docker socket mount, which the
# compose sample leaves commented out.
#
# From Docker's own apt repository, not Debian's docker-cli/docker-compose
# packages: Debian's Compose predates `format: raw` in env_file, which
# docker-compose.yml.example needs to hand the Argon2 hash to the container
# unmangled, and would refuse to read the file the update recreates from.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && install -m 0755 -d /etc/apt/keyrings \
    && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
    && chmod a+r /etc/apt/keyrings/docker.asc \
    && . /etc/os-release \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $VERSION_CODENAME stable" \
        > /etc/apt/sources.list.d/docker.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends docker-ce-cli docker-compose-plugin \
    && apt-get purge -y --auto-remove curl gnupg \
    && rm -rf /var/lib/apt/lists/* /etc/apt/sources.list.d/docker.list /etc/apt/keyrings/docker.asc

# Set only by docker-compose.dev.yml, never by the release workflow, so it is
# empty on every published image. An image built from source gets its own
# digest, which differs from the published one whether it is behind or ahead,
# so the update check must not call it out of date.
ARG NXRAY_DEV_BUILD=""

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    NXRAY_DATA_DIR=/data \
    NXRAY_DEV_BUILD=${NXRAY_DEV_BUILD}

WORKDIR /srv/nxray

# The base image's own pip goes too: nothing installs at runtime. The paths
# use a wildcard for the Python version, so a later base-image bump does not
# leave them naming a version that is no longer there.
RUN python -m pip uninstall --yes pip 2>/dev/null || true \
    && rm -rf /usr/local/lib/python3*/site-packages/pip \
              /usr/local/lib/python3*/site-packages/pip-*.dist-info \
              /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.*

COPY --from=build /opt/venv /opt/venv
COPY app/ ./app/

# The version's own name, passed by the publish workflow (image.yml). For a beta
# (0.2.0-beta.1) the signed-in pages and the self-update check then report the
# beta rather than the release it leads to. Empty in a local build, which keeps
# the version in app/__init__.py.
ARG NXRAY_VERSION=""
RUN if [ -n "$NXRAY_VERSION" ]; then \
        echo "$NXRAY_VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+(-beta\.[0-9]+)?$' \
        && sed -i "s/^__version__ = .*/__version__ = \"$NXRAY_VERSION\"/" app/__init__.py; \
    fi
COPY --from=build /tmp/oui/oui.tsv.gz ./app/oui.tsv.gz
COPY docker/nginx.conf.template /etc/nxray/nginx.conf.template
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/nxray-entrypoint

# Non-root throughout, nginx included (8080 and 8443 are unprivileged ports).
# The data volume is chowned so the app can write the SQLite database, the
# session signing key and, with HTTPS on, the certificate to it.
RUN useradd --system --create-home --uid 10001 nxray \
    && mkdir -p /data \
    && chown -R nxray:nxray /data /srv/nxray
USER nxray

VOLUME ["/data"]
# 8080: the app over plain HTTP, or with HTTPS on, a redirect to 8443.
# 6343/udp: sFlow from the switch, only with NXRAY_SFLOW_PORT=6343.
# 5514/udp, 1162/udp: syslog and SNMP traps from the switch, only when turned on under
# Settings (the defaults; publish the ports chosen there).
EXPOSE 8080 8443 6343/udp 5514/udp 1162/udp

# With HTTPS on this asks nginx, not just the app behind it.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-m", "app.healthcheck"]

ENTRYPOINT ["/usr/local/bin/nxray-entrypoint"]
