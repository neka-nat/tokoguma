"""Pi-side PWR1 handshake. Pure state machine, no GPIO or motor I/O.

Call from the control loop. BCM23 is an output initially low, BCM24 an input
with pull-up. Both are referenced to Pi ground. Times are monotonic integer
milliseconds. The caller owns the separate operator motion permission.
"""

from dataclasses import dataclass
from enum import Enum, auto

HEARTBEAT_MS = 20
MAX_SAMPLE_MS = 8
QUIET_MS = 250
# Three 36 ms active / 124 ms inactive pairs distinguish the new
# contact check from the r0.4 train before either end can qualify.
RUN_GAP = (4, 28)
RUN_ACTIVE = (26, 56)
# The last 56 ms of the load cover 24 ms active, 16 ms inactive and
# 16 ms active. Require an inactive gap after the last PB3 recheck
# before trusting the sixth low. A stuck low during the load fails.
QUALIFY_LIMITS = ((24, 52), (100, 148)) * 3 + ((12, 36), RUN_GAP, RUN_GAP, RUN_GAP)
QUALIFY_INTERVALS = len(QUALIFY_LIMITS)
CONFIRM_LOW_MS = 8
START_LIMIT_MS = 60_000


class Phase(Enum):
    OFF = auto()
    WAIT_PANEL = auto()
    QUALIFY = auto()
    READY = auto()


@dataclass(frozen=True)
class Status:
    heartbeat: bool = False
    bus_ready: bool = False


class Link:
    """No free-running pulse source. Every refresh requires a healthy caller.

    begin must stay low for the quiet interval before a deliberate rising edge.
    healthy must include current external authority and process freshness, but
    cannot rely on receiving motor replies until the switched supply is on.
    An upstream trip, late sample or invalid return clears the session.
    """

    def __init__(self):
        self.phase = Phase.OFF
        self._last = None
        self._quiet_since = None
        self._hb = False
        self._next_hb = self._started = self._edge = self._count = 0
        self._high = True

    def _drop(self):
        self.phase = Phase.OFF
        self._quiet_since = None
        self._hb = False
        return Status()

    def update(self, now_ms: int, *, healthy: bool, begin: bool, ready_n: bool) -> Status:
        """Return the HB output level and *power* readiness, never a motor command."""
        if (type(now_ms) is not int or now_ms < 0 or type(begin) is not bool or
                type(ready_n) is not bool or healthy is not True):
            self._last = None
            return self._drop()
        previous, self._last = self._last, now_ms
        if previous is not None and not 0 < now_ms - previous <= MAX_SAMPLE_MS:
            return self._drop()
        if self.phase == Phase.OFF:
            if not ready_n:
                return self._drop()
            if not begin:
                if self._quiet_since is None:
                    self._quiet_since = now_ms
                return Status()
            if self._quiet_since is None or now_ms - self._quiet_since < QUIET_MS:
                return self._drop()
            self._started = self._next_hb = now_ms
            self._high = True
            self._count = 0
            self.phase = Phase.WAIT_PANEL

        if self.phase != Phase.READY and now_ms - self._started >= START_LIMIT_MS:
            return self._drop()
        if self.phase == Phase.WAIT_PANEL:
            if not ready_n:
                # Even a warm, discharged board must observe the HB, both
                # panel actions and precharge. Reject an early/looped-back line.
                if now_ms - self._started < 800:
                    return self._drop()
                self._edge = now_ms
                self._high = False
                self.phase = Phase.QUALIFY
        else:
            gap = now_ms - self._edge
            if self._count < QUALIFY_INTERVALS:
                first, last = QUALIFY_LIMITS[self._count]
            else:
                first, last = RUN_GAP if self._high else RUN_ACTIVE
            if gap > last:
                return self._drop()
            if ready_n != self._high:
                if gap < first:
                    return self._drop()
                self._edge = now_ms
                self._high = ready_n
                self._count = min(self._count + 1, QUALIFY_INTERVALS + 1)
                if self.phase == Phase.QUALIFY and self._count > QUALIFY_INTERVALS:
                    return self._drop()
            # Require active feedback on separate polls after the last test.
            if (self.phase == Phase.QUALIFY and self._count == QUALIFY_INTERVALS
                    and now_ms - self._edge >= CONFIRM_LOW_MS):
                if self._high:
                    return self._drop()
                self.phase = Phase.READY

        if now_ms >= self._next_hb:
            self._hb = not self._hb
            self._next_hb = now_ms + HEARTBEAT_MS
        return Status(self._hb, self.phase == Phase.READY)
