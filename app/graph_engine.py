"""The claims graph: who shares a phone, bank account or address, and the path between two claims.

Neo4j is used when NEO4J_URI is set and answers. The same questions are always answered by a built-in
graph too. If Neo4j is missing, fails or disagrees, Darwin uses the built-in answer and says so.
"""
import os
import networkx as nx
import pandas as pd
from . import audit
from .privacy import CONTACTS

CLAIM_LINKS = {'claimant_id': ('Claimant', 'CLAIMED_BY'), 'provider_id': ('Provider', 'AT'), 'doctor_id': ('Doctor', 'TREATED_BY'),
               'witness_id': ('Witness', 'WITNESSED_BY'), 'agent_id': ('Agent', 'SOLD_BY'), 'policy_id': ('Policy', 'UNDER')}
CONTACT_LINKS = {'phone': ('Phone', 'USES_PHONE'), 'bank_account': ('BankAccount', 'PAID_INTO'), 'address': ('Address', 'LIVES_AT')}
KIND = {label: field for field, (label, _) in CONTACT_LINKS.items()}
LONGEST = 24  # Steps between two claims. A chain of six people is 12.

CONSTRAINTS = [f'CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE'
               for label in ['Claim'] + [x for x, _ in [*CLAIM_LINKS.values(), *CONTACT_LINKS.values()]]]
CLEAR = 'UNWIND $rows AS row MATCH (:Claim {id: row.claim_id})-[r]->() DELETE r'  # A corrected claim replaces the old one.
CLAIMS = 'UNWIND $rows AS row MERGE (c:Claim {id: row.claim_id}) SET c.amount = row.amount, c.claimDate = date(row.claim_date)'


def link_query(start, start_field, field, label, rel):
    return (f'UNWIND $rows AS row WITH row WHERE row.{field} IS NOT NULL MATCH (a:{start} {{id: row.{start_field}}}) '
            f'MERGE (b:{label} {{id: row.{field}}}) MERGE (a)-[:{rel}]->(b)')


LOAD = [link_query('Claim', 'claim_id', f, *x) for f, x in CLAIM_LINKS.items()] + [link_query('Claimant', 'claimant_id', f, *x) for f, x in CONTACT_LINKS.items()]
SHARED = '''MATCH (x:Phone|BankAccount|Address)<-[:USES_PHONE|PAID_INTO|LIVES_AT]-(p:Claimant)<-[:CLAIMED_BY]-(c:Claim)
WHERE c.id IN $ids
WITH x, collect(DISTINCT p.id) AS claimants
WHERE size(claimants) > 1
RETURN labels(x)[0] AS label, x.id AS value, claimants'''
PATHS = f'''MATCH (a:Claim {{id: $id}})
UNWIND $others AS other
MATCH (b:Claim {{id: other}})
MATCH p = shortestPath((a)-[:CLAIMED_BY|USES_PHONE|PAID_INTO|LIVES_AT*..{LONGEST}]-(b))
RETURN [n IN nodes(p) | [labels(n)[0], n.id]] AS path'''


def contact_fields(d):
    return [f for f in CONTACTS if f in d]


def shared_contacts(d):
    """Contact details used by two or more claimants."""
    out = []
    for field in contact_fields(d):
        pairs = d[['claimant_id', field]].dropna().drop_duplicates()
        for value, people in pairs[pairs.duplicated(field, keep=False)].groupby(field).claimant_id:
            out.append({'kind': field, 'value': value, 'claimants': sorted(people)})
    return out


def contact_graph(d):
    g = nx.Graph()
    g.add_edges_from((('Claim', c), ('Claimant', p)) for c, p in zip(d.claim_id, d.claimant_id))
    for field in contact_fields(d):
        pairs = d[['claimant_id', field]].dropna().drop_duplicates()
        g.add_edges_from((('Claimant', p), (CONTACT_LINKS[field][0], v)) for p, v in zip(pairs.claimant_id, pairs[field]))
    return g


def normal(shared):
    return sorted((x['kind'], x['value'], tuple(sorted(x['claimants']))) for x in shared)


class Graph:
    def __init__(self, driver=None, warning=''):
        self.driver, self.warning, self.data, self.memory = driver, warning, None, None

    @property
    def name(self):
        return 'Neo4j' if self.driver else 'Built-in graph'

    def give_up(self, why):
        """Stop using Neo4j for this run and say why. The built-in graph takes over."""
        audit.logger().warning('Neo4j not used: %s', why)
        self.warning, self.driver = f'Neo4j is not being used: {why}. The built-in graph is working instead.', None

    def load(self, d):
        self.data, self.memory = d, contact_graph(d)
        if not self.driver:
            return
        fields = ['claim_id', *CLAIM_LINKS, *contact_fields(d)]
        rows = d.reindex(columns=['claim_id', *CLAIM_LINKS, *CONTACT_LINKS]).astype('object')
        rows = rows.where(rows.notna(), None).to_dict('records')
        for row, amount, day in zip(rows, d.amount, d.claim_date):
            row.update(amount=float(amount), claim_date=day.date().isoformat())
        try:
            with self.driver.session() as session:
                for query in CONSTRAINTS:
                    session.run(query).consume()
                for i in range(0, len(rows), 1000):
                    part = rows[i:i + 1000]
                    session.execute_write(lambda tx: [tx.run(q, rows=part).consume() for q in [CLEAR, CLAIMS, *LOAD]])
        except Exception as error:
            self.give_up(f'loading failed ({type(error).__name__})')

    def shared(self):
        mine = shared_contacts(self.data)
        if self.driver:
            try:
                with self.driver.session() as session:
                    found = [{'kind': KIND[r['label']], 'value': r['value'], 'claimants': sorted(r['claimants'])} for r in session.run(SHARED, ids=list(self.data.claim_id))]
                if normal(found) == normal(mine):
                    return found
                self.give_up('its links do not match this file, perhaps because a person\'s details changed')
            except Exception as error:
                self.give_up(f'the link search failed ({type(error).__name__})')
        return mine

    def paths(self, claim_id, others, limit=5):
        """Shortest paths to linked claims, nearest first. Each is a list of (type, ID)."""
        if not others:
            return []
        found = None
        if self.driver:
            try:
                with self.driver.session() as session:
                    found = [[tuple(n) for n in r['path']] for r in session.run(PATHS, id=claim_id, others=list(others))]
            except Exception as error:
                self.give_up(f'the path search failed ({type(error).__name__})')
        if found is None:
            routes = nx.single_source_shortest_path(self.memory, ('Claim', claim_id), cutoff=LONGEST)
            found = [routes[('Claim', o)] for o in others if ('Claim', o) in routes]
        return sorted(found, key=lambda p: (len(p), p[-1]))[:limit]


def connect():
    """Open Neo4j if it is set up. Always returns a Graph that works."""
    uri = os.getenv('NEO4J_URI')
    if not uri:
        return Graph()
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(uri, auth=(os.environ['NEO4J_USER'], os.environ['NEO4J_PASSWORD']), connection_timeout=5)
        driver.verify_connectivity()
        return Graph(driver)
    except Exception as error:
        graph = Graph()
        graph.give_up(f'connection failed ({type(error).__name__})')
        return graph
