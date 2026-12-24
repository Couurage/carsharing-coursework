import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def decode_results(raw):
    decoder = json.JSONDecoder()
    results = []
    remaining = raw.strip()
    while remaining:
        result, end = decoder.raw_decode(remaining)
        results.append(result)
        remaining = remaining[end:].lstrip()
    return results


def make_report(version, baseline, measured, plans):
    added_payments = measured['measure_payments'] - baseline['baseline_payments']
    lines = [
        '# Результаты замеров',
        '',
        version,
        '',
        f"Исходных платежей: {baseline['baseline_payments']}. Добавлено: {added_payments}.",
        f"Выборка 1 января 2026 UTC: {measured['measure_rows']} строк.",
        'Три запуска каждого варианта на одинаковых данных.',
        '',
        '| Вариант | План | Время, мс | Медиана, мс | Буферы hit/read |',
        '|---|---|---|---|---|',
    ]
    for label, group in (('Без индекса', plans[:3]), ('С индексом', plans[3:])):
        times = [plan['Execution Time'] for plan in group]
        buffers = [
            f"{plan['Plan'].get('Shared Hit Blocks', 0)}/{plan['Plan'].get('Shared Read Blocks', 0)}"
            for plan in group
        ]
        lines.append(
            f"| {label} | {group[0]['Plan']['Node Type']} | {', '.join(map(str, times))} "
            f"| {median(times):.3f} | {', '.join(buffers)} |"
        )
    lines += [
        '',
        'Локальный замер с прогретыми данными. Полные планы сохранены в benchmark-plans.json.',
    ]
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'benchmark-results')
    output = parser.parse_args().output_dir
    args = ['psql', os.environ['DATABASE_URL'], '-X', '-qAt', '-v', 'ON_ERROR_STOP=1']
    raw = subprocess.check_output(args + ['-f', str(ROOT / 'scripts/benchmark.sql')], text=True)
    results = decode_results(raw)
    if len(results) != 9:
        raise ValueError(f'Ожидалось 9 результатов, получено {len(results)}')
    baseline, measured, *explain, after = results
    plans = [entry[0] for entry in explain]
    if measured['measure_payments'] - baseline['baseline_payments'] != 200000:
        raise ValueError('Неполная загрузка тестовых платежей')
    if any(plan['Plan']['Actual Rows'] != measured['measure_rows'] for plan in plans):
        raise ValueError('Планы сравнивают разные наборы строк')
    if after['remaining_payments'] != baseline['baseline_payments']:
        raise ValueError('Тестовые платежи не откатились')

    version = subprocess.check_output(args + ['-c', 'SELECT version()'], text=True).strip()
    output.mkdir(parents=True, exist_ok=True)
    (output / 'benchmark-plans.json').write_text(
        json.dumps({'version': version, 'baseline': baseline, 'measured': measured, 'plans': plans}, indent=2) + '\n'
    )
    report = make_report(version, baseline, measured, plans)
    (output / 'benchmark-summary.md').write_text(report)
    print(report, end='')


if __name__ == '__main__':
    main()
