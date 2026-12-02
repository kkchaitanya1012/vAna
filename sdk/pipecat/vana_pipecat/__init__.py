"""vAna for Pipecat: per-turn latency, transcript and cost for any Pipecat voice bot."""

from vana_pipecat.events import ApiEvents
from vana_pipecat.ingest import VanaObserver
from vana_pipecat.observer import SessionMetricsObserver

__all__ = ["ApiEvents", "SessionMetricsObserver", "VanaObserver"]
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("vana-pipecat")  # single source: pyproject.toml
except PackageNotFoundError:  # running from a source checkout that was not installed
    __version__ = "0.0.0"
