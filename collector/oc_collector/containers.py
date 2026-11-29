from pathlib import Path
from typing import List, Optional, Set
from oc_collector.config import ContainerRule


class CollectorContainerResolver:
    """Resolves container name using:
    1. Config container_rules (match_path as substring or prefix)
    2. Git root folder name if inside a git repository
    3. First folder under the allowlisted root
    4. Fallback to folder name
    """

    def __init__(
        self,
        container_rules: Optional[List[ContainerRule]] = None,
        allowlisted_roots: Optional[List[str]] = None,
    ) -> None:
        self.container_rules = container_rules or []
        self.allowlisted_roots = [
            Path(r).resolve() for r in (allowlisted_roots or [])
        ]
        self._active_containers: Set[str] = set()

    def resolve(self, file_path: Path | str) -> str:
        p = Path(file_path).resolve()
        path_str = str(p).replace("\\", "/")

        # 1. Config rules
        for rule in self.container_rules:
            clean_match = rule.match_path.replace("\\", "/")
            if clean_match in path_str:
                return rule.name

        # 2. Git root folder name if inside a git repository
        git_root = self.find_git_root(p)
        if git_root:
            return git_root.name

        # 3. First folder under allowlisted root
        for root in self.allowlisted_roots:
            try:
                rel = p.relative_to(root)
                parts = rel.parts
                if len(parts) > 1:
                    return parts[0]
                elif len(parts) == 1:
                    # File directly under the root: use the root folder name
                    return root.name or "workspace"
            except ValueError:
                continue

        # 4. Fallback to immediate parent directory name
        return p.parent.name or "workspace"

    def get_container_root(self, file_path: Path | str) -> Path:
        """Find the root path of the container for file_path."""
        p = Path(file_path).resolve()
        # Check git root
        git_root = self.find_git_root(p)
        if git_root:
            return git_root

        # Check allowlisted roots
        for root in self.allowlisted_roots:
            try:
                rel = p.relative_to(root)
                parts = rel.parts
                if len(parts) > 1:
                    return root / parts[0]
                return root
            except ValueError:
                continue

        return p.parent if p.is_file() else p

    def get_relative_path(self, file_path: Path | str) -> str:
        """Return the relative path from the container root, formatted with forward slashes."""
        p = Path(file_path).resolve()
        c_root = self.get_container_root(p)
        try:
            rel = p.relative_to(c_root)
            return str(rel).replace("\\", "/")
        except ValueError:
            return p.name

    def mark_active(self, container: str) -> bool:
        """Marks container active in session. Returns True if first time seen."""
        if container not in self._active_containers:
            self._active_containers.add(container)
            return True
        return False

    @staticmethod
    def find_git_root(path: Path) -> Optional[Path]:
        curr = path if path.is_dir() else path.parent
        while curr != curr.parent:
            if (curr / ".git").exists():
                return curr
            curr = curr.parent
        if (curr / ".git").exists():
            return curr
        return None
