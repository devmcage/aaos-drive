"""The optional catalog extension never becomes a measurement or an import requirement."""

import asyncio
import copy
import json
from types import SimpleNamespace
import unittest

from . import bootstrap, ha_stub
from .fixtures import FakeDrive
from aaos_logging_drive.availability import definitions, describe_measurement, parse_diagnostics, MISSING
from aaos_logging_drive.model import InvalidExport
from aaos_logging_drive.repository import DriveRepository
from custom_components.aaos_drive.sensor import AAOSSensor, DataAvailabilitySensor


def diagnostic(status="NOT_EXPOSED"):
    return {"version": 1, "scope": "vehicle", "observedAt": 2000, "signals": [
        {"key": "ENGINE_RPM@0", "status": status, "permissionStatus": "UNKNOWN", "observedAt": 1000}]}


class AvailabilityTests(unittest.TestCase):
    def test_missing_unknown_and_bad_diagnostics_have_the_same_nonblocking_fallback(self):
        for raw in (None, "bad", [], {}, {**diagnostic(), "version": 2}, {**diagnostic(), "scope": "trip"},
                    {**diagnostic(), "observedAt": 2.5}, {**diagnostic(), "version": True}):
            self.assertIsNone(parse_diagnostics(raw))
            item = describe_measurement("telemetry.engineRpm", {"vehicle": {"availabilityDiagnostics": raw}})
            self.assertEqual(item["diagnostic_message"], MISSING)
            self.assertIn("Combustion-engine", item["meaning"])

    def test_bounded_diagnostics_reject_duplicates_unknown_status_and_future_observations(self):
        raw = diagnostic()
        self.assertEqual(parse_diagnostics(raw)["signals"]["ENGINE_RPM@0"]["status"], "NOT_EXPOSED")
        raw["signals"].append(copy.deepcopy(raw["signals"][0]))
        self.assertIsNone(parse_diagnostics(raw))
        self.assertIsNone(parse_diagnostics(diagnostic("future-status")))
        raw = diagnostic()
        raw["signals"][0]["observedAt"] = 3000
        self.assertIsNone(parse_diagnostics(raw))
        self.assertIsNone(parse_diagnostics("x" * 65537))

    def test_a_missing_listing_does_not_prove_unsupported_or_denied(self):
        item = describe_measurement("telemetry.engineRpm", {"vehicle": {"availabilityDiagnostics": diagnostic()}})
        self.assertIn("unsupported versus inaccessible", item["availability"][0]["explanation"])
        self.assertIn("historical", item["notice"])
        self.assertEqual(item["availability"][0]["permission_status"], "UNKNOWN")

    def test_fuel_and_engine_dependencies_are_separate_and_general(self):
        self.assertGreaterEqual(len(definitions()), 100)
        fuel = describe_measurement("trip.fuelUsage.movingFuelLiters")
        self.assertIn("telemetry.speedKph", fuel["inputs"])
        self.assertNotIn("telemetry.engineRpm", fuel["inputs"])
        self.assertIn("telemetry.engineRpm", describe_measurement("trip.fuelUsage.engineRunningSeconds")["inputs"])
        self.assertIn("not verified battery", describe_measurement("telemetry.batteryCapacityRetentionPercent")["meaning"])
        self.assertEqual(describe_measurement("future.metric")["diagnostic_message"], MISSING)


class AvailabilityIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.drive = FakeDrive()
        self.snapshot = await DriveRepository(self.drive, "car", asyncio.to_thread).refresh()
        self.coordinator = SimpleNamespace(data=self.snapshot, last_update_success=True,
            entry=SimpleNamespace(unique_id="car:dataset", entry_id="entry"))

    async def test_old_exports_and_bad_optional_metadata_keep_identical_readings(self):
        original = copy.deepcopy(self.snapshot.values())
        trip = copy.deepcopy(self.snapshot.trip)
        for raw in (None, {}, diagnostic(), {**diagnostic(), "version": 42}, "malformed"):
            # Fresh wrapper ensures optional catalog fields never leak through cached flattening.
            from dataclasses import replace
            catalog = copy.deepcopy(self.snapshot.catalog)
            catalog["vehicle"]["availabilityDiagnostics"] = raw
            candidate = replace(self.snapshot, catalog=catalog)
            self.assertEqual(candidate.values(), original)
            self.assertEqual(candidate.trip, trip)
            self.coordinator.data = candidate
            sensor = AAOSSensor(self.coordinator, "telemetry.powerKw")
            self.assertEqual(sensor.native_value, -3.2)
            self.assertFalse(any("availabilityDiagnostics" in key for key in candidate.values()))

    async def test_zero_false_and_null_stay_independent_of_diagnostic_state(self):
        self.snapshot.catalog["vehicle"]["availabilityDiagnostics"] = diagnostic("PERMISSION_NOT_GRANTED")
        speed = AAOSSensor(self.coordinator, "telemetry.speedKph")
        rpm = AAOSSensor(self.coordinator, "telemetry.engineRpm")
        self.assertEqual(speed.native_value, 0)
        self.assertIsNone(rpm.native_value)
        self.assertIn("permission", rpm.extra_state_attributes["signal_availability"][0]["explanation"].lower())
        diagnostic_entity = DataAvailabilitySensor(self.coordinator)
        self.assertEqual(diagnostic_entity.native_value, "Provided")
        self.assertEqual(diagnostic_entity._attr_entity_category, "diagnostic")
        self.snapshot.catalog["vehicle"].pop("availabilityDiagnostics")
        self.assertEqual(diagnostic_entity.native_value, "Not provided")
        self.assertEqual(diagnostic_entity.extra_state_attributes["description"], MISSING)

    async def test_corrupt_optional_metadata_cannot_bypass_catalog_checksum(self):
        catalog_name = next(name for name in self.drive.blobs if name.startswith("catalog-"))
        catalog = json.loads(self.drive.blobs[catalog_name])
        catalog["vehicle"]["availabilityDiagnostics"] = diagnostic()
        self.drive.blobs[catalog_name] = json.dumps(catalog).encode()
        with self.assertRaises(InvalidExport):
            await DriveRepository(self.drive, "car", asyncio.to_thread).refresh()
