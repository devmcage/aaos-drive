# Data availability and measurement meaning

Prepared source versions: integration 0.5.1 and standalone library 0.1.1. The library
must be published before distributing the wrapper that pins it. Local build commands
do not publish either package.

## Where to look

- The car device's **Data availability diagnostics** diagnostic sensor says Provided
  or Not provided, with the latest synchronized check time. This is not live car state.
- Sensor attributes explain measurement meaning, source, units, input evidence,
  observed property/area statuses and downstream effects.
- In **AAOS trip dashboard**, use **Recorded values** and **Vehicle availability**
  to filter both the chart picker and **Data availability & meaning**. The guide
  also explains trip and derived measurements.

## Dashboard filters

**Recorded values** defaults to **With recorded values**. It hides fields that
have only null samples or have never been recorded. It checks the complete
imported history, not just the selected trip/date range. Zero, false, enum codes
and non-null text remain readings; an older valid value keeps a field visible
even when the newest sample is null.

Select **All metrics (include null-only)** to explore missing measurements and
their explanations, or **Only null / no readings** to inspect just empty fields.
The same default applies to the sidebar dashboard and the optional dashboard card,
including additional fields configured on a card. Filters do not delete stored
samples, remove entities or change calculations. Original null samples remain in
charts' source data, the table and CSV. Filter choices survive a Drive refresh.

**Vehicle availability** defaults to **All catalog statuses**, independently of
recorded-value coverage. Its other options use the latest synchronized catalog's
property/area observations:

| Filter | Meaning |
| --- | --- |
| Available signals | All mapped diagnostic signals report AVAILABLE. |
| Unavailable signals | All mapped signals report an unavailable/error/access status. The guide retains each reported reason. |
| Mixed signal statuses | The mapped inputs have different availability categories, including partial unchecked inputs. |
| Not checked / unknown | Diagnostics are missing, have no mapped signals, or all mapped inputs lack a checked observation. |

These are signal checks, not a guarantee that a derived measurement can be
calculated. Inputs can include alternative sources. Missing diagnostics do not
mean a sensor is unsupported. A current unavailable observation does not erase
valid older readings, so it is only excluded when you choose a catalog filter.
If no chart metrics match, the dashboard clears the previous charts and export
selection and explains how to change the filters.

For standalone users, `HistoryStore.overview()` and `client.history_fields()`
return `has_recorded_values` on each field and a complete `recorded_fields` list.
Coverage includes only committed history and retained catalog/index snapshots.
The existing full list of fields and all original samples remain available.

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
