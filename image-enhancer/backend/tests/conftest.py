# conftest.py — shared pytest configuration
import pytest

# Make all tests use asyncio by default
pytest_plugins = ["pytest_asyncio"]
