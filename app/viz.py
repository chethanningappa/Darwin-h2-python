import networkx as nx,plotly.graph_objects as go
from .core import graph
COLORS={'claim':'#2563eb','claimant_id':'#10b981','provider_id':'#f59e0b','doctor_id':'#a855f7','witness_id':'#ef4444'}
def figure(d,claim_id,depth=2,max_nodes=100):
 g=graph(d);center='claim:'+str(claim_id)
 distances=nx.single_source_shortest_path_length(g,center,cutoff=depth)
 nodes=sorted(distances,key=lambda n:(distances[n],n))[:max_nodes];h=g.subgraph(nodes);pos=nx.spring_layout(h,seed=42)
 ex=[];ey=[]
 for a,b in h.edges():ex.extend([pos[a][0],pos[b][0],None]);ey.extend([pos[a][1],pos[b][1],None])
 fig=go.Figure([go.Scatter(x=ex,y=ey,mode='lines',line=dict(color='#94a3b8',width=1),hoverinfo='skip',showlegend=False)])
 for kind,color in COLORS.items():
  ns=[n for n in h if h.nodes[n]['kind']==kind]
  if ns:fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns],y=[pos[n][1] for n in ns],mode='markers+text',text=[claim_id if n==center else '' for n in ns],textposition='top center',name=kind.replace('_id','').title(),hovertext=ns,hovertemplate='%{hovertext}<extra></extra>',marker=dict(color=color,size=[20 if n==center else 12 for n in ns])))
 fig.update_layout(height=540,xaxis=dict(visible=False),yaxis=dict(visible=False),margin=dict(l=10,r=10,t=10,b=10))
 return fig
