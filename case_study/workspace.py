"""Tiny buggy workspace used by the case-study coding agent."""

from __future__ import annotations

from pathlib import Path

BUGGY_SEARCH = '''\
def binary_search(arr, target):
    """Return index of target in sorted arr, or -1."""
    # Bug: lo starts at 1, so the first element is never found.
    lo, hi = 1, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
'''

FIXED_SEARCH = '''\
def binary_search(arr, target):
    """Return index of target in sorted arr, or -1."""
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1
'''

TEST_CODE = '''\
from search import binary_search

def main():
    assert binary_search([1, 3, 5, 7, 9], 7) == 3
    assert binary_search([1, 3, 5, 7, 9], 2) == -1
    assert binary_search([1, 3, 5], 1) == 0
    assert binary_search([1, 3, 5], 5) == 2
    print("ok")

if __name__ == "__main__":
    main()
'''


def materialize(root: Path, fixed: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "search.py").write_text(FIXED_SEARCH if fixed else BUGGY_SEARCH, encoding="utf-8")
    (root / "test_search.py").write_text(TEST_CODE, encoding="utf-8")
    (root / "README.md").write_text(
        "Find and fix the off-by-one bug in binary_search so tests pass.\n",
        encoding="utf-8",
    )
    return root
