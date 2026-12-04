"""Exporta a base oficial e as tabelas tratadas pelo dashboard, sem executar a interface."""
import ast
import hashlib
import json
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import numpy as np

root = Path(__file__).resolve().parent
source = root / "CONTAS A PAGAR SAMUEL ANTUNES.xlsx"
app = root / "appsamuel.py"
code = app.read_text(encoding="utf-8")
tree = ast.parse(code)
env = {"pd": pd, "np": np, "unicodedata": unicodedata, "Path": Path}
class Validation:
    def error(self, message): raise ValueError(message)
    def write(self, *args): print(*args)
    def stop(self): raise ValueError("Base incompatível com dashboard")
env["st"] = Validation()
names = {"normalizar_texto", "consolidar_descricao_parcelada", "converter_numero_br", "achar_coluna", "preparar_base", "mes_ano_label", "periodo_por_data", "ordenar_periodos", "preparar_projetos_para_chat", "calcular_dre_periodo", "calcular_dfc_periodo"}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in names or isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"MESES_ORDEM", "MESES_ABREV"} for t in node.targets):
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(app), "exec"), env)
with pd.ExcelFile(source) as xls:
    raw = {name: pd.read_excel(xls, name, header=None) for name in xls.sheet_names}
    env.update(contas=pd.read_excel(xls, "relatorio_contas_pagar"), base_raw=raw["BASE"], recebimentos=pd.read_excel(xls, "RECEBIMENTO"), projetos=pd.read_excel(xls, "PROJETOS"))
env["receita_cmv"] = env["projetos"].copy()
start = code.index('contas.columns =')
end = code.index('# PREPARAÇÃO E MOTOR DE PERGUNTAS E RESPOSTAS', start)
exec(compile(code[start:end], str(app), "exec"), env)
out = root / "dados_ia"
tmp = root / ".dados_ia_tmp"
if tmp.exists(): shutil.rmtree(tmp)
tmp.mkdir()
index = {"fonte": source.name, "sha256_excel": hashlib.sha256(source.read_bytes()).hexdigest(), "sha256_app": hashlib.sha256(app.read_bytes()).hexdigest(), "atualizado_utc": datetime.now(timezone.utc).isoformat(), "tabelas": {}}
def export(name, df, **metadata):
    folder = tmp / name
    folder.mkdir(parents=True, exist_ok=True)
    parts = []
    for i in range(0, len(df), 100):
        path = folder / f"{i//100+1:05d}.json"
        path.write_text(df.iloc[i:i+100].to_json(orient="values", date_format="iso", force_ascii=False, double_precision=15), encoding="utf-8")
        parts.append(str(path.relative_to(tmp)))
    index["tabelas"][name] = {"colunas": [str(c) for c in df.columns], "linhas": len(df), "arquivos": parts, **metadata}
for i, (name, df) in enumerate(raw.items(), 1):
    export(f"originais/aba_{i:02d}", df, aba=name, cabecalho_na_primeira_linha=True)
for name in ("contas", "confirmadas", "atrasadas", "sem_classificacao", "base", "receita_cmv", "recebimentos", "projetos"):
    df = env[name]
    export(f"tratados/{name}", df)
    if "PERIODO" in df:
        for period, group in df.groupby("PERIODO", dropna=False):
            label = str(period).replace("/", "-") or "sem_periodo"
            export(f"periodos/{label}/{name}", group)
periods = sorted(set().union(*(set(env[n]["PERIODO"].dropna()) for n in ("confirmadas","atrasadas","receita_cmv","recebimentos"))) - {""})
summary = []
for period in periods:
    row = {"periodo": period}
    for n, col in (("receita_cmv","RECEITA"),("receita_cmv","CMV"),("recebimentos","RECEBIMENTO"),("confirmadas","Valor total"),("atrasadas","Valor total")):
        df = env[n]
        row[n+"_"+col] = float(df.loc[df["PERIODO"].eq(period), col].sum())
    summary.append(row)
(tmp / "resumo_mensal.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
(tmp / "indice.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
if out.exists(): shutil.rmtree(out)
tmp.rename(out)
print(f"Exportadas {len(index['tabelas'])} tabelas e {len(periods)} períodos.")
