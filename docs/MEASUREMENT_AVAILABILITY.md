# Data availability and measurement meaning

Prepared source versions: integration 0.5.1 and standalone library 0.1.1. The library
must be published before distributing the wrapper that pins it. Local build commands
do not publish either package.

## Where to look

- The car device's **Data availability diagnostics** diagnostic sensor says Provided
  or Not provided, with the latest synchronized check time. This is not live car state.
- Sensor attributes explain measurement meaning, source, units, input evidence,
  observed property/area statuses and downstream effects.
- In **AAOS trip dashboard**, expand **Data availability & meaning**. Its selector
  includes missing signals and trip/derived measures, not just chartable fields.

Null means unknown, not zero. Missing RPM is not engine-off. A missing fuel-consumption
signal can prevent moving-fuel estimates even when tank level works. Engine activity
requires RPM evidence, while moving-fuel estimates require valid consumption and speed
intervals. Battery energy stays separate from gasoline energy on a hybrid. Current
permission checks cannot determine why a past trip contains a null.

## Compatibility

Only the optional `vehicle.availabilityDiagnostics` catalog extension is new. Drive V3,
trip schema 17, day archives, units and measurement calculations stay unchanged. Both
older exports and newer exports without diagnostics remain valid. Missing, malformed,
oversized and unknown-version diagnostics display:

> Availability and permission diagnostics are not available for this dataset.

Known readings remain usable regardless of diagnostic state. Existing integrity and
complete-generation validation remains mandatory. Diagnostics are not numeric entities,
history sample fields, Recorder statistics or per-trip quality records. Their bounded
snapshot remains in the vehicle catalog; definitions are bundled in the package.

Not exposed does not prove unsupported: OEM restrictions and older Android APIs can
limit visibility. Access denied is distinct from a checked permission not granted.
Each wheel/seat area has its own observation. No raw exception messages or credentials
are included. Limits are 256 entries and 64 KiB per vehicle snapshot.

## Standalone Python dashboard

```python
from aaos_logging_drive import describe_measurement

# catalog is the already validated vehicle catalog from the imported snapshot.
info = describe_measurement("telemetry.engineRpm", catalog)
print(info["meaning"])
print(info["diagnostic_message"])
for signal in info["availability"]:
    print(signal["key"], signal["explanation"])
```

The optional catalog argument can be omitted. The built-in guide still works and
reports that diagnostics are unavailable. Definitions are shared with both apps;
no new Drive request or data write is required.
