"""Shared agent behaviour: every run is timed and logged, and a crash becomes a hand-off to a person."""
import time
from dataclasses import dataclass, field
from .. import audit


@dataclass
class Result:
    status: str                 # done, stopped (chose not to act), refused (not allowed) or failed (crashed)
    output: dict = field(default_factory=dict)
    reason: str = ''            # why it did not finish
    hand_to: str = ''           # who takes over


def execute(agent, action, user, work, claim_id='', run_id='', detail=None):
    started = time.perf_counter()
    try:
        result = work()
    except Exception as error:
        audit.logger().exception('%s agent failed', agent)
        result = Result('failed', reason=f'Unexpected {type(error).__name__}; see data/logs/darwin.log', hand_to='the normal manual process')
    info = {**(detail or {}), **result.output.get('log', {}), 'ms': round((time.perf_counter() - started) * 1000)}
    if result.reason:
        info.update(reason=result.reason, hand_to=result.hand_to)
    audit.record(user['name'], agent, action, status=result.status, claim_id=claim_id, detail=info, run_id=run_id)
    return result
