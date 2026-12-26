"""Constants of the HA-EOS integration."""

from datetime import timedelta

DOMAIN = "ha_eos"

CONF_URL = "url"
CONF_TOKEN = "token"

SCAN_INTERVAL = timedelta(seconds=30)
# If the add-on has not answered for this long while the integration switches
# the battery, the battery goes back to normal operation.
FALLBACK_AFTER = timedelta(minutes=10)

MODES = ["idle", "self_consumption", "non_export", "peak_shaving", "grid_support_export",
         "grid_support_import", "frequency_regulation", "ramp_rate_control", "reserve_backup",
         "outage_supply", "forced_charge", "forced_discharge", "fault"]
ACTIONS = ["normal", "hold", "charge", "discharge"]
STAGES = ["off", "dry_run", "active"]
