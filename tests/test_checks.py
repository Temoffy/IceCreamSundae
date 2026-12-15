"""
Test checks for packtool.
Phase 4: Static checks and validation.
"""

import json
import zipfile
import pytest
from pathlib import Path
from unittest.mock import MagicMock

from source.checks import StaticChecker, ServerBooter, ClientBooter, AssertionChecker, CheckSuite, validate_pack, run_tests


class TestStaticChecker:
    """Test StaticChecker class."""

    def test_validate_index_valid(self):
        """Test valid index passes validation."""
        index = {
            "format_version": 1,
            "project_id": "ice-cream-sundae",
            "game_versions": ["1.20.1"],
            "minecraft_version": "23.42",
            "files": [
                {
                    "name": "mod1.jar",
                    "type": "file",
                    "method": 1,
                    "url": "https://example.com/mod1.jar",
                }
            ],
        }
        errors = StaticChecker.validate_index(index)
        assert errors == []

    def test_validate_index_missing_fields(self):
        """Test validation catches missing required fields."""
        index = {"format_version": 1}
        errors = StaticChecker.validate_index(index)
        assert any("Missing required field" in e for e in errors)
        assert any("Missing required field: project_id" in e for e in errors)
        assert any("Missing required field: game_versions" in e for e in errors)

    def test_validate_index_wrong_format_version(self):
        """Test validation catches wrong format version."""
        index = {
            "format_version": 2,
            "project_id": "test",
            "game_versions": ["1.20.1"],
            "minecraft_version": "23.42",
            "files": [{"name": "mod1.jar", "type": "file", "method": 1}],
        }
        errors = StaticChecker.validate_index(index)
        assert any("Invalid format version" in e for e in errors)

    def test_validate_index_invalid_file_type(self):
        """Test validation catches invalid file types."""
        index = {
            "format_version": 1,
            "project_id": "test",
            "game_versions": ["1.20.1"],
            "minecraft_version": "23.42",
            "files": [{"name": "mod1.jar", "type": "invalid", "method": 1}],
        }
        errors = StaticChecker.validate_index(index)
        assert any("file[0] type must be" in e for e in errors)

    def test_validate_mod_jars_valid(self):
        """Test valid mod list passes validation."""
        mods = [
            {"mod_id": "fabric-api", "file_name": "fabric-api.jar"},
            {"mod_id": "modloader", "file_name": "modloader.jar"},
        ]
        errors = StaticChecker.validate_mod_jars(mods, "1.20.1")
        assert errors == []

    def test_validate_mod_jars_missing_fields(self):
        """Test validation catches missing mod fields."""
        mods = [
            {"mod_name": "Missing ID mod"},  # missing mod_id
            {"mod_id": "Missing file mod"},  # missing file_name
        ]
        errors = StaticChecker.validate_mod_jars(mods, "1.20.1")
        assert any("Missing mod_id" in e for e in errors)
        assert any("Missing file_name" in e for e in errors)

    def test_validate_pack_structure_valid(self, tmp_path):
        """Test valid pack structure passes."""
        pack_path = tmp_path / "test_pack.mrpack"
        index = {"format_version": 1, "project_id": "test", "game_versions": ["1.20.1"], "minecraft_version": "23.42", "files": []}
        with zipfile.ZipFile(pack_path, "w") as zf:
            zf.writestr("index.json", json.dumps(index))
        
        errors = StaticChecker.validate_pack_structure(str(pack_path))
        assert errors == []

    def test_validate_pack_structure_invalid_zip(self, tmp_path):
        """Test invalid zip file is caught."""
        pack_path = tmp_path / "not_a_zip.txt"
        pack_path.write_text("not a zip")

        errors = StaticChecker.validate_pack_structure(str(pack_path))
        assert any("Not a valid zip file" in e for e in errors)

    def test_validate_pack_structure_missing_index(self, tmp_path):
        """Test missing index.json is caught."""
        pack_path = tmp_path / "test.mrpack"
        with zipfile.ZipFile(pack_path, "w") as zf:
            zf.writestr("mod1.jar", "fake mod")

        errors = StaticChecker.validate_pack_structure(str(pack_path))
        assert any("Missing index.json" in e for e in errors)


class TestServerBooter:
    """Test ServerBooter class."""

    def test_server_boot_success_patterns(self):
        """Test successful server boot patterns."""
        server = ServerBooter()
        logs = [
            "Done (main)\nServer stopped",
            "Server finished starting\nPreparing spawn",
            "Finished loading world",
        ]
        for log in logs:
            success, failure = server.test(log)
            assert success, f"Expected success for log containing server boot success"

    def test_server_boot_failure_patterns(self):
        """Test failed server boot patterns."""
        server = ServerBooter()
        logs = [
            "Failed to start server",
            "Exception in thread",
            "Server crashed",
        ]
        for log in logs:
            success, failure = server.test(log)
            assert not success, f"Expected failure for log containing server error"
            assert failure is not None, "Expected failure message"

    def test_server_boot_no_pattern(self):
        """Test server boot with no matching pattern."""
        server = ServerBooter()
        log = "Some random log output"
        success, failure = server.test(log)
        assert success, "Expected success when no pattern matches"
        assert failure is None


class TestClientBooter:
    """Test ClientBooter class."""

    def test_client_boot_success_patterns(self):
        """Test successful client boot patterns."""
        client = ClientBooter()
        logs = [
            "Main menu\nSuccessfully loaded",
            "Resource pack installed",
            "Player joined the server",
        ]
        for log in logs:
            success, failure = client.test(log)
            assert success, f"Expected success for client boot log"

    def test_client_boot_failure_patterns(self):
        """Test failed client boot patterns."""
        client = ClientBooter()
        logs = [
            "Exception in main thread",
            "Failed to start client",
            "Resource pack crash",
        ]
        for log in logs:
            success, failure = client.test(log)
            assert not success, f"Expected failure for client boot failure"
            assert failure is not None

    def test_client_boot_timeout(self):
        """Test client boot timeout."""
        client = ClientBooter()
        log = "No recognizable patterns"
        success, failure = client.test(log)
        assert not success, "Expected failure for timeout"
        assert failure == "timeout", "Expected timeout message"


class TestAssertionChecker:
    """Test AssertionChecker class."""

    def test_add_check(self):
        """Test adding checks."""
        checker = AssertionChecker()
        checker.add_check("key1", "expected1")
        checker.add_check("key2", "expected2", "equals")
        assert len(checker.checks) == 2

    def test_check_equals(self):
        """Test equals condition."""
        checker = AssertionChecker()
        result = checker.check("key1", "expected1", "expected1")
        assert result is True
        result = checker.check("key1", "expected1", "actual1")
        assert result is False

    def test_check_exists(self):
        """Test exists condition."""
        checker = AssertionChecker()
        result = checker.check("key1", "any_value", "exists", condition="exists")
        assert result is True
        result = checker.check("key1", "any_value", None, condition="exists")
        assert result is False

    def test_run_checks(self):
        """Test running multiple checks."""
        checker = AssertionChecker()
        checker.add_check("passing", "yes", "equals")
        checker.add_check("failing", "yes", "equals")
        checker.add_check("missing", "any_value", "exists")
        
        actual = {"passing": "yes", "failing": "no"}
        failures = checker.run_checks(actual)
        
        # Only 'failing' should fail - 'missing' key exists in actual dict
        assert len(failures) == 1
        assert any(f["key"] == "failing" for f in failures)


class TestCheckSuite:
    """Test CheckSuite class."""

    def test_run_all_valid(self):
        """Test running all checks on valid data."""
        suite = CheckSuite()
        index = {
            "format_version": 1,
            "project_id": "test",
            "game_versions": ["1.20.1"],
            "minecraft_version": "23.42",
            "files": [{"name": "mod.jar", "type": "file", "method": 1}],
        }
        mods = [{"mod_id": "mod1", "file_name": "mod1.jar"}]

        results = suite.run_all(index, mods)
        assert len(results) >= 2  # At least static checks
        assert all(r[1] for r in results), "All checks should pass"

    def test_run_all_with_server_log(self):
        """Test running checks with server log."""
        suite = CheckSuite()
        index = {"format_version": 1, "project_id": "test", "game_versions": [], "minecraft_version": "", "files": []}
        mods = []
        log = "Done (main)\nServer stopped"

        results = suite.run_all(index, mods, log)
        server_result = next(r for r in results if r[0] == "server_boot")
        assert server_result[1], "Server boot should succeed"

    def test_run_all_with_client_log(self):
        """Test running checks with client log."""
        suite = CheckSuite()
        index = {"format_version": 1, "project_id": "test", "game_versions": [], "minecraft_version": "", "files": []}
        mods = []
        log = "Main menu\nSuccessfully loaded"

        results = suite.run_all(index, mods, log)
        client_result = next(r for r in results if r[0] == "client_boot")
        assert client_result[1], "Client boot should succeed"

    def test_check_pack_valid(self, tmp_path):
        """Test checking a valid pack."""
        suite = CheckSuite()
        pack_path = tmp_path / "test.mrpack"
        index = {"format_version": 1, "project_id": "test", "game_versions": [], "minecraft_version": "", "files": []}
        with zipfile.ZipFile(pack_path, "w") as zf:
            zf.writestr("index.json", json.dumps(index))

        errors = suite.check_pack(str(pack_path))
        assert errors == []

    def test_check_pack_invalid(self, tmp_path):
        """Test checking an invalid pack."""
        suite = CheckSuite()
        pack_path = tmp_path / "invalid.txt"
        pack_path.write_text("not a valid pack")

        errors = suite.check_pack(str(pack_path))
        assert any("Not a valid zip file" in e for e in errors)


class TestValidatePack:
    """Test validate_pack convenience function."""

    def test_valid_pack(self, tmp_path):
        """Test validating a valid pack."""
        pack_path = tmp_path / "test.mrpack"
        index = {"format_version": 1, "project_id": "test", "game_versions": [], "minecraft_version": "", "files": []}
        with zipfile.ZipFile(pack_path, "w") as zf:
            zf.writestr("index.json", json.dumps(index))

        valid, errors = validate_pack(str(pack_path))
        assert valid is True
        assert errors == []

    def test_invalid_pack(self, tmp_path):
        """Test validating an invalid pack."""
        pack_path = tmp_path / "invalid.txt"
        pack_path.write_text("not a pack")

        valid, errors = validate_pack(str(pack_path))
        assert valid is False
        assert len(errors) > 0


class TestRunTests:
    """Test run_tests convenience function."""

    def test_run_all_pass(self):
        """Test running tests that all pass."""
        index = {
            "format_version": 1,
            "project_id": "test",
            "game_versions": ["1.20.1"],
            "minecraft_version": "23.42",
            "files": [{"name": "mod.jar", "type": "file", "method": 1}],
        }
        mods = [{"mod_id": "mod1", "file_name": "mod1.jar"}]

        results = run_tests(index, mods)
        assert len(results) >= 2
        assert all(r[1] for r in results)

    def test_run_all_with_failure(self):
        """Test running tests that include a failure."""
        # Invalid index format
        index = {"format_version": 2}  # Wrong format version
        mods = []

        results = run_tests(index, mods)
        static_result = next(r for r in results if r[0] == "static_index")
        assert not static_result[1], "Should detect invalid format version"
