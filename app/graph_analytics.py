"""Explainable graph-based investigation ranking, not a trained GNN or fraud probability."""
from collections import Counter
import networkx as nx
import pandas as pd
from .core import graph, ENTITIES

def investigate(df):
    if df.empty:
        return {'clusters':[], 'claims':[], 'summary':{'candidate_clusters':0}}
    g=graph(df)
    rows=df.to_dict('records')
    counts={col:Counter(str(row[col]) for row in rows) for col in ENTITIES}
    by_id={str(row['claim_id']):row for row in rows}
    # A component of the claim/entity graph is a connected group, not necessarily a fraud ring.
    components=sorted(nx.connected_components(g),key=lambda comp:(-len(comp),sorted(comp)[0]))
    clusters=[];ranked=[]
    for index,component in enumerate(components,1):
        claim_ids=sorted(n[6:] for n in component if n.startswith('claim:'))
        if not claim_ids:continue
        shared_nodes=[n for n in component if not n.startswith('claim:') and g.degree(n)>1]
        repeated_types=sorted({n.split(':',1)[0] for n in shared_nodes})
        max_reuse=max([g.degree(n) for n in shared_nodes],default=1)
        # Stronger evidence when a group reuses several different entity types.
        score=round(min(100, 15*len(repeated_types)+5*min(max_reuse-1,8)+min(len(claim_ids),20)),1)
        candidate=len(claim_ids)>=3 and len(repeated_types)>=2
        clusters.append({'cluster_id':f'GROUP{index:03d}','claim_count':len(claim_ids),
                         'shared_entity_types':', '.join(repeated_types) or 'None',
                         'max_entity_reuse':max_reuse,'cluster_signal_score':score,
                         'review_candidate':candidate,'claim_ids':', '.join(claim_ids[:30])})
        for cid in claim_ids:
            row=by_id[cid]
            frequencies={col:counts[col][str(row[col])] for col in ENTITIES}
            multi=sum(v>1 for v in frequencies.values())
            local_score=round(min(100,15*multi+5*sum(min(v-1,6) for v in frequencies.values())),1)
            ranked.append({'claim_id':cid,'cluster_id':f'GROUP{index:03d}',
                           'graph_signal_score':local_score,'shared_entity_types':multi,
                           'provider_claims':frequencies['provider_id'],
                           'doctor_claims':frequencies['doctor_id'],
                           'witness_claims':frequencies['witness_id'],
                           'review_candidate':candidate})
    ranked.sort(key=lambda x:(-x['graph_signal_score'],x['claim_id']))
    clusters.sort(key=lambda x:(not x['review_candidate'],-x['cluster_signal_score'],x['cluster_id']))
    return {'summary':{'candidate_clusters':sum(c['review_candidate'] for c in clusters),
                       'total_components':len(clusters),'claims_analyzed':len(rows)},
            'clusters':clusters,'claims':ranked}
