"""Darwin dashboard. Start it with: python run.py"""
import io
import os
import time
from pathlib import Path
import pandas as pd
import streamlit as st
from app import audit, decisions, documents, llm, pipeline, store, users, viz
from app.agents import answer, case, pattern
from app.agents.detect import ROUTES
from app.core import COLS, OPTIONAL, load
from app.graph_analytics import investigate

st.set_page_config(page_title='Darwin Claims Review', layout='wide')
state = st.session_state
DATA = Path(__file__).parent / 'data'
SOURCES = {'Dummy health claims (1,143, invented)': DATA / 'dummy/claims.csv', 'Later dummy claims (40, invented)': DATA / 'dummy/new_claims.csv',
           'Small sample (120, invented)': DATA / 'sample_claims.csv', 'My own file': None}
BADGE = {'done': '✅ Done', 'stopped': '✋ Stopped', 'refused': '🚫 Refused', 'failed': '⚠️ Failed'}


def table(data, **kw):
    st.dataframe(data, width='stretch', hide_index=True, **kw)


def chart(fig):
    st.plotly_chart(fig, width='stretch', theme=None, config={'displayModeBar': False})


# ---------- Sign in ----------
def sign_in():
    st.title('Darwin claims review')
    left, _ = st.columns([1, 1])
    with left:
        if users.count() == 0:
            st.info('Create the first account. It will be an expert, who can add other people.')
            with st.form('first'):
                name, password = st.text_input('Name'), st.text_input('Password (at least 10 characters)', type='password')
                if st.form_submit_button('Create account', type='primary'):
                    try:
                        users.add(name, 'expert', password)
                        state.user, state.seen = users.login(name, password), time.time()
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
        else:
            with st.form('login'):
                name, password = st.text_input('Name'), st.text_input('Password', type='password')
                if st.form_submit_button('Sign in', type='primary'):
                    user = users.login(name, password)
                    if user:
                        state.user, state.seen = user, time.time()
                        st.rerun()
                    st.error('Wrong name or password. Five wrong tries lock the account for 5 minutes.')


if 'user' in state and time.time() - state.seen > 1800:
    state.clear()
    st.warning('You were signed out after 30 minutes without activity.')
if 'user' not in state:
    sign_in()
    st.stop()
state.seen, user = time.time(), state.user
can = lambda role: users.allowed(user['role'], role)
if state.get('notice'):
    st.toast(state.pop('notice'))

pages = ['Overview'] + (['Cases', 'Documents'] if can('investigator') else []) + ['Ask'] + (['History'] if can('investigator') else []) + (['Patterns', 'Log', 'People'] if can('expert') else [])
with st.sidebar:
    st.header('Darwin')
    page = st.radio('Page', pages, label_visibility='collapsed')
    st.divider()
    st.caption(f"Signed in as **{user['name']}** ({user['role']})")
    graph_name = state.run['graph'].name if 'run' in state else 'Neo4j, not used yet' if os.getenv('NEO4J_URI') else 'Built-in graph'
    st.caption(f'Claims graph: {graph_name}')
    st.caption('AI wording: Claude' if llm.enabled() else 'AI wording: off (built-in text)')
    if st.button('Sign out'):
        audit.record(user['name'], 'system', 'sign out')
        state.clear()
        st.rerun()
run = state.get('run')
found = run['detect'].output if run and run['detect'].status == 'done' else None


def start(source, label):
    try:
        new = load(source)
    except (ValueError, UnicodeError) as e:
        audit.record(user['name'], 'system', 'load file', status='refused', detail={'reason': str(e)[:200]})
        st.error(f'The file could not be used. {e}')
        return
    with st.spinner('The agents are working'):
        state.new, state.run = new, pipeline.run(new, user, state.get('use_history', True))
    state.label = label
    st.rerun()


# ---------- Pages ----------
def overview():
    st.title('Overview')
    st.caption('The agents rank and explain claims. A person makes every decision.')
    if can('investigator'):
        source = st.selectbox('Claims', list(SOURCES))
        upload = st.file_uploader('Claims file (CSV)', type='csv') if SOURCES[source] is None else None
        st.checkbox('Compare with saved claims too', value=True, key='use_history')
        if st.button('Run agents', type='primary', disabled=SOURCES[source] is None and not upload):
            start(io.BytesIO(upload.getvalue()) if upload else SOURCES[source], upload.name if upload else source)
    if not run:
        st.info('No claims have been analysed in this session yet.')
        return
    if not found:
        r = run['detect']
        st.warning(f"Agent 1 stopped. {r.reason}. Passed to {r.hand_to}. To compare a small file, save an earlier batch on the History page first.")
        return
    claims, counts = found['claims'], found['counts']
    if run['graph'].warning:
        st.warning(run['graph'].warning)
    st.subheader(state.label)
    if found['compared_with_saved']:
        st.caption(f"Compared with {found['compared_with_saved']} saved claims.")
    decided = decisions.latest()
    waiting = [c for c in claims if c['route'] != 'normal' and c['claim_id'] not in set(decided.claim_id)]
    a, b, c, d = st.columns(4)
    a.metric('Claims', len(claims))
    b.metric('High', sum(x['risk_level'] == 'High' for x in claims))
    c.metric('Medium', sum(x['risk_level'] == 'Medium' for x in claims))
    d.metric('Waiting for a person', len(waiting))

    st.subheader('What each agent did')
    log = audit.entries()
    now = log[log.run_id == run['run_id']]
    steps = [('1. Detect', 'Detect', 'Scores and ranks claims', now), ('2. Case', 'Case', 'Builds checked case files', now),
             ('3. Answer', 'Answer', 'Answers questions from data', log), ('4. Pattern', 'Pattern', 'Suggests rules to an expert', log)]
    for column, (title, name, job, rows) in zip(st.columns(4), steps):
        rows = rows[rows.agent == name]
        with column.container(border=True):
            st.markdown(f'**{title}**')
            st.caption(job)
            st.write(' · '.join(f'{BADGE[s]} {n}' for s, n in rows.status.value_counts().items()) or 'Not run yet')
    left, right = st.columns(2)
    with left:
        st.subheader('Where claims were sent')
        st.caption(f"{counts['normal']} other claims follow the normal process. Random checks show what the scoring may miss.")
        chart(viz.routes(counts, ROUTES))
    with right:
        st.subheader('Agent activity in this database')
        chart(viz.activity(log))
    if not can('investigator'):
        st.info('Your role shows totals only.')
        return
    st.subheader('What built the highest scores')
    chart(viz.score_parts(claims[:12]))
    st.subheader('All claims')
    frame = pd.DataFrame(claims)
    frame['signals'] = frame.signals.map('; '.join)
    frame['route'] = frame.route.map(ROUTES)
    frame = frame[['claim_id', 'risk_score', 'risk_level', 'route', 'signals', 'amount', 'provider_id', 'claimant_id']]
    table(frame)
    st.download_button('Download results', frame.to_csv(index=False), 'results.csv', 'text/csv')


def cases_page():
    st.title('Cases')
    if not found:
        st.info('Run the agents on the Overview page first.')
        return
    decided = decisions.latest().set_index('claim_id')
    queue = [c for c in found['claims'] if c['route'] != 'normal']
    order = {r: i for i, r in enumerate(ROUTES)}
    queue.sort(key=lambda c: (c['claim_id'] in decided.index, order[c['route']], -c['risk_score']))
    everything = st.toggle('Include claims in the normal process')
    listed = queue + [c for c in found['claims'] if c['route'] == 'normal'] if everything else queue
    if not listed:
        st.info('No claims need a person.')
        return
    by_id = {c['claim_id']: c for c in listed}

    def label(i):
        c = by_id[i]
        done = f" · {decided.decision[i]}" if i in decided.index else ''
        return f"{i} · {ROUTES[c['route']]} · {c['risk_score']}{done}"
    picked = st.selectbox('Claim', list(by_id), format_func=label)
    claim = by_id[picked]
    if picked not in run['cases']:
        run['cases'][picked] = case.run(claim, found['data'], user, run['run_id'], run['graph'])
    result = run['cases'][picked]
    if result.status != 'done':
        st.warning(f'Agent 2 stopped. {result.reason}. Passed to {result.hand_to}.')
    else:
        out = result.output
        st.write(out['summary'])
        for conflict in out['conflicts']:
            st.warning(conflict)
        left, right = st.columns([3, 2])
        with left:
            st.subheader('What built the score')
            chart(viz.score_parts([claim]))
            st.subheader('Linked claims over time')
            chart(viz.timeline(out['linked'].head(100), picked, *found['data'].set_index('claim_id').loc[picked, ['claim_date', 'amount']]))
        with right:
            st.subheader('Checked facts')
            for f in out['facts']:
                st.markdown(f"- {f['text']}")
            st.subheader('Next checks')
            for c in out['checks']:
                st.markdown(f'- {c}')
            st.download_button('Download case file', case.to_markdown(out), f'case-{picked}.md', 'text/markdown')
        if out['paths']:
            st.subheader('How this claim is connected')
            st.caption(f"Each line is a path to another claim through shared contact details. Source: {out['graph']}. Hover to see each code; real numbers are never stored.")
            chart(viz.paths(out['paths']))
        st.subheader('Doctors, providers and witnesses')
        a, b = st.columns(2)
        chart(viz.figure(found['data'], picked, a.slider('Steps from the claim', 1, 3, 2), b.slider('Most items to show', 20, 200, 60, 20)))
        with st.expander(f"Linked claims ({len(out['linked'])})"):
            table(out['linked'].head(100)[['claim_id', 'claim_date', 'amount', 'shares']])
    st.subheader('Your decision')
    if picked in decided.index:
        old = decided.loc[picked]
        st.info(f"{old.reviewer} chose **{old.decision}** on {old['at'][:10]}: {old.reason}")
    with st.form('decide', clear_on_submit=True):
        choice = st.radio('Decision', decisions.CHOICES, index=None, horizontal=True)
        reason = st.text_area('Reason (at least 10 characters)', max_chars=1000)
        st.caption('Use a "Confirmed" choice only after an investigation is finished. Those results teach Agent 4.')
        if st.form_submit_button('Save decision', type='primary'):
            try:
                decisions.decide(claim, choice, reason, user)
                state.notice = f'Decision saved for {picked}'
                st.rerun()
            except (ValueError, PermissionError) as e:
                st.error(str(e))


def documents_page():
    st.title('Documents')
    st.caption('Reads labelled details from text, PDF and Word files, and compares them with the loaded claims. Nothing in a document is followed as an instruction.')
    files = st.file_uploader('Claim documents', type=documents.TYPES, accept_multiple_files=True)
    if files and st.button('Read documents', type='primary'):
        state.docs = [(f.name, documents.run(f.name, f.getvalue(), found['data'] if found else None, user)) for f in files[:50]]
    if not state.get('docs'):
        return
    good = []
    for name, r in state.docs:
        with st.container(border=True):
            st.markdown(f'**{name}** {BADGE[r.status]}')
            if r.status != 'done':
                st.write(f'{r.reason}. Passed to {r.hand_to}.')
                continue
            good.append(r.output['values'])
            for p in r.output['problems']:
                st.write('• ' + p)
            if r.output['differences']:
                st.warning('The document does not match the claim data')
                table(pd.DataFrame(r.output['differences']))
            elif r.output['differences'] is not None:
                st.write('Matches the claim data.')
            else:
                st.write('No loaded claim has this ID.')
    if good:
        st.subheader('Check and correct the values')
        edited = st.data_editor(pd.DataFrame(good, columns=COLS + OPTIONAL).astype(str), width='stretch', hide_index=True, num_rows='dynamic')
        confirmed = st.checkbox('I checked these values against the documents')
        a, b = st.columns(2)
        csv = edited.to_csv(index=False)
        a.download_button('Download as claims CSV', csv, 'claims_from_documents.csv', 'text/csv', disabled=not confirmed)
        if b.button('Run agents on these claims', disabled=not confirmed):
            audit.record(user['name'], 'person', 'confirm document values', detail={'claims': list(edited.claim_id)})
            start(io.StringIO(csv), 'Claims from documents')


def ask_page():
    st.title('Ask')
    if not found:
        st.info('Run the agents on the Overview page first.')
        return
    st.caption('Try "Why was CLM0001 flagged?", "What is linked to CLM0001?" or "How many High claims?"' if can('investigator') else 'Your role can ask for totals, such as "How many High claims?"')
    selected = st.selectbox('"This claim" means', [c['claim_id'] for c in found['claims']]) if can('investigator') else None
    for q, r in state.setdefault('chat', []):
        st.chat_message('user').write(q)
        with st.chat_message('assistant'):
            if r.status == 'done':
                st.write(r.output['text'])
                if r.output['sources']:
                    st.caption('From claims: ' + ', '.join(r.output['sources']))
            else:
                st.write(f'I can\'t answer that. {r.reason}. Please ask {r.hand_to}.')
    question = st.chat_input('Ask about the claims', max_chars=500)
    if question:
        state.chat.append((question, answer.run(question, found['claims'], found['data'], user, selected, run['run_id'])))
        st.rerun()


def history_page():
    st.title('History')
    st.caption('Saved claims stay in data/darwin.db on this computer. Agent 1 compares new files with them.')
    if found:
        if st.button('Save these claims', type='primary'):
            report = {'claims': found['claims']}
            n = store.save(state.new, report)
            audit.record(user['name'], 'person', 'save claims', detail={'claims': n})
            st.success(f'Saved {n} claims')
        with st.expander('Links to claims saved earlier'):
            hist = store.historical_report(state.new)
            st.write(f"{hist['stored_claims']} other saved claims; {len(hist['shared_history'])} links found (up to 1,000 shown).")
            if hist['shared_history']:
                table(pd.DataFrame(hist['shared_history']))
            if hist['monthly_trend']:
                st.bar_chart(pd.DataFrame(hist['monthly_trend']), x='month', y='claim_count', color='#257de0', x_label='Month', y_label='Saved claims')
        with st.expander('Connected claim groups'):
            table(pd.DataFrame(investigate(found['data'])['clusters']))
    st.subheader('Decisions')
    past = decisions.latest()
    if past.empty:
        st.write('No decisions yet.')
    else:
        table(past)
        results = decisions.outcomes()
        st.download_button('Download confirmed results', pd.DataFrame({'claim_id': list(results), 'is_fraud': list(results.values())}).to_csv(index=False), 'outcomes.csv', 'text/csv')


def patterns_page():
    st.title('Patterns')
    st.caption('Agent 4 learns from older confirmed results, tests its best rule on newer ones, and asks you to approve it. An approved rule sends matching claims to review. It never changes a score.')
    known = decisions.outcomes()
    upload = st.file_uploader('Confirmed results (optional CSV with claim_id and is_fraud)', type='csv')
    if upload:
        try:
            extra = pd.read_csv(upload, dtype={'claim_id': 'string'})
            if not {'claim_id', 'is_fraud'} <= set(extra) or not extra.is_fraud.isin([0, 1]).all() or extra.claim_id.duplicated().any():
                raise ValueError('It needs unique claim_id values and is_fraud as 1 or 0')
            known = {**dict(zip(extra.claim_id.str.strip(), extra.is_fraud)), **known}
        except (ValueError, UnicodeError) as e:
            st.error(f'The results file could not be used. {e}')
    st.write(f'{len(known)} confirmed results available, {int(sum(known.values()))} confirmed as fraud.')
    if st.button('Look for a new pattern', type='primary', disabled=not found):
        with st.spinner('Testing rules'):
            r = pattern.propose(found['data'], known, user, run['run_id'])
        if r.status == 'done':
            st.success('Agent 4 proposed a rule. Review it below.')
        else:
            st.warning(f'Agent 4 stopped. {r.reason}. Passed to {r.hand_to}.')
    if not found:
        st.info('Run the agents on the Overview page first.')
    for r in pattern.rules():
        with st.container(border=True):
            st.markdown(f"**{r['name'].capitalize()}** · {r['status']}")
            t = r['metrics']['test']
            st.write(f"On newer claims it flagged {t['new_flags']} that scoring rated Low, and {t['new_fraud']} were confirmed fraud. {r['metrics']['rules_tried']} rules were tried.")
            if r['reason']:
                st.caption(f"{r['decided_by']}: {r['reason']}")
            options = {'proposed': ['approved', 'rejected'], 'approved': ['retired']}.get(r['status'], [])
            if options:
                why = st.text_input('Reason (at least 10 characters)', key=f"why{r['id']}")
                for column, status in zip(st.columns(4), options):
                    if column.button({'approved': 'Approve', 'rejected': 'Reject', 'retired': 'Retire'}[status], key=f"{status}{r['id']}"):
                        try:
                            pattern.decide(r['id'], status, why, user)
                            state.notice = f'Rule {status}'
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))


def log_page():
    st.title('Log')
    ok, message = audit.verify()
    (st.success if ok else st.error)(message)
    log = audit.entries()
    a, b, c = st.columns(3)
    agent = a.multiselect('Agent', sorted(log.agent.unique()))
    status = b.multiselect('Result', sorted(log.status.unique()))
    claim = c.text_input('Claim ID')
    if agent:
        log = log[log.agent.isin(agent)]
    if status:
        log = log[log.status.isin(status)]
    if claim:
        log = log[log.claim_id == claim.strip()]
    chart(viz.activity(log))
    table(log)
    st.download_button('Download log', log.to_csv(index=False), 'audit_log.csv', 'text/csv')
    st.caption('Times are in UTC. The newest 5,000 entries are shown. Technical errors are in data/logs/darwin.log.')


def people_page():
    st.title('People')
    with store.connect() as conn:
        table(pd.DataFrame(conn.execute('SELECT name,role FROM users ORDER BY name').fetchall(), columns=['name', 'role']))
    with st.form('add', clear_on_submit=True):
        name = st.text_input('Name')
        role = st.selectbox('Role', users.ROLES, help='Viewer: totals only. Investigator: cases and decisions. Expert: also patterns, log and people.')
        password = st.text_input('Password (at least 10 characters)', type='password')
        if st.form_submit_button('Add person', type='primary'):
            try:
                users.add(name, role, password, user)
                state.notice = f'Added {name}'
                st.rerun()
            except (ValueError, PermissionError) as e:
                st.error(str(e))


{'Overview': overview, 'Cases': cases_page, 'Documents': documents_page, 'Ask': ask_page, 'History': history_page,
 'Patterns': patterns_page, 'Log': log_page, 'People': people_page}[page]()
