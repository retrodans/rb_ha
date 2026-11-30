"""Constants for the Fenix V24 integration."""

# Integration domain
DOMAIN = "fenix_v24"

# Fenix V24 API Configuration
# The Fenix V24 system uses Keycloak for OAuth2 authentication
KEYCLOAK_BASE = "https://auth.aks.mutualized.wattselectronics.com"
REALM = "fenix"
TOKEN_ENDPOINT = f"{KEYCLOAK_BASE}/realms/{REALM}/protocol/openid-connect/token"
API_BASE = "https://v24.fenixgroup.eu/api/v0.1/human"

# OAuth2 Configuration
CLIENT_ID = "app-front"
OAUTH_GRANT_TYPE = "password"
OAUTH_SCOPE = "openid email profile"

# API Configuration
API_TIMEOUT = 10  # seconds
TOKEN_REFRESH_MARGIN = 30  # seconds before expiry to refresh token
API_LANGUAGE = "en_GB"

# Temperature conversion
# The Fenix V24 API returns temperature in tenths of degrees Fahrenheit
TEMP_DIVISOR = 10.0

# Operating modes, confirmed against the live API on 2026-11-28
# (see docs/reference/modes.md).
MODE_AUTO = "8"
MODE_MANUAL = "15"

# Reported API value -> human-readable name. While following its programme the
# thermostat reports "8" in comfort periods, "11" in eco periods and "16" in
# boost periods; all three mean Auto.
MODE_MAPPINGS = {
    "1": "Off",
    "2": "Antifreeze",
    "8": "Auto",
    "11": "Auto",
    "16": "Auto",
    MODE_MANUAL: "Manual",
}

# Human-readable name -> API value to push when setting a mode
MODE_NAME_TO_VALUE = {
    "Manual": MODE_MANUAL,
    "Off": "1",
    "Antifreeze": "2",
    "Auto": MODE_AUTO,
}

# Presets for the set_manual service -> device field holding that temperature
PRESET_FIELDS = {
    "comfort": "consigne_confort",
    "eco": "consigne_eco",
    "boost": "consigne_boost",
}
