# A Linux machine to build and check the host on: WebKitGTK, a virtual X
# display and Zig. Used by tools/linux/check.sh.
FROM ubuntu:24.04
ARG ZIG_VERSION=0.17.0
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      ca-certificates curl xz-utils pkg-config python3 python3-dev xvfb xauth dbus-x11 \
      libgtk-3-dev libwebkit2gtk-4.1-dev fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN arch=$(uname -m) \
    && curl -fsSL "https://ziglang.org/download/${ZIG_VERSION}/zig-${arch}-linux-${ZIG_VERSION}.tar.xz" \
       | tar -xJ -C /opt \
    && ln -s /opt/zig-${arch}-linux-${ZIG_VERSION}/zig /usr/local/bin/zig
WORKDIR /src
