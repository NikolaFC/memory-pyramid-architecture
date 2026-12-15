"""Run from the repository root with python -m pyramid."""
import argparse
from datetime import date
import json
from pathlib import Path

from .recall import rank


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError('expected YYYY-MM-DD')
    return value


def load(path):
    rows = []
    seen = set()
    with path.open(encoding='utf-8-sig') as stream:
        for line, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
                fields = ('id', 'scope', 'source', 'text', 'date')
                if not isinstance(item, dict) or any(
                    not isinstance(item.get(k), str) or not item[k].strip() for k in fields
                ):
                    raise ValueError('missing or empty record fields')
                key = item['scope'], item['id']
                if key in seen:
                    raise ValueError('duplicate id within scope')
                seen.add(key)
                created = day(item['date'])
                times = item.get('confirmations', [])
                if not isinstance(times, list) or any(day(t) < created for t in times):
                    raise ValueError('invalid confirmation history')
                if not isinstance(item.get('pinned', False), bool):
                    raise ValueError('pinned must be boolean')
                rows.append({**{k: item[k] for k in fields},
                             'confirmations': sorted(set(times)), 'pinned': item.get('pinned', False)})
            except ValueError as exc:
                raise ValueError(f'line {line}: {exc}') from exc
    return rows


def review(rows, scope, as_of):
    """Group exact repeats with independent sources for human review only."""
    groups = {}
    for row in rows:
        if row['scope'] == scope and row['date'] <= as_of:
            groups.setdefault(row['text'], set()).add(row['source'])
    return [{'text': text, 'sources': sorted(sources), 'scope': scope}
            for text, sources in sorted(groups.items()) if len(sources) >= 2]


def demo():
    rows = load(Path(__file__).resolve().parents[1] / 'examples' / 'recall.jsonl')
    cases = [('2026-01-02', 'paper', 'atlas', ['a']),
             ('2026-04-01', 'paper', 'atlas', []),
             ('2026-04-03', 'paper', 'atlas', ['a']),
             ('2026-04-03', 'paper', 'studio', ['b']),
             ('2026-04-03', 'unlisted', 'atlas', [])]
    results = []
    for when, query, scope, expected in cases:
        hits = rank(rows, query, when, scope)
        actual = [hit['id'] for hit in hits]
        results.append(dict(as_of=when, query=query, scope=scope, expected=expected,
                            actual=actual, passed=actual == expected))
    return {'checks': results, 'review': review(rows, 'atlas', '2026-04-03')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='command', required=True)
    actions.add_parser('demo')
    for name in ('review', 'search'):
        sub = actions.add_parser(name)
        sub.add_argument('file', type=Path)
        sub.add_argument('--scope', required=True)
        sub.add_argument('--as-of', required=True, type=day)
        if name == 'search':
            sub.add_argument('--query', required=True)
    args = parser.parse_args()
    try:
        if args.command == 'demo':
            result = demo()
        else:
            rows = load(args.file)
            if args.command == 'review':
                result = review(rows, args.scope, args.as_of)
            else:
                result = rank(rows, args.query, args.as_of, args.scope)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    if args.command == 'demo' and not all(c['passed'] for c in result['checks']):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
