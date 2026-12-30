# Darwin Insurance Fraud Detection - H2 Console Edition

This is a complete **local proof of concept**, with Python FastAPI, Streamlit, NetworkX, Isolation Forest, Plotly, and H2 relational storage via JDBC. It does not use Neo4j.

## Important: Chrome is only the H2 Console interface
`http://localhost:8082` works **only when a local H2 server is running**. You do NOT need the H2 Windows installer. The included `setup_h2.bat` downloads the H2 JDBC JAR (version 2.6.260) from Maven Central, and `start_h2.bat` launches the console and TCP server. **Java must already be installed** (`java -version` should work). If Java is missing, install an approved JDK, such as Eclipse Temurin 21, or contact IT if your work laptop restricts installation.

## Setup on Windows Command Prompt
Extract ZIP and open Command Prompt in the inner `darwin-h2-python` folder.

```cmd
py -3.11 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
setup_h2.bat
```

## Start the three components (three terminals)

**Terminal 1: H2 server and Console**
```cmd
start_h2.bat
```
Open http://localhost:8082 in Chrome. Use these fields:
- Driver Class: `org.h2.Driver`
- JDBC URL: `jdbc:h2:tcp://localhost:9092/./data/darwin`
- User Name: `sa`
- Password: (leave blank for this **local demo only**)

Click **Connect**. This JDBC URL matches the Python code. Keep H2 running. The database is stored as `data/darwin.mv.db`.

**Terminal 2: FastAPI** (activate `.venv` if new terminal)
```cmd
.venv\Scripts\activate.bat
python -m uvicorn app.api:app --reload
```

**Terminal 3: Streamlit** (activate `.venv`)
```cmd
.venv\Scripts\activate.bat
python -m streamlit run dashboard.py
```

Open the Streamlit Local URL, click **Analyze claims**, scroll to **H2 database storage**, click **Save analyzed claims to H2**, and then **Find related claims in H2**.

In H2 Console, run:
```sql
SELECT COUNT(*) AS TOTAL_CLAIMS FROM CLAIMS;
SELECT * FROM FRAUD_RESULTS ORDER BY RISK_SCORE DESC LIMIT 10;
SELECT * FROM CLAIM_RELATIONSHIPS WHERE CLAIM_ID='CLM0015';
```
Expected sample claim count: 120. The sample data is synthetic.

## If the H2 JAR download is blocked
Download the binary H2 2.6.260 JAR from the official H2 website or your organization's approved Maven mirror. Rename it `h2.jar` and put it in `lib/`. Then run `start_h2.bat`. No full installer is needed.

## Security and limitations
This uses a local-only demo H2 server with a blank `sa` password for convenience. Do not expose ports 8082 or 9092 to other computers, and do not use real customer data in this demo. For production use credentials, restricted access, encryption, and approved data governance. Risk scores are heuristic rankings and cannot prove fraud. NetworkX still performs graph analysis; H2 persists claims, entity links, and risk results.

## New: Historical analysis across uploads
1. Start H2, FastAPI, and Streamlit as before.
2. Analyze a CSV and click **Save analyzed claims to H2** to establish history.
3. Upload a **different** batch of claims with new claim IDs, click **Analyze claims**, then click **Compare against H2 history**.
4. See rescored current claims, shared historical providers/doctors/witnesses, and monthly historical claim volume.
5. Do **not** click Save for the new batch until after comparison if you want to treat it as new data.

The bundled sample can establish history, but to test cross-batch matching you need a second CSV with distinct claim IDs. A second example is included in `data/new_claims.csv`. Historical comparisons omit records with the same claim ID to prevent self-matching. H2 remains the source of stored records; NetworkX and Isolation Forest calculate the risk ranking. No real fraud outcome labels are included, so this is not a validated historical fraud-rate or detection-accuracy trend.

## Preserve your existing H2 records when upgrading
Stop the H2 server before copying the database file. Copy `data/darwin.mv.db` from your old `darwin-h2-python` folder into the new `darwin-h2-python/data/` folder. Do not copy while H2 is running. Keep a backup. If you do not copy the database, save the bundled sample again to create the historical baseline.

## New: Advanced graph analytics and cluster review
After clicking **Analyze claims**, scroll to **Advanced graph analytics and potential fraud rings**. The module finds connected components in the claim/entity network, highlights groups with at least 3 claims sharing at least 2 distinct entity types, and ranks claims by repeated entity frequencies. Export the ranking as CSV. This is explainable heuristic graph analysis, not a trained graph neural network. Results are for investigation support only.

## Upgrading without losing H2 data
Stop the old H2 server first. Back up `data/darwin.mv.db` and copy it from your previous project to the new project's `data/` folder. Also copy your existing `lib/h2.jar` if available, or run `setup_h2.bat`. Do not delete the old project until the new app runs and the H2 Console shows your saved records. Start H2 with `start_h2.bat`, then FastAPI and Streamlit in separate terminals, with `.venv` activated. If Java is not found, reopen Command Prompt after updating PATH and verify `java -version`.
===========================================

1. Where is AI used in Darwin?
Your project has three main detection techniques:
TechnologyWhat it does
Isolation Forest (Machine Learning)
Detects unusual insurance claim patterns
Graph Analytics (NetworkX)
Identifies suspicious connections between claims
Graph Neural Network (PyTorch)
Learns patterns from connected claims and entities
Important: Graph Analytics uses algorithms and rules, while Isolation Forest and GNN use machine learning.
2. How does AI work step by step?
Step 1: Upload insurance claims
You upload sample_claims.csv containing 120 synthetic insurance claims.
Each claim contains:
Claim ID
Customer ID
Provider ID
Doctor ID
Witness ID
Claim amount
Claim date
Example:
ClaimProviderDoctorWitnessAmount
CLM001
P01
D01
W01
40,000
CLM002
P01
D01
W01
45,000
CLM003
P01
D01
W01
50,000
Notice that all three claims share the same provider, doctor, and witness.
Step 2: Graph Analytics identifies relationships
NetworkX creates connections between claims and entities.
It identifies:
Claims sharing the same provider
Claims sharing the same doctor
Claims sharing the same witness
Groups of interconnected claims
For example, if 15 claims share the same provider, doctor, and witness, Darwin highlights that relationship.
This helps identify potential coordinated fraud patterns.
Step 3: Machine Learning identifies unusual claims
Darwin uses an algorithm called Isolation Forest.
It examines features such as:
Claim amount
Number of shared relationships
Provider frequency
Doctor frequency
Witness frequency
Size of the connected claim network
Example:
Suppose most claims are between ₹5,000 and ₹20,000.
One claim is ₹90,000 and shares multiple entities with other claims.
Isolation Forest may identify that claim as unusual.
Darwin combines the anomaly signal with graph-based signals to generate a risk score.
Step 4: Darwin generates a risk score
Your application uses the following risk categories:
Risk scoreRisk level
0 to below 35
Low
35 to below 65
Medium
65 to 100
High
For example:
CLM0015
Risk score: 100
Risk level: High
Shared links: 42
This means the claim has strong suspicious-pattern signals in the synthetic dataset.
It does not mean there is a 100% chance of fraud.
3. How does the Graph Neural Network work?
Your project also includes an experimental Graph Neural Network (GNN).
Think of it this way:
Traditional machine learning examines the information associated with a claim.
A GNN also considers information from connected entities.
For example:
Claim A is connected to Provider P01.
Claim B is connected to Provider P01.
Claim C is connected to Provider P01.
All three claims share Doctor D01.
The GNN processes these relationships to learn patterns across the network.
What happens inside your GNN?
NetworkX creates the graph.
Claim and entity information is converted into numerical features.
PyTorch processes the graph using two graph convolution layers.
The model learns from synthetic demonstration labels.
It generates a GNN demonstration score for each claim.
Important: Your current GNN is experimental. It uses artificial labels rather than verified fraud outcomes, so its scores are not validated fraud predictions.
4. What happens after AI detects suspicious claims?
The AI doesn't automatically reject an insurance claim.
Instead:
Darwin displays the risk score.
Investigators review suspicious relationships.
Historical claims are checked using H2 Database.
An investigation case can be created.
The investigator records findings and updates the case status.
This keeps the final decision with a human investigator.
5. How to explain AI to your manager
You can say:
"AI plays an important role in our Darwin project.
First, we upload insurance claims into the application.
The system uses Graph Analytics to identify relationships between customers, hospitals, doctors, and witnesses.
Then we use an Isolation Forest machine learning algorithm to identify unusual claim patterns.
Based on the machine learning results and graph relationships, the system generates a risk score for each claim.
We have also implemented an experimental Graph Neural Network that learns from connected claims and entities.
When suspicious patterns are identified, the application highlights those claims for investigation.
Finally, investigators can review the relationships, compare historical records, and create investigation cases.
Currently, our AI models are demonstrated using synthetic insurance data. Real-world performance would need validation using confirmed fraud records."
6. If your manager asks: "Where exactly is AI implemented in the code?"
Show these files:
 
Python filePurpose
app/core.py
Isolation Forest machine learning and risk scoring
app/graph_analytics.py
Graph-based relationship and cluster analysis
app/gnn.py
Experimental Graph Neural Network
app/evaluation.py
Model evaluation and claim explanations
dashboard.py
Displays AI-generated results