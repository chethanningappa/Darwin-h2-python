# Darwin dummy dataset

Everything here is invented. Phone numbers start with 1 and bank accounts start with `TESTBANK`, so none can be real. Do not mix these files with real claims.

## Files
| File | Contents | Use it to test |
|---|---|---|
| `claims.csv` | 1,143 claims with phone, bank account, address, agent, policy, diagnosis and treatment. Most have no witness | The whole system |
| `outcomes.csv` | `claim_id`, `is_fraud` | Accuracy and the Pattern agent |
| `answer_key.csv` | The planted scenario and group for each claim | Checking which cases are found. Never use it for scoring |
| `new_claims.csv`, `new_claims_answer_key.csv` | 40 later claims; 5 join groups from the first file | Saved history |
| `graph/nodes.csv`, `graph/relationships.csv` | 6,483 nodes and 9,021 links | Neo4j |
| `identity_pairs.csv` | 200 record pairs: 100 same person, 100 different | Identity matching |
| `documents/`, `documents_answer_key.csv` | 10 claim forms and the expected result for each | The document reader and scan reading |
| `questions.csv` | 40 questions to answer and 12 to decline | The Answer agent |
| `medical_codes.csv` | 9 diagnoses, the matching treatment and a typical amount. `PR` codes are invented | Medical checks |
| `make_dummy_data.py` | Creates all of the above | Changing sizes or scenarios |

## Planted fraud (109 claims)
| Scenario | Claims |
|---|---|
| Strangers paid into one bank account (3 groups) | 24 |
| Rare doctor and witness pair in a large hospital (2) | 16 |
| Strangers sharing a phone and agent (2) | 12 |
| Hidden chain through phones, accounts and addresses (2) | 12 |
| Early claims on one agent's new policies | 10 |
| Sudden rush at a clinic | 9 |
| Bill far above normal | 8 |
| Treatment does not fit the diagnosis | 8 |
| Same bill sent twice | 5 |
| One person in two hospitals at once | 5 |

## Honest look-alikes, which should not be High
Families sharing a phone, address or account; regular dialysis patients; staff who sign as witnesses; a bus accident; early but real accidents; costly heart treatment.

## Limits
About 9.5% of claims are fraud, probably more than in real data, and the patterns are cleaner than real fraud. Results on this data show whether the software works, not how accurate it will be for a customer. There are no NHCX messages in this set.
