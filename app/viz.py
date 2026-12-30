"""Charts. Every figure has hover text, and the dashboard shows the same numbers in a table."""
import networkx as nx
import plotly.graph_objects as go
from .core import graph

INK, MUTED, GRID = '#191919', '#666666', '#e6e6e6'
BLUE, PALE, ORANGE, GRAY = '#257de0', '#9dc8f7', '#f47230', '#8a8a8a'
PARTS = [('links', 'Links', BLUE), ('agent', 'Agent', ORANGE), ('records', 'Records', '#00b894'), ('time', 'Time', '#f2a600'),
         ('money', 'Money', '#ee7fac'), ('policy', 'Policy', '#008a17'), ('anomaly', 'Unusual', '#6a4ce2')]
SHAPES = {'claimant_id': ('Claimant', 'circle'), 'provider_id': ('Provider', 'square'), 'doctor_id': ('Doctor', 'diamond'), 'witness_id': ('Witness', 'triangle-up')}


def style(fig, height):
    fig.update_layout(height=height, paper_bgcolor='#ffffff', plot_bgcolor='#ffffff', font=dict(color=INK, size=13), bargap=.35,
                      margin=dict(l=10, r=20, t=40, b=10), legend=dict(orientation='h', y=1.02, yanchor='bottom', x=0, title=None, traceorder='normal'))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, title_font_color=MUTED, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, title_font_color=MUTED, automargin=True)
    return fig


def routes(counts, names):
    """How many claims Agent 1 sent to each queue."""
    keys = [k for k in names if k != 'normal']
    values = [counts[k] for k in keys]
    fig = go.Figure(go.Bar(y=[names[k] for k in keys], x=values, orientation='h', marker=dict(color=BLUE, cornerradius=4), text=values,
                           textposition='outside', cliponaxis=False, hovertemplate='%{y}: %{x} claims<extra></extra>'))
    style(fig, 230).update_xaxes(visible=False)
    fig.update_yaxes(autorange='reversed', showgrid=False)
    return fig


def score_parts(claims):
    """Stacked points per claim, so people can see what built each score."""
    fig, ids = go.Figure(), [c['claim_id'] for c in claims]
    for key, label, color in PARTS:
        values = [c[key + '_points'] for c in claims]
        if any(values):
            fig.add_bar(y=ids, x=values, name=label, orientation='h', marker=dict(color=color, line=dict(color='#ffffff', width=2)),
                        hovertemplate='%{y}<br>' + label + ': %{x} points<extra></extra>')
    fig.add_vline(x=65, line=dict(color=MUTED, width=1, dash='dot'))
    fig.update_layout(barmode='stack')
    style(fig, 140 + 30 * len(ids)).update_xaxes(range=[0, 100], title='Points (dotted line: High from 65)')
    fig.update_yaxes(autorange='reversed', showgrid=False, type='category')
    return fig


def timeline(linked, claim_id, claim_date, amount):
    """Linked claims by date and amount, with the selected claim marked."""
    fig = go.Figure()
    if len(linked):
        fig.add_scatter(x=linked.claim_date, y=linked.amount, mode='markers', name='Linked claims', text=linked.claim_id, customdata=linked.shares,
                        marker=dict(color=BLUE, size=11, line=dict(color='#ffffff', width=2)),
                        hovertemplate='%{text}<br>%{x|%d %b %Y}<br>%{y:,.0f}<br>Shares %{customdata}<extra></extra>')
    fig.add_scatter(x=[claim_date], y=[amount], mode='markers+text', name='This claim', text=[claim_id], textposition='top center',
                    marker=dict(color=ORANGE, size=15, symbol='diamond', line=dict(color='#ffffff', width=2)), hovertemplate='%{text}<br>%{x|%d %b %Y}<br>%{y:,.0f}<extra></extra>')
    style(fig, 320).update_yaxes(title='Amount', rangemode='tozero', tickformat=',.0f')
    fig.update_xaxes(showgrid=False, tickformat='%b %Y')
    return fig


def activity(log):
    """Agent runs by how they ended."""
    ends = [('done', 'Done', BLUE), ('stopped', 'Stopped for a person', ORANGE), ('refused', 'Refused', '#00b894'), ('failed', 'Failed', '#f2a600')]
    agents = [a for a in ('Detect', 'Case', 'Answer', 'Pattern', 'Documents') if (log.agent == a).any()]
    fig = go.Figure()
    for key, label, color in ends:
        values = [int(((log.agent == a) & (log.status == key)).sum()) for a in agents]
        if any(values):
            fig.add_bar(y=agents, x=values, name=label, orientation='h', marker=dict(color=color, line=dict(color='#ffffff', width=2)),
                        hovertemplate='%{y}<br>' + label + ': %{x}<extra></extra>')
    fig.update_layout(barmode='stack')
    style(fig, 110 + 40 * max(1, len(agents))).update_xaxes(title='Runs')
    fig.update_yaxes(autorange='reversed', showgrid=False)
    return fig


def figure(d, claim_id, depth=2, max_nodes=100):
    """Network around one claim. Shape shows the type; orange marks the claim and its own people and places."""
    g = graph(d)
    center = 'claim:' + str(claim_id)
    distances = nx.single_source_shortest_path_length(g, center, cutoff=depth)
    nodes = sorted(distances, key=lambda n: (distances[n], n))[:max_nodes]
    h = g.subgraph(nodes)
    own = {center, *g.neighbors(center)}
    # Hold the claim in the middle and its people and places around it, so their labels never overlap.
    corners = [(-.45, .35), (.45, .35), (.45, -.35), (-.45, -.35)]
    held = {center: (0, 0), **dict(zip([n for n in sorted(g.neighbors(center)) if n in h], corners))}
    start = nx.circular_layout(h)
    pos = nx.spring_layout(h, pos={**start, **held}, fixed=list(held), seed=42, k=.35)
    fig = go.Figure()
    for mine, color, width in ((False, '#c9c9c9', 1), (True, ORANGE, 2)):
        xs, ys = [], []
        for a, b in h.edges():
            if (center in (a, b)) == mine:
                xs += [pos[a][0], pos[b][0], None]
                ys += [pos[a][1], pos[b][1], None]
        fig.add_scatter(x=xs, y=ys, mode='lines', line=dict(color=color, width=width), hoverinfo='skip', showlegend=False)

    def add(names, label, symbol, color, size, show_text):
        if names:
            fig.add_scatter(x=[pos[n][0] for n in names], y=[pos[n][1] for n in names], name=label, mode='markers+text',
                            text=[n.split(':', 1)[1] if show_text else '' for n in names], textposition='top center', hovertext=[label + ' ' + n.split(':', 1)[1] for n in names],
                            hovertemplate='%{hovertext}<extra></extra>', marker=dict(symbol=symbol, color=color, size=size, line=dict(color='#ffffff', width=2)))
    add([n for n in h if h.nodes[n]['kind'] == 'claim' and n != center], 'Other claims', 'circle', PALE, 11, False)
    for kind, (label, symbol) in SHAPES.items():
        add([n for n in h if h.nodes[n]['kind'] == kind and n in own], label, symbol, GRAY, 17, True)
        others = [n for n in h if h.nodes[n]['kind'] == kind and n not in own]
        add(others, 'Other ' + label.lower() + 's', symbol, '#c9c9c9', 9, False)
    add([center], 'This claim', 'circle', ORANGE, 22, True)
    style(fig, 520).update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(legend=dict(orientation='h', y=-.02, yanchor='top'))
    return fig


def paths(found):
    """Each row is one path from this claim, through people and contact details, to a linked claim."""
    symbols = {'Claim': ('circle', ORANGE), 'Claimant': ('circle', GRAY), 'Phone': ('diamond', BLUE), 'BankAccount': ('square', BLUE), 'Address': ('triangle-up', BLUE)}
    names = {'BankAccount': 'Bank account'}
    fig, longest = go.Figure(), max(len(p) for p in found)
    for row, path in enumerate(found):
        fig.add_scatter(x=list(range(len(path))), y=[row] * len(path), mode='lines', line=dict(color='#c9c9c9', width=2), hoverinfo='skip', showlegend=False)
    for kind, (symbol, color) in symbols.items():
        spots = [(x, y, value) for y, path in enumerate(found) for x, (label, value) in enumerate(path) if label == kind]
        if spots:
            label = names.get(kind, kind)
            fig.add_scatter(x=[s[0] for s in spots], y=[s[1] for s in spots], mode='markers+text', name=label, textposition='top center', textfont_size=11,
                            text=[s[2] if kind in ('Claim', 'Claimant') and longest <= 9 or kind == 'Claim' else '' for s in spots], hovertext=[f'{label} {s[2]}' for s in spots],
                            hovertemplate='%{hovertext}<extra></extra>', marker=dict(symbol=symbol, color=color, size=15, line=dict(color='#ffffff', width=2)))
    style(fig, 110 + 60 * len(found)).update_xaxes(visible=False, range=[-.6, longest - .4])
    fig.update_yaxes(visible=False, autorange=False, range=[len(found) - .5, -.7])
    return fig
