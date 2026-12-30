"""Explainable evidence for each claim, grouped into independent kinds.

links    (0-50)  people who appear together too often, or strangers who share contact details
agent    (0-30)  one insurance agent behind a linked group, or behind a run of early claims
records  (0-40)  a bill sent twice, two hospitals at once, or treatment that does not fit the diagnosis
time     (0-20)  most of a group's claims arriving inside 30 days
money    (0-20)  amount far above similar claims at OTHER providers
policy   (0-20)  claim before, or within 30 days after, the policy start

No single kind can reach High (65), so a High claim always has at least two.
"""
import networkx as nx
import numpy as np

KINDS = ('links', 'agent', 'records', 'time', 'money', 'policy')
NAMES = {'phone': 'phone number', 'bank_account': 'bank account', 'address': 'address'}
WINDOW = np.timedelta64(30, 'D')


class Evidence:
    def __init__(self, n):
        self.points = {k: np.zeros(n) for k in KINDS}
        self.reasons = [[] for _ in range(n)]
        self.groups = {}  # row -> claims joined to it through shared contact details

    def add(self, kind, rows, points, reason):
        """Keep the strongest points of a kind; record every reason."""
        for i in rows:
            self.points[kind][i] = max(self.points[kind][i], points)
            self.reasons[i].append(reason)


def link_evidence(d, ev):
    provider_size = d.groupby('provider_id').size()
    provider_doctor = d.groupby(['provider_id', 'doctor_id']).size()
    provider_witness = d.groupby(['provider_id', 'witness_id']).size()

    # A doctor and witness together more often than chance INSIDE the same provider.
    # Comparing inside the provider stops staff witnesses at busy hospitals being flagged.
    for (p, doc, wit), idx in d.groupby(['provider_id', 'doctor_id', 'witness_id']).indices.items():
        together, total = len(idx), int(provider_size[p])
        if together < 3:
            continue
        expected = provider_doctor[p, doc] * provider_witness[p, wit] / total
        excess = together - max(1, expected)
        if together >= 4 and together / total >= .8:
            ev.add('links', idx, 50, f'Doctor {doc} and witness {wit} handle {together} of {total} claims at {p}')
        elif excess >= 1.5:
            ev.add('links', idx, 50 * (1 - np.exp(-excess / 3)),
                   f'Doctor {doc} and witness {wit} together {together} times at {p}; about {expected:.1f} expected')

    # Weak on its own: an honest one-doctor clinic looks like this too.
    for (p, doc), idx in d.groupby(['provider_id', 'doctor_id']).indices.items():
        if len(idx) >= 4 and len(idx) == provider_size[p]:
            ev.add('links', idx, 25, f'All {len(idx)} claims at {p} go through doctor {doc}')

    # Weaker than a doctor-witness link: long-term treatment also repeats.
    for (person, doc), idx in d.groupby(['claimant_id', 'doctor_id']).indices.items():
        if len(idx) >= 3:
            ev.add('links', idx, 24, f'Claimant {person} and doctor {doc} share {len(idx)} claims')


def time_evidence(d, ev):
    dates = d.claim_date.to_numpy()
    if dates.max() - dates.min() < np.timedelta64(90, 'D'):
        return  # A short file makes every group look like a burst.
    for a, b in (('provider_id', 'doctor_id'), ('claimant_id', 'doctor_id')):
        for (x, y), idx in d.groupby([a, b]).indices.items():
            if len(idx) < 4:
                continue
            ordered = np.sort(dates[idx])
            counts = np.searchsorted(ordered, ordered + WINDOW, side='right') - np.arange(len(ordered))
            best = int(counts.argmax())
            if counts[best] >= 4 and counts[best] >= len(idx) / 2:
                inside = idx[(dates[idx] >= ordered[best]) & (dates[idx] <= ordered[best] + WINDOW)]
                ev.add('time', inside, 20, f'{counts[best]} of {len(idx)} claims for {x} and {y} fall within 30 days')


def money_evidence(d, ev):
    amounts, providers = d.amount.to_numpy(dtype=float), d.provider_id.to_numpy()

    def compare(rows, minimum, reason):
        for p in np.unique(providers[rows]):
            own, others = rows[providers[rows] == p], rows[providers[rows] != p]
            if len(others) >= minimum:
                ev.add('money', own[amounts[own] > 3 * np.median(amounts[others])], 20, reason)

    if 'procedure_code' in d and d.procedure_code.notna().any():
        for idx in d.groupby('procedure_code').indices.values():
            compare(idx, 4, 'High amount for procedure')
    else:
        compare(np.arange(len(d)), 20, 'Amount over 3 times the typical claim at other providers')


def policy_evidence(d, ev):
    if 'policy_start_date' not in d:
        return
    days = (d.claim_date - d.policy_start_date).dt.days
    ev.add('policy', np.flatnonzero(days.between(0, 30)), 20, 'Claim within 30 days of policy start')
    ev.add('policy', np.flatnonzero(days < 0), 20, 'Claim before policy start')


def contact_evidence(d, ev, shared):
    """Strangers sharing contact details. Families are expected to, so people at one address count once."""
    if not shared:
        return
    rows_of = d.groupby('claimant_id').indices
    home = d.dropna(subset=['address']).groupby('claimant_id').address.first().to_dict() if 'address' in d else {}
    agents = d.agent_id if 'agent_id' in d else None

    def strangers(people):
        homes = {home[p] for p in people if p in home}
        return len(homes) if homes else (len(people) if len(people) >= 5 else 0)

    def rows(people):
        return np.concatenate([rows_of[p] for p in people if p in rows_of])

    net = nx.Graph()
    for item in shared:
        kind, people = item['kind'], item['claimants']
        if kind != 'bank_account' and len(people) > 50:
            continue  # Probably a filler value or a help desk number, not a real link.
        nx.add_star(net, [(kind, item['value']), *people])
        if kind != 'address' and strangers(people) >= 3:
            idx = rows(people)
            ev.add('links', idx, 50 if kind == 'bank_account' else 35, f'{len(people)} people at {strangers(people)} addresses share one {NAMES[kind]}')
            if agents is not None and len(idx) >= 5:
                top = agents.iloc[idx].value_counts()
                if len(top) and top.iloc[0] >= .8 * len(idx):
                    ev.add('agent', idx[(agents.iloc[idx] == top.index[0]).fillna(False).to_numpy(dtype=bool)], 30, f'Agent {top.index[0]} sold {top.iloc[0]} of the {len(idx)} linked policies')
    for part in nx.connected_components(net):
        people = sorted(p for p in part if not isinstance(p, tuple))
        kinds = sorted({p[0] for p in part if isinstance(p, tuple)})
        idx = rows(people)
        ids = list(d.claim_id.iloc[idx])
        for i in idx:
            ev.groups[int(i)] = [c for c in ids if c != d.claim_id.iloc[i]][:50]
        if len(people) >= 4 and len(kinds) >= 2 and strangers(people) >= 3:
            ev.add('links', idx, 45, f"Part of a chain of {len(people)} people joined by a shared {' and '.join(NAMES[k] for k in kinds)}")


def agent_evidence(d, ev):
    if 'agent_id' not in d or 'policy_start_date' not in d:
        return
    early = (d.claim_date - d.policy_start_date).dt.days.between(0, 30).to_numpy()
    for (agent, p), idx in d.groupby(['agent_id', 'provider_id']).indices.items():
        soon = idx[early[idx]]
        if len(soon) >= 4 and len(soon) >= len(idx) / 2:
            ev.add('agent', soon, 30, f'{len(soon)} claims at {p} came soon after agent {agent} sold the policy')


def record_evidence(d, ev):
    for idx in d.groupby(['claimant_id', 'provider_id', 'amount', 'claim_date']).indices.values():
        if len(idx) >= 2:
            ev.add('records', idx, 40, 'Same person, hospital, date and amount as ' + ', '.join(d.claim_id.iloc[idx][:3]) + ': possible duplicate')
    if {'admission_date', 'discharge_date'} <= set(d):
        start, end, place = d.admission_date.to_numpy(), d.discharge_date.to_numpy(), d.provider_id.to_numpy()
        for idx in d.groupby('claimant_id').indices.values():
            for n, i in enumerate(idx):
                for j in idx[n + 1:]:
                    if place[i] != place[j] and start[i] < end[j] and start[j] < end[i]:
                        ev.add('records', [i, j], 40, f'{d.claim_id.iloc[i]} and {d.claim_id.iloc[j]} place one person in two hospitals at once')
    if {'diagnosis_code', 'procedure_code'} <= set(d):
        for dx, idx in d.groupby('diagnosis_code').indices.items():
            given = d.procedure_code.iloc[idx].value_counts()
            # Only judge diagnoses that nearly always get the same treatment.
            if len(idx) >= 20 and len(given) and given.iloc[0] >= .8 * len(idx):
                for pr in given.index[1:]:
                    if given[pr] <= max(2, .05 * len(idx)):
                        ev.add('records', idx[(d.procedure_code.iloc[idx] == pr).fillna(False).to_numpy(dtype=bool)], 35, f'Treatment {pr} is rare for diagnosis {dx}')


def collect(d, shared=None):
    d = d.reset_index(drop=True)
    if shared is None:
        from .graph_engine import shared_contacts
        shared = shared_contacts(d)
    ev = Evidence(len(d))
    link_evidence(d, ev)
    contact_evidence(d, ev, shared)
    for step in (agent_evidence, record_evidence, time_evidence, money_evidence, policy_evidence):
        step(d, ev)
    return ev
