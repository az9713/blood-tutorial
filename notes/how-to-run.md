# How to run Blood on Windows with WSL (the setup used here)

- Blood 0.0.25 is in WSL Ubuntu: `~/.blood`. Clang 18 (unpacked, no sudo) is in `~/blood-tools/llvm`.
- Load both: `. ~/blood-tools/env.sh`
- Source tree v0.0.25: `~/blood-tools/src`. Benchmarks: `~/blood-tools/bench`.
- From Git Bash: `MSYS_NO_PATHCONV=1 wsl -d Ubuntu -- bash -s < script.sh`
- WSL downloads from GitHub can fail with TLS errors. Download on Windows, then check SHA-256.
