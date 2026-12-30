"""Show which planted cases Darwin finds: python evaluate_dummy.py [folder]

Uses the dummy data in data/dummy unless another folder is given. The answer key is only read here,
after scoring. Good results show the software works; they do not show accuracy on real claims.
"""
import os, sys, tempfile
from pathlib import Path

os.environ.setdefault('DARWIN_LOGS', tempfile.mkdtemp())
import pandas as pd
from app.core import load, score


def results(folder):
    folder = Path(folder)
    key = pd.read_csv(folder / 'answer_key.csv', dtype={'claim_id': str})
    got = pd.DataFrame(score(load(folder / 'claims.csv'))['claims'])
    return got.reset_index(names='rank').merge(key, on='claim_id')


def summary(x):
    flagged, fraud = x.risk_level != 'Low', x.is_fraud == 1
    return {'fraud': int(fraud.sum()), 'fraud flagged': int((flagged & fraud).sum()), 'honest': int((~fraud).sum()), 'honest flagged': int((flagged & ~fraud).sum()),
            'honest High': int(((x.risk_level == 'High') & ~fraud).sum()), 'fraud in top 100': int((fraud & (x['rank'] < 100)).sum())}


if __name__ == '__main__':
    x = results(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / 'data/dummy')
    print(x.assign(flagged=x.risk_level != 'Low', high=x.risk_level == 'High').groupby('scenario').agg(claims=('claim_id', 'size'), flagged=('flagged', 'sum'), high=('high', 'sum')).to_string())
    print('\n' + '\n'.join(f'{k}: {v}' for k, v in summary(x).items()))
