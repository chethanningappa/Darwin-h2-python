"""Explainable graph-based investigation ranking, not a trained GNN or fraud probability."""
from collections import Counter
from itertools import combinations
import networkx as nx
import pandas as pd
from .core import graph, ENTITIES
from .evidence import collect

def claim_groups(df):
    """Group claims that share at least two entities; sharing one busy hospital is not enough."""
    g=nx.Graph();ids=df.claim_id.astype(str).to_numpy();g.add_nodes_from(ids)
    for a,b in combinations(ENTITIES,2):
        for idx in df.groupby([a,b]).indices.values():
            nx.add_path(g,ids[idx])
    return list(nx.connected_components(g))

def investigate(df):
    if df.empty:
        return {'clusters':[], 'claims':[], 'summary':{'candidate_clusters':0}}
    g=graph(df)
    rows=df.to_dict('records')
    counts={col:Counter(str(row[col]) for row in rows if not pd.isna(row[col])) for col in ENTITIES}
    by_id={str(row['claim_id']):row for row in rows}
    links=dict(zip(df.claim_id.astype(str),collect(df).points['links']))
    components=sorted(claim_groups(df),key=lambda comp:(-len(comp),sorted(comp)[0]))
    clusters=[];ranked=[]
    for index,component in enumerate(components,1):
        claim_ids=sorted(component)
        uses=Counter(e for cid in claim_ids for e in g.neighbors('claim:'+cid))
        shared_nodes=[n for n,used in uses.items() if used>1]
        repeated_types=sorted({n.split(':',1)[0] for n in shared_nodes})
        max_reuse=max([uses[n] for n in shared_nodes],default=1)
        # Stronger evidence when a group reuses several different entity types.
        score=round(min(100, 15*len(repeated_types)+5*min(max_reuse-1,8)+min(len(claim_ids),20)),1)
        average_link=round(sum(links[c] for c in claim_ids)/len(claim_ids),1)
        candidate=len(claim_ids)>=3 and average_link>=20
        clusters.append({'cluster_id':f'GROUP{index:03d}','claim_count':len(claim_ids),
                         'shared_entity_types':', '.join(repeated_types) or 'None',
                         'max_entity_reuse':max_reuse,'cluster_signal_score':score,
                         'average_link_points':average_link,
                         'review_candidate':candidate,'claim_ids':', '.join(claim_ids[:30])})
        for cid in claim_ids:
            row=by_id[cid]
            frequencies={col:counts[col].get(str(row[col]),1) for col in ENTITIES}
            multi=sum(v>1 for v in frequencies.values())
            local_score=round(min(100,15*multi+5*sum(min(v-1,6) for v in frequencies.values())),1)
            ranked.append({'claim_id':cid,'cluster_id':f'GROUP{index:03d}',
                           'graph_signal_score':local_score,'shared_entity_types':multi,
                           'provider_claims':frequencies['provider_id'],
                           'doctor_claims':frequencies['doctor_id'],
                           'witness_claims':frequencies['witness_id'],
                           'review_candidate':candidate})
    ranked.sort(key=lambda x:(-x['graph_signal_score'],x['claim_id']))
    clusters.sort(key=lambda x:(not x['review_candidate'],-x['average_link_points'],-x['cluster_signal_score'],x['cluster_id']))
    return {'summary':{'candidate_clusters':sum(c['review_candidate'] for c in clusters),
                       'total_components':len(clusters),'claims_analyzed':len(rows)},
            'clusters':clusters,'claims':ranked}
