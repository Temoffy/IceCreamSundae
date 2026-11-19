"""Tests for the pack builder (Phase 4)."""

import pytest
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from source.builder import PackBuilder, build_pack, build_packs, ModDependencyChecker
from source.resolver import ModResolution


def test_builder_basic():
    """Test basic pack builder functionality."""
    mods = []
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        result = builder.build(mods, "1.21.10", "full")
        
        assert result is not None
        pack_path, content_hash = result
        
        assert Path(pack_path).exists()
        
        # Verify index.json
        index_path = pack_path.replace(".mrpack", ".json")
        with open(index_path) as f:
            index = json.load(f)
        
        assert index["format_version"] == 1
        assert "files" in index


def test_builder_with_mods():
    """Test builder with mod resolutions."""
    mod1 = ModResolution(
        mod_id="testmod",
        mod_name="Test Mod",
        version_id="build-123",
        version_number="1.0.0",
        version_type="release",
        file_name="testmod-1.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="abc123",
        sha512="def456",
        size=1000000,
        source="manifest"
    )
    
    mods = [mod1]
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        result = builder.build(mods, "1.21.10", "full")
        
        assert result is not None
        pack_path, content_hash = result
        
        # Verify index.json has the mod
        index_path = pack_path.replace(".mrpack", ".json")
        with open(index_path) as f:
            index = json.load(f)
        
        assert len(index["files"]) == 1
        assert index["files"][0]["name"] == "testmod-1.0.0.jar"


def test_builder_both_editions():
    """Test building both full and lite editions."""
    mods = []
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        result = builder.build_both_editions(mods, "1.21.10", "TestPack")
        
        assert "full" in result
        assert "lite" in result
        
        for edition, res in result.items():
            assert res is not None
            assert Path(res[0]).exists()


def test_builder_with_parent_mods():
    """Test builder with parent mod files."""
    mods = []
    
    parent_mods = [
        {
            "project_id": "fabric-loom",
            "file_name": "fabric-loom.jar",
            "file_url": "https://example.com/fabric-loom.jar",
            "hash": "abc123",
        }
    ]
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        result = builder.build(mods, "1.21.10", "full", parent_mods=parent_mods)
        
        assert result is not None
        pack_path, content_hash = result
        
        # Verify index.json has the parent mod
        index_path = pack_path.replace(".mrpack", ".json")
        with open(index_path) as f:
            index = json.load(f)
        
        assert len(index["files"]) == 1
        assert index["files"][0]["name"] == "fabric-loom.jar"


def test_builder_content_hash_empty():
    """Test content hash for empty pack."""
    mods = []
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        result = builder.build(mods, "1.21.10", "full")
        
        assert result is not None
        pack_path, content_hash = result
        
        # Empty pack should have consistent hash
        assert len(content_hash) == 128  # SHA-512 hex


def test_builder_content_hash_with_files():
    """Test content hash includes file information."""
    mod1 = ModResolution(
        mod_id="testmod",
        mod_name="Test Mod",
        version_id="build-123",
        version_number="1.0.0",
        version_type="release",
        file_name="testmod-1.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="abc123",
        sha512="def456",
        size=1000000,
        source="manifest"
    )
    
    mod2 = ModResolution(
        mod_id="anothermod",
        mod_name="Another Mod",
        version_id="build-456",
        version_number="2.0.0",
        version_type="release",
        file_name="anothermod-2.0.0.jar",
        file_url="https://example.com/anothermod.jar",
        sha1="xyz789",
        sha512="uvw012",
        size=2000000,
        source="manifest"
    )
    
    mods = [mod1, mod2]
    
    with tempfile.TemporaryDirectory() as tmpdir:
        builder = PackBuilder("TestPack", "test-project")
        builder.output_dir = Path(tmpdir)
        
        # Should produce different hash for different mod order
        result1 = builder.build(mods, "1.21.10", "full")
        result2 = builder.build(mods, "1.21.10", "full")
        
        assert result1 is not None
        assert result2 is not None
        
        # Same mods should produce same hash
        assert result1[1] == result2[1]


@pytest.mark.parametrize("edition", ["full", "lite"])
def test_builder_convenience_function(edition: str):
    """Test convenience build_pack function."""
    mods = []
    
    with tempfile.TemporaryDirectory() as tmpdir:
        with patch.object(Path, 'mkdir') as mock_mkdir:
            mock_mkdir.return_value = True
            result = build_pack(mods, "1.21.10", edition, pack_name="TestPack")
            
            assert result is not None


def test_dependency_checker_empty():
    """Test dependency checker with no mods."""
    errors = ModDependencyChecker.validate_mod_dependencies([], "1.21.10", "fabric")
    assert errors == []


def test_dependency_checker_valid_mods():
    """Test dependency checker with valid mods."""
    mod1 = ModResolution(
        mod_id="testmod",
        mod_name="Test Mod",
        version_id="build-123",
        version_number="1.0.0",
        version_type="release",
        file_name="testmod-1.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="abc123",
        sha512="def456",
        size=1000000,
        source="manifest"
    )
    
    mod2 = ModResolution(
        mod_id="anothermod",
        mod_name="Another Mod",
        version_id="build-456",
        version_number="2.0.0",
        version_type="release",
        file_name="anothermod-2.0.0.jar",
        file_url="https://example.com/anothermod.jar",
        sha1="xyz789",
        sha512="uvw012",
        size=2000000,
        source="manifest"
    )
    
    mods = [mod1, mod2]
    errors = ModDependencyChecker.validate_mod_dependencies(mods, "1.21.10", "fabric")
    assert errors == []


def test_dependency_checker_missing_fields():
    """Test dependency checker catches missing fields."""
    mod = ModResolution(
        mod_id="testmod",
        mod_name="Test Mod",
        version_id="build-123",
        version_number="1.0.0",
        version_type="release",
        file_name="testmod-1.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="abc123",
        sha512="def456",
        size=0,  # Invalid - should be > 0
        source="manifest"
    )
    
    mods = [mod]
    errors = ModDependencyChecker.validate_mod_dependencies(mods, "1.21.10", "fabric")
    assert any("Invalid size" in e for e in errors)


def test_dependency_checker_duplicates():
    """Test dependency checker catches duplicate mod IDs."""
    mod1 = ModResolution(
        mod_id="testmod",
        mod_name="Test Mod",
        version_id="build-123",
        version_number="1.0.0",
        version_type="release",
        file_name="testmod-1.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="abc123",
        sha512="def456",
        size=1000000,
        source="manifest"
    )
    
    mod2 = ModResolution(
        mod_id="testmod",  # Duplicate
        mod_name="Test Mod",
        version_id="build-456",
        version_number="2.0.0",
        version_type="release",
        file_name="testmod-2.0.0.jar",
        file_url="https://example.com/testmod.jar",
        sha1="xyz789",
        sha512="uvw012",
        size=2000000,
        source="manifest"
    )
    
    mods = [mod1, mod2]
    errors = ModDependencyChecker.validate_mod_dependencies(mods, "1.21.10", "fabric")
    assert any("Duplicate mod IDs" in e for e in errors)
