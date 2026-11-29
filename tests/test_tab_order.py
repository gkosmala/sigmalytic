"""Futures Market Data sits right before the ES/SPX/VX Terminal, which sits right before the Heat Map."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend"))


def test_futures_then_terminal_then_heat_map():
    import app as dash_app
    keys = [k for k, _ in dash_app.ALL_TABS]
    i = keys.index("futures")
    assert keys[i:i + 3] == ["futures", "es_terminal", "heatmap"]
    assert keys.count("futures") == 1
