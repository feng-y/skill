"""Include the shared contract suite in the existing Chief Time CI."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3] / "herdr-tools"
sys.path.insert(0, str(ROOT / "src"))

def load_tests(loader, tests, pattern):
    return unittest.TestLoader().discover(str(ROOT / "tests"), pattern="test_herdr_tools.py")
