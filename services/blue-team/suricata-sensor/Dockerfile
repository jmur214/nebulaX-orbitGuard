FROM nebulax-python-base:latest

# Suricata 7 from bookworm-backports (matches the version the lab ruleset is
# validated against in CI); falls back to bookworm's Suricata 6 if backports
# is unavailable — the ruleset uses only keywords supported by both.
RUN echo "deb http://deb.debian.org/debian bookworm-backports main" \
        > /etc/apt/sources.list.d/backports.list \
    && apt-get update \
    && (apt-get install -y --no-install-recommends -t bookworm-backports suricata \
        || apt-get install -y --no-install-recommends suricata) \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x /app/entrypoint.sh

CMD ["/app/entrypoint.sh"]
