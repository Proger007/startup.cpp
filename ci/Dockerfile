# Build environment for CI: the Arm GNU Toolchain, CMake, Ninja and Python (x86_64 only).
FROM ubuntu:24.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates cmake curl ninja-build python3 xz-utils \
    && rm -rf /var/lib/apt/lists/*

# To upgrade, change both values. The checksum is in the .sha256asc file next to the archive.
ARG ARM_TOOLCHAIN_VERSION=16.2.rel1
ARG ARM_TOOLCHAIN_SHA256=1d5335acd8f4174f7bade99840a136b6996e5c6156147d41356939dc4d13c2d2

RUN set -eu; \
    name="arm-gnu-toolchain-${ARM_TOOLCHAIN_VERSION}-x86_64-arm-none-eabi.tar.xz"; \
    curl -fsSL --retry 3 -o /tmp/toolchain.tar.xz \
        "https://gitlab.arm.com/api/v4/projects/10698/packages/generic/gnu-toolchain/${ARM_TOOLCHAIN_VERSION}/${name}"; \
    echo "${ARM_TOOLCHAIN_SHA256}  /tmp/toolchain.tar.xz" | sha256sum -c -; \
    mkdir /opt/arm-gnu-toolchain; \
    tar -xf /tmp/toolchain.tar.xz -C /opt/arm-gnu-toolchain --strip-components=1; \
    rm /tmp/toolchain.tar.xz

ENV PATH="/opt/arm-gnu-toolchain/bin:${PATH}"
