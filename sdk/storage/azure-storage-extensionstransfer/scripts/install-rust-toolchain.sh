#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
project=$PWD

case "${AZSDK_RUST_TOOLCHAIN:-}" in
    ms)
        : "${MSRUSTUP_TOOLCHAIN:?Microsoft Rust channel must be explicitly selected}"
        case "$MSRUSTUP_TOOLCHAIN" in
            ms-?*) ;;
            *) echo "Expected an ms- channel, got '$MSRUSTUP_TOOLCHAIN'." >&2; exit 1 ;;
        esac
        dnf install -y jq
        bootstrap="$HOME/.msrustup/bootstrap"
        mkdir -p "$bootstrap"
        (cd "$bootstrap" && sh "$project/scripts/install-msrustup.sh")
        "$bootstrap/msrustup" toolchain install "$MSRUSTUP_TOOLCHAIN"
        sh scripts/configure-cargo-feed.sh
        version=$(rustc --version)
        echo "$version"
        case "$version" in
            *-ms-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*) ;;
            *) echo 'The selected compiler is not Microsoft Rust.' >&2; exit 1 ;;
        esac
        ;;
    public)
        test -f rust-toolchain.toml || {
            echo 'Expected rust-toolchain.toml in the Rust package directory.' >&2
            exit 1
        }
        unset RUSTUP_TOOLCHAIN
        installer=$(mktemp)
        trap 'rm -f "$installer"' EXIT
        curl --fail --silent --show-error --location --retry 3 --output "$installer" https://sh.rustup.rs
        sh "$installer" -y --no-modify-path --default-toolchain none
        # No default toolchain: rustup uses /project/rust-toolchain.toml.
        test "$(command -v rustc)" = "$CARGO_HOME/bin/rustc" || {
            echo 'Public rustup proxies must be first on PATH.' >&2
            exit 1
        }
        sh scripts/configure-cargo-feed.sh
        rustc --version
        ;;
    *)
        echo "Expected AZSDK_RUST_TOOLCHAIN=ms or public, got '${AZSDK_RUST_TOOLCHAIN:-<unset>}'." >&2
        exit 1
        ;;
esac
