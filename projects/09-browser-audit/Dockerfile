# One image for both browsers, so that they have the same fonts, certificates and client.
# Playwright 1.66.1 with its Chromium. The digest fixes the version.
FROM mcr.microsoft.com/playwright/python:v1.66.1-noble@sha256:1d5f6a9023d01cfbde83df74ac04bd7993bdde2ca3533ae78d1d06db8a2bc9f2
RUN pip install --no-cache-dir --break-system-packages playwright==1.66.1 pillow==13.0.0
# The build stops if the release file does not have this SHA-256. The install.sh of the release is not used.
ADD --checksum=sha256:a4aca7aed1f77ed6265aa50c7f36ed12b0102c3cbc45577a9b458fac29a42299 --chmod=644 \
    https://github.com/context-dot-dev/blood-browser/releases/download/v0.1.9/blood-browser-linux-x64.gz /opt/blood-browser.gz
RUN gzip -dc /opt/blood-browser.gz > /usr/local/bin/blood-browser && chmod 755 /usr/local/bin/blood-browser
USER pwuser
ENV HOME=/tmp
