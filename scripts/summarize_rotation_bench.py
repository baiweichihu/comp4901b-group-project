#!/usr/bin/env python3
import argparse,json,random,hashlib,numpy as np
from pathlib import Path
HERE=Path(__file__).resolve().parent
ap=argparse.ArgumentParser();ap.add_argument('--input',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--expected-batches',type=int,default=125);ap.add_argument('--expected-games',type=int,default=2000);ap.add_argument('--repeats',type=int,default=2);ap.add_argument('--bootstrap-reps',type=int,default=2000);ap.add_argument('--seed',type=int,default=20261219);a=ap.parse_args()
rows=[json.loads(x) for x in a.input.read_text().splitlines() if x.strip()]
policies=['all_K','fixed_2','fixed_4','A99','G2_99','G2_98'];expected_keys={(rep,bi,arm) for rep in range(a.repeats) for bi in range(a.expected_batches) for arm in policies}
keys=[(x['repeat'],x['batch_index'],x['policy']) for x in rows]
assert len(keys)==len(set(keys)), 'duplicate (repeat,batch,policy) keys'
assert set(keys)==expected_keys, f'missing/unexpected batch keys: missing={len(expected_keys-set(keys))}, extra={len(set(keys)-expected_keys)}'
obs={p:{} for p in policies};lat={p:[] for p in policies};batchlat={p:[] for p in policies};secs={p:0. for p in policies};nstate={p:0 for p in policies};peak={p:0 for p in policies}
for rec in rows:
 p=rec['policy'];assert rec['rows']==len(rec['predictions'])
 lat[p].extend([rec['elapsed_seconds']]*rec['rows']);batchlat[p].append(rec['elapsed_seconds']);secs[p]+=rec['elapsed_seconds'];nstate[p]+=rec['rows'];peak[p]=max(peak[p],rec['peak_memory_allocated_bytes'])
 for r in rec['predictions']:
  g=r['game_id'];rep=rec['repeat'];slot=obs[p].setdefault(g,{})
  assert rep not in slot, f'duplicate game/repeat/policy: {g}/{rep}/{p}'
  slot[rep]=r
expected_ids=None
for p in policies:
 ids=set(obs[p]); expected_ids=ids if expected_ids is None else expected_ids
 assert ids==expected_ids and len(ids)==a.expected_games
 for g,byrep in obs[p].items(): assert set(byrep)==set(range(a.repeats)),f'missing repeated point {p}/{g}: {sorted(byrep)}'
for rep in range(a.repeats):
 for p in policies:
  seen=[r['game_id'] for x in rows if x['repeat']==rep and x['policy']==p for r in x['predictions']]
  assert len(seen)==a.expected_games and len(set(seen))==a.expected_games, f'expected one observation per game in repeat {rep}/{p}'
full={g:{rep:r['choice'] for rep,r in byrep.items()} for g,byrep in obs['all_K'].items()}
metrics=('human_hit','full_agreement','mean_rotations','early_stop_rate_K_gt_2'); gamevals={p:{} for p in policies}
for p in policies:
 for g,byrep in obs[p].items():
  human=sum(int(r['human_hit']) for r in byrep.values())/a.repeats
  agree=sum(int(r['choice']==full[g][rep]) for rep,r in byrep.items())/a.repeats
  rounds=sum(r['rotations'] for r in byrep.values())/a.repeats
  early=sum(int(r['k']>2 and r['rotations']==2) for r in byrep.values())/a.repeats
  gamevals[p][g]=(human,agree,rounds,early)
rng=random.Random(a.seed);ids=sorted(expected_ids);boot={p:{m:[] for m in metrics} for p in policies};diffboot={p:{m:[] for m in ('human_hit','full_agreement','mean_rotations')} for p in policies}
for _ in range(a.bootstrap_reps):
 sample=[ids[rng.randrange(len(ids))] for _ in ids]
 for p in policies:
  vs=[gamevals[p][g] for g in sample];base=[gamevals['all_K'][g] for g in sample]
  for j,m in enumerate(metrics): boot[p][m].append(float(np.mean([v[j] for v in vs])))
  # Shared game draws preserve the paired design for policy comparisons.
  for j,m in enumerate(('human_hit','full_agreement','mean_rotations')):
   diffboot[p][m].append(float(np.mean([v[j]-b[j] for v,b in zip(vs,base)])))
  denom=sum(sum(int(o['k']>2) for o in obs[p][g].values())/a.repeats for g in sample)
  numer=sum(gamevals[p][g][3] for g in sample)
  boot[p]['early_stop_rate_K_gt_2'][-1]=numer/denom if denom else 0.
def ci(v):
 s=sorted(v);return [s[int(.025*(len(s)-1))],s[int(.975*(len(s)-1))]]
summary={'status':'complete','input_sha256':hashlib.sha256(a.input.read_bytes()).hexdigest(),'repeats':a.repeats,'batches_per_repeat':a.expected_batches,'rows_per_repeat':a.expected_games,'unique_game_ids':len(ids),'batch_keys_unique':len(keys)==len(set(keys)),'one_row_per_game_per_repeat_per_arm':True,'bootstrap_game_seed':a.seed,'bootstrap_reps':a.bootstrap_reps,'policies':{}}
for p in policies:
 recs=[r for x in rows if x['policy']==p for r in x['predictions']]
 responses=[x['elapsed_seconds'] for x in rows if x['policy']==p for _ in x['predictions']]
 entry={'human_hits':sum(int(r['human_hit']) for r in recs),'human_hit':sum(int(r['human_hit']) for r in recs)/len(recs),'full_K_agreement':sum(int(r['choice']==full[r['game_id']][x['repeat']]) for x in rows if x['policy']==p for r in x['predictions'])/len(recs),'mean_rotations':sum(r['rotations'] for r in recs)/len(recs),'early_stop_rate_K_gt_2':sum(int(r['k']>2 and r['rotations']==2) for r in recs)/sum(int(r['k']>2) for r in recs),'synchronized_end_to_end_states_per_second':nstate[p]/secs[p],'batch_response_mean_ms':float(np.mean(batchlat[p]))*1000,'batch_response_p95_ms':float(np.quantile(batchlat[p],.95))*1000,'state_weighted_batch_response_mean_ms':float(np.mean(responses))*1000,'state_weighted_batch_response_p95_ms':float(np.quantile(responses,.95))*1000,'peak_allocated_bytes':peak[p],'paired_game_cluster_95ci':{m:ci(boot[p][m]) for m in metrics},'paired_difference_vs_all_K_95ci':{m:ci(diffboot[p][m]) for m in diffboot[p]}}
 summary['policies'][p]=entry
a.out.write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
