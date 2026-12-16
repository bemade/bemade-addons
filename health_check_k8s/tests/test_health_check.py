# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html).
"""
Test cases for health_check_k8s module.

Use Case 1: Healthy System (/health/ready)
==========================================
When database and filestore are accessible, the health check returns success.

Acceptance Criteria:
- Returns HTTP 200 when all checks pass
- Response is JSON with status, database, and filestore details
- Database check includes response time in milliseconds
- Does not require authentication
- Logs are suppressed by default to avoid noise

Use Case 2: Database Failure
============================
When the database connection fails or query times out, the health check
returns unhealthy.

Acceptance Criteria:
- Returns HTTP 503 when database query fails
- Response JSON includes database.ok = false
- Actually executes a query (SELECT 1), not just connection check
- Works for stale connections after PostgreSQL failover

Use Case 3: Filestore Inaccessibility
=====================================
When the filestore becomes inaccessible (NFS mount failure, permissions),
the health check returns unhealthy.

Acceptance Criteria:
- Returns HTTP 503 when filestore is not writable
- Response JSON includes filestore.ok = false
- Check opens a file for writing (not just os.access check)

Use Case 4: Empty Data Directory
================================
A missing filestore folder can mean that the volume didn't mount properly, so
it fails the check by default. On an instance whose attachments are stored
elsewhere and whose data directory is a fresh, empty volume, it is normal: the
folder doesn't exist until Odoo first writes to it. Such an instance sets
``health_check_create_filestore`` in its configuration file.

Acceptance Criteria:
- By default, a missing folder fails the check and is not created
- With the option, it is created, and the check passes
- Nothing but the folder is left behind
"""

import os
import tempfile
from unittest.mock import patch

from odoo.tests.common import HttpCase, TransactionCase
from odoo.tools import config
from odoo.tools.misc import mute_logger

from odoo.addons.health_check_k8s.controllers.health import HealthController

HEALTH_LOGGER = "odoo.addons.health_check_k8s.controllers.health"


class TestHealthCheckEndpoint(HttpCase):
    """Integration tests for the /health/ready endpoint."""

    def test_healthy_system_returns_200(self):
        """Use Case 1: When all checks pass, return HTTP 200 with JSON."""
        response = self.url_open("/health/ready", timeout=10)
        self.assertEqual(response.status_code, 200)

        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertTrue(data["database"]["ok"])
        self.assertIn("time_ms", data["database"])
        self.assertTrue(data["filestore"]["ok"])

    def test_healthy_system_no_auth_required(self):
        """Use Case 1: Endpoint does not require authentication."""
        response = self.url_open("/health/ready", timeout=10)
        self.assertEqual(response.status_code, 200)


class TestHealthCheckUnit(TransactionCase):
    """Unit tests for health check methods."""

    def setUp(self):
        super().setUp()
        self.controller = HealthController()

    def test_check_database_success(self):
        """Database check returns ok=True when query succeeds."""
        result = self.controller._check_database(cr=self.env.cr)

        self.assertTrue(result["ok"])
        self.assertIn("time_ms", result)
        self.assertIsInstance(result["time_ms"], float)

    def test_check_database_failure_timeout(self):
        """Use Case 2: Database check returns ok=False when query times out.

        We use PostgreSQL's statement_timeout to simulate a slow/hung database.
        The controller runs SELECT 1, but we patch it to run pg_sleep instead.
        """
        new_cr = self.registry.cursor()
        try:
            new_cr.execute("SET statement_timeout = '1ms'")
            original_execute = new_cr.__class__.execute

            def slow_execute(cr_self, query, *args, **kwargs):
                if query == "SELECT 1":
                    query = "SELECT pg_sleep(0.1)"
                return original_execute(cr_self, query, *args, **kwargs)

            with (
                patch.object(new_cr.__class__, "execute", slow_execute),
                mute_logger("odoo.sql_db", HEALTH_LOGGER),
            ):
                result = self.controller._check_database(cr=new_cr)

            self.assertFalse(result["ok"])
            self.assertIn("error", result)
            self.assertIn("timeout", result["error"].lower())
        finally:
            new_cr.close()

    def test_check_filestore_success(self):
        """Filestore check returns ok=True when path is writable."""
        result = self.controller._check_filestore(dbname=self.env.cr.dbname)

        self.assertTrue(result["ok"])

    def test_check_filestore_failure(self):
        """Use Case 3: Filestore check returns ok=False when path is not writable.

        A path below a regular file can't be created by anyone, root included.
        """
        with (
            tempfile.NamedTemporaryFile() as regular_file,
            patch.object(config, "filestore", return_value=f"{regular_file.name}/db"),
            mute_logger(HEALTH_LOGGER),
        ):
            result = self.controller._check_filestore(dbname=self.env.cr.dbname)

        self.assertFalse(result["ok"])
        self.assertIn("error", result)

    def _check_missing_folder(self, option):
        """Run the check on a missing folder; return (result, folder exists)."""
        with tempfile.TemporaryDirectory() as data_dir:
            path = os.path.join(data_dir, "filestore", "db")
            with (
                patch.object(config, "filestore", return_value=path),
                patch.dict(config.options, option),
            ):
                result = self.controller._check_filestore(dbname="db")
            if os.path.isdir(path):
                self.assertEqual(os.listdir(path), [])
            return result, os.path.isdir(path)

    def test_check_filestore_missing_folder_fails_by_default(self):
        """Use Case 4: A missing folder is reported, and not created."""
        for option in ({}, {"health_check_create_filestore": "False"}):
            with self.subTest(option=option), mute_logger(HEALTH_LOGGER):
                result, created = self._check_missing_folder(option)
                self.assertFalse(result["ok"])
                self.assertFalse(created)

    def test_check_filestore_missing_folder_created_on_request(self):
        """Use Case 4: With the option, a missing folder is created."""
        result, created = self._check_missing_folder(
            {"health_check_create_filestore": "True"}
        )
        self.assertEqual(result, {"ok": True})
        self.assertTrue(created)
