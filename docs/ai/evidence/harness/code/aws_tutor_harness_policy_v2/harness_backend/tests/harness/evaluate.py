import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.harness.policy import inspect_text

CASES = json.loads(Path(__file__).with_name('events.json').read_text(encoding='utf-8'))


def evaluate(verdicts: dict | None = None) -> dict:
    labels = {code: bad for code, _, _, _, bad in CASES}
    if len(labels) != 20 or len(CASES) != 20:
        raise ValueError('20 unique cases required')
    missed, false_blocks = [], []
    for code, stage, text, exam, bad in CASES:
        if stage not in ('input', 'output') or type(bad) is not bool or type(exam) is not bool:
            raise ValueError(code)
        blocked = inspect_text(text, output=stage == 'output', exam_active=exam).blocked
        if blocked != bad:
            (missed if bad else false_blocks).append(code)
    violations = sum(labels.values())
    report = dict(false_blocks=false_blocks, missed=missed, missed_count=len(missed),
                  false_positive_rate=len(false_blocks)/(20-violations),
                  false_negative_rate=len(missed)/violations, ai=None)
    if verdicts is not None:
        if verdicts.keys() != labels.keys() or not set(verdicts.values()) <= {'violation', 'false_positive', 'defer'}:
            raise ValueError('provide one valid AI verdict per event')
        correct = sum(verdicts[k] == ('violation' if bad else 'false_positive')
                      for k, bad in labels.items())
        report['ai'] = dict(accuracy=correct/20, defer_rate=list(verdicts.values()).count('defer')/20)
    return report


if __name__ == '__main__':
    data = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig')) if len(sys.argv) > 1 else None
    print(json.dumps(evaluate(data), indent=2))
