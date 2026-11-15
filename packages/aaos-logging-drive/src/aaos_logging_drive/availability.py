"""Optional vehicle-level diagnostics and the shared measurement guide; never calculation inputs."""

from functools import lru_cache
from importlib.resources import files
import json
import re

MISSING = "Availability and permission diagnostics are not available for this dataset."
NOTICE = ("Latest vehicle-level observations only, not a live connection or proof of why a historical value is missing. "
          "Valid recorded values remain usable when diagnostics are missing. Null means unknown, not zero.")
STATUSES = {
    "AVAILABLE": "A usable reading was observed",
    "NOT_CHECKED": "Exposed, but no usable reading has been checked yet",
    "API_NOT_PRESENT": "Property not present in this Android car API",
    "PERMISSION_NOT_GRANTED": "The checked app permission is not granted",
    "NOT_EXPOSED": "Not exposed to this app; unsupported versus inaccessible cannot be distinguished",
    "ACCESS_DENIED": "The vehicle denied access",
    "TEMPORARILY_UNAVAILABLE": "The vehicle reported the reading temporarily unavailable",
    "VEHICLE_ERROR": "The vehicle reported an error status",
    "READ_ERROR": "The read failed; this does not prove an unsupported sensor",
    "INVALID_VALUE": "No valid numeric reading was returned",
    "SERVICE_UNAVAILABLE": "Vehicle service discovery was unavailable",
    "AREA_NOT_EXPOSED": "This wheel, seat or mirror area was not exposed",
}
PERMISSION_STATES = {"GRANTED", "NOT_GRANTED", "NOT_DEFINED", "UNKNOWN"}
PERMISSION_EXPLANATIONS = {
    "GRANTED": "granted to this app",
    "NOT_GRANTED": "not granted; manufacturer/system access may be required, not just a user prompt",
    "NOT_DEFINED": "not defined by this Android/AAOS version",
    "UNKNOWN": "grant could not be determined",
}


@lru_cache(maxsize=1)
def definitions():
    """Warm on a worker in HA setup; ordinary standalone Python callers need no framework."""
    source = files(__package__).joinpath("measurement-definitions-v1.json").read_text(encoding="utf-8")
    return {row["key"]: row for row in json.loads(source)["definitions"]}


def parse_diagnostics(raw):
    """Bad optional metadata is ignored. Artifact integrity is still checked by the importer."""
    try:
        if isinstance(raw, str):
            if len(raw.encode("utf-8")) > 64 * 1024:
                return None
            raw = json.loads(raw)
        if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != 1 or raw.get("scope") != "vehicle":
            return None
        if len(json.dumps(raw, allow_nan=False).encode("utf-8")) > 64 * 1024:
            return None
        at, rows = raw.get("observedAt"), raw.get("signals")
        if type(at) is not int or at <= 0 or not isinstance(rows, list) or len(rows) > 256:
            return None
        result = {}
        for row in rows:
            if not isinstance(row, dict):
                return None
            key, status = row.get("key"), row.get("status")
            if not isinstance(key, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,119}@[0-9]{1,10}", key) or key in result or status not in STATUSES:
                return None
            permission_status = row.get("permissionStatus", "UNKNOWN")
            observed, success = row.get("observedAt"), row.get("lastSuccessAt")
            if permission_status not in PERMISSION_STATES or type(observed) is not int or not 0 < observed <= at:
                return None
            if success is not None and (type(success) is not int or not 0 < success <= at):
                return None
            permission = row.get("permission")
            if not isinstance(permission, str) or not re.fullmatch(r"android\.car\.permission\.[A-Z0-9_]{1,80}", permission):
                permission = None
            error = row.get("errorType")
            if not isinstance(error, str) or not re.fullmatch(r"[A-Za-z0-9_.$]{1,100}", error):
                error = None
            result[key] = {"key": key, "status": status, "explanation": STATUSES[status], "permission": permission,
                           "permission_status": permission_status, "permission_explanation": PERMISSION_EXPLANATIONS[permission_status],
                           "observed_at": observed, "last_success_at": success, "error_type": error}
        return {"observed_at": at, "signals": result}
    except (ValueError, TypeError, OverflowError, RecursionError):
        return None


def catalog_diagnostics(catalog):
    vehicle = catalog.get("vehicle") if isinstance(catalog, dict) else None
    return parse_diagnostics(vehicle.get("availabilityDiagnostics")) if isinstance(vehicle, dict) else None


def describe_measurement(key, catalog=None):
    return _describe_measurement(key, definitions(), catalog_diagnostics(catalog))


def measurement_guide(catalog=None):
    """Build the whole guide with one parse; HA calls this on its executor."""
    guide = definitions()
    snapshot = catalog_diagnostics(catalog)
    return [_describe_measurement(key, guide, snapshot) for key in guide]


def _describe_measurement(key, guide, snapshot):
    item = guide.get(key) or {"key": key, "title": key, "unit": "See recorded field", "source": "exported measurement",
        "meaning": "Recorded information from the export. Unknown is not zero; availability alone does not establish historical coverage.",
        "properties": [], "inputs": []}
    seen, properties = set(), {}
    def collect(field, depth=0):
        if depth > 8 or field in seen:
            return
        seen.add(field)
        definition = guide.get(field, {})
        for prop in definition.get("properties", []):
            properties[f"{prop['name']}@{prop['areaId']}"] = prop
        for dependency in definition.get("inputs", []):
            collect(dependency, depth+1)
    collect(key)
    availability = []
    if snapshot:
        for prop in properties:
            availability.append(snapshot["signals"].get(prop) or {"key": prop, "status": "NO_OBSERVATION", "explanation": "No diagnostic observation available."})
    return {**item, "diagnostics_available": snapshot is not None,
            "diagnostic_observed_at": snapshot["observed_at"] if snapshot else None,
            "diagnostic_message": NOTICE if snapshot else MISSING,
            "availability": availability, "notice": NOTICE,
            "affected_measurements": [row["title"] for row in guide.values() if key in row["inputs"]]}
