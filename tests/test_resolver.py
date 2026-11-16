"""Tests for the mod resolver (Phase 3)."""

import pytest
from source.resolver import ModResolver, ResolutionResult, ReportFormatter
from source.models import ModConfig


def test_resolver_basic():
    """Test basic resolver functionality without Modrinth."""
    mods = [
        {"id": "fabric-api", "name": "Fabric API", "versions": ["26.2"]},
        {"id": "elytra-armor", "name": "Armored Elytra", "versions": ["26.2"]},
        {"id": "capes", "name": "Capes", "exclude": True},
    ]
    
    resolver = ModResolver(
        mods=mods,
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    result = resolver.resolve("26.2", "full")
    
    assert result is not None
    assert len(result.missing_mods) == 2  # fabric-api and elytra-armor
    assert result.completeness == 0.0  # No builds found


def test_resolver_lite_filtering():
    """Test that lite edition filters out non-lite mods."""
    from unittest.mock import patch, MagicMock
    
    # Mock Modrinth API to return builds
    mock_build = MagicMock()
    mock_build.id = "build-123"
    mock_build.version_number = "1.0.0"
    mock_build.version_type = "release"
    mock_build.files = [{"name": "mod.jar", "url": "https://example.com/mod.jar", "hash": "abc123"}]
    
    mods = [
        {"id": "fabric-api", "name": "Fabric API", "versions": ["26.2"], "lite": True},
        {"id": "faithful-32x", "name": "Faithful 32x", "versions": ["26.2"], "lite": False},
        {"id": "elytra-armor", "name": "Armored Elytra", "versions": ["26.2"]},
    ]
    
    resolver = ModResolver(
        mods=mods,
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    # Mock the modrinth client
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = mock_build
        
        full_result = resolver.resolve("26.2", "full")
        lite_result = resolver.resolve_lite(full_result)
        
        # Full should have all mods
        assert len(full_result.mods) == 3
        # Lite should exclude faithful-32x
        assert len(lite_result.mods) == 2
        assert lite_result.mods[0].mod_id == "fabric-api"
        assert lite_result.mods[1].mod_id == "elytra-armor"


def test_resolver_report_format():
    """Test that resolution reports are formatted correctly."""
    mods = [
        {"id": "fabric-api", "name": "Fabric API"},
        {"id": "elytra-armor", "name": "Armored Elytra"},
    ]
    
    resolver = ModResolver(
        mods=mods,
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    result = resolver.resolve("26.2", "full")
    report = ReportFormatter.format_summary([result])
    
    assert "26.2 (full)" in report
    assert "0%" in report
    assert "Missing" in report


def test_resolver_with_parent_mods():
    """Test resolver with parent mod versions."""
    mods = [
        {"id": "fabric-api", "name": "Fabric API", "versions": ["26.2"]},
    ]
    
    parent_versions = [
        {
            "project_id": "fabric-loom",
            "version_id": "abc123",
            "version_number": "1.0",
            "version_type": "release",
            "file_name": "fabric-loom.jar",
            "file_url": "https://example.com/fabric-loom.jar",
            "sha1": "abc123",
            "sha512": "def456",
            "size": 1000000,
        }
    ]
    
    resolver = ModResolver(
        mods=mods,
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    result = resolver.resolve("26.2", "full", parent_versions=parent_versions)
    
    # fabric-api is not in parent, so it should be missing
    assert len(result.missing_mods) == 1


@pytest.mark.parametrize("channel", ["release", "beta", "alpha"])
def test_resolver_with_mock_modrinth(channel: str):
    """Test resolver with mock Modrinth API responses."""
    from unittest.mock import patch, MagicMock
    
    # Create mock Modrinth API response
    mock_build = MagicMock()
    mock_build.id = "build-123"
    mock_build.version_number = "1.0.0"
    mock_build.version_type = channel
    mock_build.files = [{"name": "mod.jar", "url": "https://example.com/mod.jar", "hash": "abc123"}]
    
    resolver = ModResolver(
        mods=[{"id": "testmod", "name": "Test Mod", "versions": ["26.2"]}],
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": channel}
    )
    
    # Mock the modrinth client
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = mock_build
        
        result = resolver.resolve("26.2", "full")
        
        assert len(result.mods) == 1
        assert result.mods[0].mod_id == "testmod"
        assert result.mods[0].version_number == "1.0.0"
        assert result.completeness == 100.0
