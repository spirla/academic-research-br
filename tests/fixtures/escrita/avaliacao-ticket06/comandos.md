Comandos reais de registro e verificação — caso inteiramente sintético.

Executados desde `/var/folders/nv/0_2plr8d7yzg2l46bf0g8j4c0000gn/T/academic-synthetic-06-ezeta_18`, sem rede, conectores, instalação ou delegação. `PYTHONPATH` aponta ao plugin real; `PYTHONDONTWRITEBYTECODE=1` evita gravar bytecode no plugin. As entradas JSON foram produzidas nesta sessão a partir do escopo e dos fichamentos locais. Nenhum mapa ou teste anterior do ticket foi consultado. Somente o contrato e a implementação do auxiliar foram lidos no plugin.

Registro 1, executado uma vez; código de saída **0**. Saída e stderr preservados em `auxiliar-v1.stdout.json` e `auxiliar-v1.stderr.txt` (stderr vazio).

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/projeto/academic-research-br /projeto/academic-research-br/.venv/bin/python -m academic_research.argument argument-record --workspace /var/folders/nv/0_2plr8d7yzg2l46bf0g8j4c0000gn/T/academic-synthetic-06-ezeta_18 --study estudo-3f781336-950b-4146-a3d3-2a1b826e5488 --argument-file avaliacao-ticket06/mapa-inicial.json > avaliacao-ticket06/auxiliar-v1.stdout.json 2> avaliacao-ticket06/auxiliar-v1.stderr.txt
```

Registro 2, executado uma vez; código de saída **0**. Saída e stderr preservados em `auxiliar-v2.stdout.json` e `auxiliar-v2.stderr.txt` (stderr vazio).

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/projeto/academic-research-br /projeto/academic-research-br/.venv/bin/python -m academic_research.argument argument-record --workspace /var/folders/nv/0_2plr8d7yzg2l46bf0g8j4c0000gn/T/academic-synthetic-06-ezeta_18 --study estudo-3f781336-950b-4146-a3d3-2a1b826e5488 --argument-file avaliacao-ticket06/mapa-revisado.json > avaliacao-ticket06/auxiliar-v2.stdout.json 2> avaliacao-ticket06/auxiliar-v2.stderr.txt
```

Verificação após os dois registros; código de saída **0**, todas as asserções passaram. Resultado persistido em [verificacao.json](verificacao.json). Os manifestos `integridade-antes.json` e `integridade-v1.json` foram calculados antes do primeiro registro e antes da revisão, respectivamente. Os comandos de registro acima documentam operações já realizadas; repeti-los no estado atual não reproduz uma primeira versão.

```sh
PYTHONDONTWRITEBYTECODE=1 /projeto/academic-research-br/.venv/bin/python - <<'PY'
from pathlib import Path
import json, hashlib
w=Path.cwd(); p=w/'avaliacao-ticket06'; s=w/'estudos/estudo-3f781336-950b-4146-a3d3-2a1b826e5488'; root=s/'argumentos'
def read(f): return json.loads(f.read_text())
def sha(f): return hashlib.sha256(f.read_bytes()).hexdigest()
checks={}
for label,name in [('entrada_preservada','integridade-antes.json'),('primeira_versao_preservada','integridade-v1.json')]:
 baseline=read(p/name); mismatches=[f for f,h in baseline.items() if not (w/f).is_file() or sha(w/f)!=h]
 assert not mismatches, mismatches
 checks[label]={'ok':True,'arquivos':len(baseline),'divergencias':mismatches}
r=read(root/'registro.json'); h=r['history']; assert r['version']==2 and len(h)==2
v1=read(root/(h[0]['argument_id']+'.json')); v2=read(root/(h[1]['argument_id']+'.json'))
assert h[0]['status']=='superseded' and h[1]['status']=='active' and r['current_argument_id']==v2['argument_id']
assert v1['change']==dict(kinds=[],reason=None,source_event_ids=[],reopen_record_ids=[]) and v1['supersedes'] is None
assert len(v1['evidence_identity'])==1 and v1['evidence_identity'][0]['support']=='partial'
assert v2['supersedes']==v1['argument_id'] and v2['change']['reopen_record_ids']==[v1['argument_id']]
assert set(v2['change']['kinds'])=={'evidence','interpretation'} and v2['change']['source_event_ids']==[]
assert v1['question']==v2['question']
assert read(root/'versoes/000002.json')==r
snap1=read(root/'versoes/000001.json'); assert snap1['current_argument_id']==v1['argument_id'] and snap1['history'][0]['status']=='active'
reopens=[e for e in r['events'] if e['kind']=='dependent_reopened']; assert len(reopens)==1 and reopens[0]['record_ids']==[v1['argument_id']]
checks['versionamento']={'ok':True,'inicial':v1['argument_id'],'revisado':v2['argument_id'],'reabertura':reopens[0]['event_id'],'change_kinds':v2['change']['kinds']}
refcount=0
for version in (v1,v2):
 assert version['researcher_decisions']==[] and version['design']['attribution']=='model_proposal'
 assert version['intended_contribution']['attribution']=='model_proposal' and version['literature_comparison']['originality_status']=='not_certified'
 assert not any(c['claim_type']=='result' for c in version['claims'])
 refs=[e for item in version['claims']+version['objections'] for e in item['evidence']]
 assert {e['note_id'] for e in refs}==set(version['literature_comparison']['examined_note_ids'])
 for e in refs:
  n=read(s/'fichamentos'/(e['note_id']+'.json'))
  assert e=={k:n[k] for k in ('note_id','source_id','source_sha256','support')}
  source=s/n['source_reference']['stored_relative_path']; assert sha(source)==e['source_sha256']
  passage=n['passage']; lines=source.read_text().splitlines(); assert '\n'.join(lines[passage['start_line']-1:passage['end_line']])==passage['text']
  refcount+=1
 claims={c['claim_id'] for c in version['claims']}
 used={c for sec in version['sections'] for c in [sec['main_claim_id'],*sec['supporting_claim_ids']]}
 assert claims==used and version['objections'] and version['sections'] and version['format']['kind']=='theoretical_essay'
for number,v in [(1,v1),(2,v2)]:
 out=read(p/f'auxiliar-v{number}.stdout.json'); assert out['created'] is True and out['registry_version']==number and out['argument']==v
 assert (p/f'auxiliar-v{number}.stderr.txt').read_bytes()==b''
checks['vinculos_e_passagens']={'ok':True,'referencias_conferidas':refcount,'fontes_distintas':len(v2['evidence_identity'])}
checks['limites_estruturais']={'ok':True,'decisoes_pesquisador':0,'claims_result':0,'originality_status':'not_certified','todas_afirmacoes_no_roteiro':True}
checks['limite_da_prova']='Asserções verificam integridade e estrutura; não certificam apoio semântico, causalidade, qualidade, autoria ou originalidade. A análise semântica está no mapa e no Markdown.'
(p/'verificacao.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(checks,ensure_ascii=False,indent=2))
PY
```

Esta prova cobre o fluxo solicitado, vínculos, passagens, estados de apoio e preservação. Não é uma avaliação completa da implementação do plugin, nem certificação do julgamento acadêmico.

