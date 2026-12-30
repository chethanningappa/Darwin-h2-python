from pathlib import Path
import io,requests,pandas as pd,streamlit as st
from app.core import load
from app.viz import figure
st.set_page_config(page_title='Darwin H2 Fraud Detection',layout='wide')
st.title('Darwin | Insurance Fraud Detection + H2')
st.caption('Proof of concept with human review; sample data is synthetic.')
api=st.sidebar.text_input('FastAPI URL','http://127.0.0.1:8000').rstrip('/')
upload=st.file_uploader('Upload claims CSV or use bundled sample',type='csv')
if st.button('Analyze claims',type='primary'):
 try:
  if upload:
   raw=upload.getvalue();response=requests.post(api+'/analyze',files={'file':(upload.name,raw,'text/csv')},timeout=120)
  else:
   raw=(Path(__file__).parent/'data/sample_claims.csv').read_bytes();response=requests.get(api+'/demo',timeout=120)
  response.raise_for_status();st.session_state['report']=response.json();st.session_state['df']=load(io.BytesIO(raw))
 except (requests.RequestException,ValueError) as e:st.error(str(e))
if 'report' in st.session_state:
 report=st.session_state['report'];s=report['summary'];a,b,c,d=st.columns(4)
 a.metric('Claims',s['claims']);b.metric('Entities',s['entities']);c.metric('Graph edges',s['graph_edges']);d.metric('High risk',s['high_risk_claims'])
 frame=pd.DataFrame(report['claims']);frame['signals']=frame.signals.apply(lambda x:', '.join(x))
 st.dataframe(frame,width='stretch',hide_index=True)
 st.download_button('Download results',frame.to_csv(index=False),'results.csv')
 st.subheader('Interactive fraud network')
 selected=st.selectbox('Claim to investigate',frame.claim_id.tolist())
 depth=st.slider('Relationship depth',1,3,2);maximum=st.slider('Maximum nodes',20,200,100,20)
 st.plotly_chart(figure(st.session_state['df'],selected,depth,maximum),width='stretch')
 st.info(report['disclaimer'])
 st.subheader('H2 database storage')
 st.caption('Start H2 Console/server first with start_h2.bat. Database is stored in data/darwin.mv.db.')
 if st.button('Save analyzed claims to H2'):
  try:
   from app.h2_store import save
   st.success(f'Saved {save(st.session_state["df"],report)} claims to H2')
  except Exception as e:st.error('H2 save failed: '+str(e))
 if st.button('Find related claims in H2'):
  try:
   from app.h2_store import related
   rows=related(selected)
   if rows:st.dataframe(pd.DataFrame(rows),width='stretch')
   else:st.info('No related claims found in H2. Save claims first.')
  except Exception as e:st.error('H2 query failed: '+str(e))
else:st.info('Start FastAPI, then click Analyze claims.')


if 'report' in st.session_state:
 st.subheader('Historical fraud analysis (H2)')
 st.caption('Compares the current uploaded claims against previously saved H2 claims. Re-uploading the same claim ID is excluded from its own history.')
 if st.button('Compare against H2 history'):
  try:
   from app.h2_store import historical_report
   st.session_state['historical']=historical_report(st.session_state['df'])
  except Exception as e:st.error('Historical analysis failed: '+str(e))
 if 'historical' in st.session_state:
  hist=st.session_state['historical']
  st.write(f"Historical claims: **{hist['stored_claims']}** | Current claims: **{hist['new_claims']}** | Shared entity links: **{len(hist['shared_history'])}**")
  st.info(hist['message'])
  st.markdown('**Current claims rescored using historical context**')
  st.dataframe(pd.DataFrame(hist['claims']),width='stretch',hide_index=True)
  st.markdown('**Links to previously stored claims**')
  if hist['shared_history']:
   st.dataframe(pd.DataFrame(hist['shared_history']),width='stretch',hide_index=True)
   st.download_button('Download historical links',pd.DataFrame(hist['shared_history']).to_csv(index=False),'historical_links.csv')
  else:st.write('No cross-batch shared entities found.')
  if hist['monthly_trend']:
   st.markdown('**Historical claim volume by month**')
   st.line_chart(pd.DataFrame(hist['monthly_trend']).set_index('month')['claim_count'])


if 'report' in st.session_state:
 st.subheader('Advanced graph analytics and potential fraud rings')
 st.caption('Connected components and repeated entities are investigation signals, not confirmed fraud rings.')
 from app.graph_analytics import investigate
 advanced=investigate(st.session_state['df'])
 st.metric('Clusters requiring review',advanced['summary']['candidate_clusters'])
 st.markdown('**Connected claim groups**')
 clusters=pd.DataFrame(advanced['clusters'])
 st.dataframe(clusters,width='stretch',hide_index=True)
 st.markdown('**Graph-based claim ranking**')
 ranking=pd.DataFrame(advanced['claims'])
 st.dataframe(ranking,width='stretch',hide_index=True)
 st.download_button('Export graph investigation ranking',ranking.to_csv(index=False),'graph_investigation.csv','text/csv')
 st.caption('The graph signal score is a rule-based graph heuristic, not a trained Graph Neural Network or fraud probability.')
