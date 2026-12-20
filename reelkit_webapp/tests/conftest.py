"""No test may reach the network or see a real key."""
import os
import socket
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# set (not deleted), so .env cannot fill them in again
os.environ["GEMINI_FREE_KEY"] = ""
os.environ["GEMINI_TEXT_MODEL"] = ""


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(self, address, *a):
        raise AssertionError(f"a test tried to reach the network: {address}")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
