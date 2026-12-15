"""Tests for the mod resolver (Phase 3)."""

from unittest.mock import patch, MagicMock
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
    
    # Mock API to return no builds (simulating old versions)
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = None
        
        result = resolver.resolve("26.2", "full")
        
        assert result is not None
        assert len(result.missing_mods) == 2  # fabric-api and elytra-armor
        assert result.completeness == 0.0  # No builds found


def test_resolver_lite_filtering():
    """Test that lite edition filters out non-lite mods."""
    # Create a proper mock that simulates the Modrinth API response
    mock_build = MagicMock()
    mock_build.id = "build-123"
    mock_build.version_number = "1.0.0"
    mock_build.version_type = "release"
    mock_build.primary_file = MagicMock(
        filename="mod.jar",
        url="https://example.com/mod.jar",
        hashes={"sha1": "abc123", "sha512": "def456"},
        size=12345,
    )
    
    # Mock the project info that gets used to overwrite some fields
    mock_project = MagicMock()
    mock_project.project_type = "mod"
    mock_project.client_side = "supported"
    mock_project.server_side = "supported"
    
    # Create resolver first, then patch its modrinth
    resolver = ModResolver(
        mods=[
            {"id": "fabric-api", "name": "Fabric API", "versions": ["26.2"], "lite": True},
            {"id": "faithful-32x", "name": "Faithful 32x", "versions": ["26.2"], "lite": False},
            {"id": "elytra-armor", "name": "Armored Elytra", "versions": ["26.2"]},
        ],
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    # Patch both get_newest_version and get_project on the resolver instance
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = mock_build
        mock_api.get_project.return_value = mock_project
        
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
    
    # Mock API to return no builds
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = None
        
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
    
    # Mock API to return no builds for fabric-api (not in parent)
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = None
        
        result = resolver.resolve("26.2", "full", parent_versions=parent_versions)
        
        # fabric-api is not in parent, so it should be missing
        assert len(result.missing_mods) == 1


def test_resolver_with_mock_modrinth():
    """Test resolver with mock Modrinth API responses."""
    # Create a proper mock that simulates the Modrinth API response
    mock_build = MagicMock()
    mock_build.id = "build-123"
    mock_build.version_number = "1.0.0"
    mock_build.version_type = "release"
    mock_build.primary_file = MagicMock(
        filename="mod.jar",
        url="https://example.com/mod.jar",
        hashes={"sha1": "abc123", "sha512": "def456"},
        size=12345,
    )
    
    # Mock the project info
    mock_project = MagicMock()
    mock_project.project_type = "mod"
    mock_project.client_side = "supported"
    mock_project.server_side = "supported"
    
    resolver = ModResolver(
        mods=[{"id": "testmod", "name": "Test Mod", "versions": ["26.2"]}],
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    # Mock both get_newest_version and get_project on the resolver instance
    with patch.object(resolver, 'modrinth') as mock_api:
        mock_api.get_newest_version.return_value = mock_build
        mock_api.get_project.return_value = mock_project
        
        result = resolver.resolve("26.2", "full")
        
        assert len(result.mods) == 1
        assert result.mods[0].mod_id == "testmod"
        assert result.mods[0].version_number == "1.0.0"
        assert result.completeness == 100.0


def test_resolver_with_mock_modrinth_channels():
    """Test resolver with mock Modrinth API responses for different channels."""
    import pytest
    
    # Create a helper function for mock builds
    def create_mock_build(version_type: str):
        mock_build = MagicMock()
        mock_build.id = "build-123"
        mock_build.version_number = "1.0.0"
        mock_build.version_type = version_type
        mock_build.primary_file = MagicMock(
            filename="mod.jar",
            url="https://example.com/mod.jar",
            hashes={"sha1": "abc123", "sha512": "def456"},
            size=12345,
        )
        return mock_build
    
    def create_mock_project():
        mock_project = MagicMock()
        mock_project.project_type = "mod"
        mock_project.client_side = "supported"
        mock_project.server_side = "supported"
        return mock_project
    
    resolver = ModResolver(
        mods=[{"id": "testmod", "name": "Test Mod", "versions": ["26.2"]}],
        parent_project_id="fabulously-optimized",
        manifest_settings={"completeness": {"alpha_at": 50}, "channel": "release"}
    )
    
    # Test all channels
    for channel in ["release", "beta", "alpha"]:
        mock_build = create_mock_build(channel)
        mock_project = create_mock_project()
        
        with patch.object(resolver, 'modrinth') as mock_api:
            mock_api.get_newest_version.return_value = mock_build
            mock_api.get_project.return_value = mock_project
            
            result = resolver.resolve("26.2", "full")
            
            assert len(result.mods) == 1
            assert result.mods[0].mod_id == "testmod"
            assert result.completeness == 100.0
