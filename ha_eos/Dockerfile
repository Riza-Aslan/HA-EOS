# EOS itself comes unchanged from the official image, pinned to one release.
# The Supervisor passes its own BUILD_FROM; it is ignored here on purpose, because
# the assistant needs exactly this EOS version (config paths differ between releases).
FROM akkudoktor/eos:0.4.0rc6

ARG BUILD_VERSION=dev

COPY app/ /opt/ha_eos/
# The Home Assistant integration travels with the add-on, so both always match.
COPY custom_components/ha_eos/ /opt/ha_eos_integration/ha_eos/

ENV PYTHONPATH=/opt/ha_eos \
    PYTHONUNBUFFERED=1

LABEL \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.type="addon" \
    io.hass.arch="aarch64|amd64" \
    org.opencontainers.image.source="https://github.com/Riza-Aslan/HA-EOS" \
    org.opencontainers.image.licenses="MIT"

EXPOSE 8099

# Starts EOS (which drops to user "eos" itself) and the assistant in front of it.
CMD ["python", "-m", "ha_eos"]
