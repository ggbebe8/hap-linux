"""Add the newly requested lock gesture, preserving existing YAML and overrides."""
from datetime import datetime
from pathlib import Path
import shutil
import sys
import yaml


def migrate(path):
    path = Path(path)
    if not path.exists():
        return False
    text = path.read_text()
    data = yaml.safe_load(text)
    if not isinstance(data, dict) or 'gestures' not in data:
        return False  # Package defaults already supply the new gesture.
    gestures = data['gestures']
    if not isinstance(gestures, list):
        raise ValueError('gestures must be a list')
    if any(g.get('name') == 'lock_screen' or
           (g.get('fingers', 1) == 4 and g.get('sequence') == ['DOWN']) for g in gestures):
        return False  # Never replace an existing user binding.
    entry = dict(name='lock_screen', label='화면 잠금', fingers=4,
                 sequence=['DOWN'], action=dict(type='key', keys=['SUPER', 'L']))
    node = next(value for key, value in yaml.compose(text).value if key.value == 'gestures')
    if node.flow_style:
        extra = yaml.safe_dump(entry, allow_unicode=True, default_flow_style=True, width=10000).strip()
        index = node.end_mark.index - 1
        updated = text[:index] + (', ' if gestures else '') + extra + text[index:]
    else:
        extra = yaml.safe_dump([entry], allow_unicode=True, sort_keys=False)
        indent = ' ' * node.start_mark.column
        extra = ''.join(indent + line if line.strip() else line for line in extra.splitlines(True))
        index = node.end_mark.index
        updated = text[:index] + ('\n' if index and text[index-1] != '\n' else '') + extra + text[index:]
    yaml.safe_load(updated)
    backup = path.with_name(path.name + '.' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.bak')
    shutil.copy2(path, backup)
    path.write_text(updated)
    print(f'네 손가락 화면 잠금 추가. 설정 백업: {backup}')
    return True

if __name__ == '__main__':
    migrate(sys.argv[1])
