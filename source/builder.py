"""
Pack builder for Fabric modpacks.
Phase 4: Builder and static checks for both editions.
"""

import hashlib
import json
import zipfile
from typing import List, Dict, Optional, Any
from pathlib import Path

from source.resolver import ModResolution
from source.models import ModrinthVersion


class PackBuilder:
    """Builds .mrpack files for both full and lite editions."""
    
    def __init__(self, pack_name: str, project_id: str):
        self.pack_name = pack_name
        self.project_id = project_id
        self.output_dir = Path("build/packs")
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def build(
        self,
        mods: List[ModResolution],
        minecraft_version: str,
        edition: str,
        parent_mods: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[tuple[str, str]]:
        """
        Build a .mrpack file.
        
        Args:
            mods: List of mod resolution results from the resolver
            minecraft_version: The Minecraft version (e.g., "26.2")
            edition: "full" or "lite"
            parent_mods: List of parent mod dicts (optional)
        
        Returns:
            Tuple of (pack_path, content_hash) if successful, None if failed.
        """
        pack_path = self.output_dir / f"{self.pack_name}_{minecraft_version}_{edition}.mrpack"
        
        try:
            index = self._build_index(mods, minecraft_version, edition, parent_mods)
        except Exception as e:
            print(f"  Failed to build index: {e}")
            return None
        
        index_path = self.output_dir / f"{self.pack_name}_{minecraft_version}_{edition}.json"
        with open(index_path, "w") as f:
            json.dump(index, f, indent=2)
        
        # Create the pack
        try:
            with zipfile.ZipFile(pack_path, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("index.json", json.dumps(index))
                # Note: In full implementation, we'd download and include jar files here
                # For Phase 4, we just validate the structure
        
            # Compute content hash based on the actual files in the index
            content_hash = self._compute_content_hash(index)
            return str(pack_path), content_hash
        except Exception as e:
            print(f"  Failed to create pack: {e}")
            return None
    
    def build_both_editions(
        self,
        mods: List[ModResolution],
        minecraft_version: str,
        pack_name: str,
        parent_mods: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Optional[tuple[str, str]]]:
        """
        Build both full and lite editions.
        
        Args:
            mods: List of mod resolution results from the resolver
            minecraft_version: The Minecraft version (e.g., "26.2")
            pack_name: Name of the pack
            parent_mods: List of parent mod dicts (optional)
        
        Returns:
            Dict mapping edition name to (pack_path, content_hash) or None.
        """
        results = {}
        
        for edition in ["full", "lite"]:
            print(f"  Building {edition} edition...")
            result = self.build(mods, minecraft_version, edition, parent_mods)
            results[edition] = result
            if result:
                print(f"    ✓ Built: {result[0]}")
                print(f"    ✓ Content hash: {result[1]}")
            else:
                print(f"    ✗ Failed for {edition}")
        
        return results
    
    def _build_index(
        self,
        mods: List[ModResolution],
        minecraft_version: str,
        edition: str,
        parent_mods: Optional[List[Dict[str, Any]]] = None
    ) -> Dict:
        """Build the pack index."""
        # Combine resolved mods with parent mods
        all_files = []
        
        # Add resolved mods first
        for mod in mods:
            all_files.append({
                "name": mod.file_name,
                "type": "file",
                "method": 1,
                "url": mod.file_url,
                "project_id": mod.mod_id
            })
        
        # Add parent mods that weren't resolved (they might be required for the pack)
        if parent_mods:
            for parent_mod in parent_mods:
                parent_id = parent_mod.get("project_id", parent_mod.get("id", ""))
                # Check if this parent mod is already included
                already_included = any(f.get("project_id") == parent_id for f in all_files)
                if not already_included:
                    all_files.append({
                        "name": parent_mod.get("file_name", "mod.jar"),
                        "type": "file",
                        "method": 1,
                        "url": parent_mod.get("file_url", ""),
                        "project_id": parent_id
                    })
        
        # Determine project_id
        project_id = self.project_id or "fabric"
        
        return {
            "project_id": project_id,
            "game_versions": [minecraft_version],
            "minecraft_version": minecraft_version,
            "format_version": 1,
            "files": all_files
        }
    
    def _compute_content_hash(self, index: Dict) -> str:
        """Compute a deterministic content hash from the pack index."""
        entries = []
        
        for file_entry in index.get("files", []):
            file_name = file_entry.get("name", "")
            # Use hash from file entry if available, otherwise use filename as placeholder
            sha512 = file_entry.get("hash", file_entry.get("url", ""))
            entry = f"{file_name}:{sha512}"
            entries.append(entry)
        
        content = "\n".join(sorted(entries))
        return hashlib.sha512(content.encode()).hexdigest()
    
    def validate_index(self, index: Dict) -> List[str]:
        """Validate pack index."""
        errors = []
        
        if index.get("format_version") != 1:
            errors.append(f"Invalid format version (expected 1, got: {index.get('format_version')})")
        
        required = ["project_id", "game_versions", "minecraft_version", "files"]
        for field in required:
            if field not in index:
                errors.append(f"Missing required field: {field}")
        
        for file_entry in index.get("files", []):
            if file_entry.get("method") not in [1, 2]:
                errors.append(f"Invalid method for file: {file_entry.get('name')}")
        
        return errors


def build_pack(
    mods: List[ModResolution],
    minecraft_version: str,
    edition: str,
    pack_name: str = "IceCreamSundae",
    project_id: str = "ice-cream-sundae",
    parent_mods: Optional[List[Dict[str, Any]]] = None
) -> Optional[tuple[str, str]]:
    """
    Build a pack from mod resolution results.
    
    Convenience function for building single editions.
    
    Args:
        mods: List of mod resolution results from the resolver
        minecraft_version: The Minecraft version
        edition: "full" or "lite"
        pack_name: Name of the pack
        project_id: Modrinth project ID
        parent_mods: List of parent mod dicts (optional)
    
    Returns:
        Tuple of (pack_path, content_hash) or None.
    """
    builder = PackBuilder(pack_name, project_id)
    return builder.build(mods, minecraft_version, edition, parent_mods)


def build_packs(
    mods: List[ModResolution],
    minecraft_version: str,
    pack_name: str = "IceCreamSundae",
    project_id: str = "ice-cream-sundae",
    parent_mods: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Optional[tuple[str, str]]]:
    """
    Build both full and lite editions from mod resolution results.
    
    Args:
        mods: List of mod resolution results from the resolver
        minecraft_version: The Minecraft version
        pack_name: Name of the pack
        project_id: Modrinth project ID
        parent_mods: List of parent mod dicts (optional)
    
    Returns:
        Dict mapping edition name to (pack_path, content_hash) or None.
    """
    builder = PackBuilder(pack_name, project_id)
    return builder.build_both_editions(mods, minecraft_version, pack_name, parent_mods)
