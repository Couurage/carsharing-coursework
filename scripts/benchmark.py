"""Run against an initialized disposable DB; DATABASE_URL is required."""
import json
import os
from pathlib import Path
import statistics
import subprocess

root = Path(__file__).resolve().parents[1]
url = os.environ['DATABASE_URL']
args = ['psql', url, '-X', '-qAt', '-v', 'ON_ERROR_STOP=1']
raw = subprocess.check_output(args + ['-f', str(root / 'scripts/benchmark.sql')], text=True)
decoder = json.JSONDecoder()
plans = []
remaining = raw.strip()
while remaining:
    plan, end = decoder.raw_decode(remaining)
    plans.append(plan[0])
    remaining = remaining[end:].lstrip()
assert len(plans) == 6, len(plans)
assert all(p['Plan']['Actual Rows'] == 548 for p in plans)
version = subprocess.check_output(args + ['-c', 'SELECT version()'], text=True).strip()
out = root / 'docs/results'
out.mkdir(exist_ok=True)
(out / 'benchmark-plans.json').write_text(json.dumps({'version': version, 'synthetic_payments': 200000, 'plans': plans}, indent=2) + '\n')
lines = ['# Результат замеров', '', version, '', '200 000 синтетических платежей + 67 исходных. Выборка: 548 строк за 1 января 2026 UTC. Три последовательных запуска каждого варианта в одной сессии; данные одинаковые. Синтетические данные откатились.', '', '| Вариант | План | Время, мс | Медиана, мс | Буферы hit/read (корневой узел) |', '|---|---|---|---|---|']
for label, group in [('Без индекса', plans[:3]), ('С индексом', plans[3:])]:
    times = [p['Execution Time'] for p in group]
    buffers = [f"{p['Plan'].get('Shared Hit Blocks', 0)}/{p['Plan'].get('Shared Read Blocks', 0)}" for p in group]
    lines.append(f"| {label} | {group[0]['Plan']['Node Type']} | {', '.join(map(str, times))} | {statistics.median(times):.3f} | {', '.join(buffers)} |")
lines += ['', 'Это локальный синтетический эксперимент с прогретыми данными; результаты не характеризуют production и не доказывают ускорение всех запросов. Полные планы сохранены в benchmark-plans.json.']
(out / 'benchmark-summary.md').write_text('\n'.join(lines) + '\n')
print('\n'.join(lines))
