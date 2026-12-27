#!/bin/sh
# Builds ./ledger for Linux x86-64. Needs no network.
set -e
cd "$(dirname "$0")"
command -v go >/dev/null 2>&1 || PATH="$PATH:/usr/local/go/bin:/usr/lib/go/bin"
if [ -z "$HOME$XDG_CACHE_HOME$GOCACHE" ]; then
	GOCACHE=$(mktemp -d)
	export GOCACHE
	trap 'rm -rf "$GOCACHE"' EXIT
fi
export CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOTOOLCHAIN=local GOPROXY=off GOWORK=off GO111MODULE=on GOFLAGS=
go build -trimpath -buildvcs=false -ldflags='-s -w' -o ledger .
