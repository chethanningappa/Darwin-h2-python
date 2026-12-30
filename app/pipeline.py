"""Run Agent 1, then Agent 2 on every claim that needs a person."""
import uuid
import pandas as pd
from . import store
from .agents import case, detect, pattern
from .core import OPTIONAL, load
from .graph_engine import connect
import io

CASE_LIMIT = 200


def saved_claims():
    d = store.history_frame()
    return None if d.empty else load(io.StringIO(d.to_csv(index=False)))


def fill_blanks(new, loaded):
    """Documents rarely list contact details or agents. Take what they leave out from the loaded claim with the same ID."""
    new, same = new.copy(), loaded.drop_duplicates('claim_id', keep='last').set_index('claim_id')
    for field in OPTIONAL + ['witness_id']:
        if field in same:
            known = new.claim_id.map(same[field])
            new[field] = new[field].fillna(known) if field in new else known
    return new


def run(new, user, use_history=True, loaded=None):
    """loaded: claims already open in the dashboard, so that a few claims from documents have something to be compared with."""
    run_id = uuid.uuid4().hex[:8]
    graph = connect()
    history = saved_claims() if use_history else None
    if loaded is not None:
        new = fill_blanks(new, loaded)
        history = loaded if history is None else pd.concat([history, loaded], ignore_index=True).drop_duplicates('claim_id', keep='last')
    found = detect.run(new, user, history, pattern.rules('approved'), run_id, graph)
    cases = {}
    if found.status == 'done':
        need = [c for c in found.output['claims'] if c['route'] != 'normal'][:CASE_LIMIT]
        cases = {c['claim_id']: case.run(c, found.output['data'], user, run_id, graph, wording=False) for c in need}
    return {'run_id': run_id, 'detect': found, 'cases': cases, 'graph': graph}
