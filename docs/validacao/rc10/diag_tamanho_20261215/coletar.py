import json,glob,sys,os
sys.stdout.reconfigure(encoding="utf-8")
base=sys.argv[1]; os.chdir(base)
regs=[]
for f in sorted(glob.glob("rc10/execucao_*/bateria_*.jsonl")):
    for l in open(f,encoding="utf-8"):
        r=json.loads(l)
        for t in r.get("turnos") or []:
            regs.append(dict(arq=f,grupo=r.get("grupo"),id=r.get("id") or r.get("turno"),msg=t.get("pergunta") or r.get("msg") or "",autor=t.get("autor"),rota=t.get("rota"),est=",".join(t.get("estrategias") or []),status=t.get("status"),tok=t.get("tokens_out") or 0,chamadas=t.get("chamadas") or 1,chars=len(t.get("resposta") or "")))
for f in sorted(glob.glob("m169_conversas_indep4_2026121[45]_*.jsonl")):
    for l in open(f,encoding="utf-8"):
        r=json.loads(l)
        if not r.get("turno"): continue
        for fa in r["falas"]:
            regs.append(dict(arq=f,grupo="indep4",id=r["turno"],msg=r.get("mensagem",""),autor=fa.get("autor"),rota=fa.get("rota"),est=",".join(fa.get("estrategias") or []),status=fa.get("status"),tok=fa.get("tokens_saida") or 0,chamadas=fa.get("chamadas") or 1,chars=len(fa.get("texto") or "")))
json.dump(regs,open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False)
print(len(regs))
