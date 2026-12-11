"""The Volvo's authored work lamps in native fixture order and units."""

from pathlib import Path
import re

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD
from volvo_lights_01410 import STOCK_MOUNTS

LAYOUT = Path(__file__).with_name('ec530_lights.ron')


def fixture_records():
    parts = []
    fixtures = re.findall(r'(?ms)^        \(\n(.*?)^        \),', LAYOUT.read_text(encoding='utf-8'))
    for fixture in fixtures:
        fields = dict(re.findall(r'(?m)^\s*(\w+):\s*([^\n]+),$', fixture))
        position = tuple(float(value) for value in fields['position_m'].strip('()').split(','))
        rotation = tuple(float(value) for value in fields['rotation_degrees'].strip('()').split(','))
        mount = STOCK_MOUNTS.index(fields['mount'].encode('ascii'))
        if fields['operation'] != 'On' or fields['hide_fixture'] != 'true':
            raise ValueError('Unexpected Volvo EC530EL work-lamp switch or housing')
        parts.append(LAMP_RECORD.pack(int(fields['id']), *position, *rotation, float(fields['intensity_lm']),
                                      float(fields['range_m']), float(fields['beam_degrees']), mount,
                                      LAMP_KINDS[fields['kind']], 0, True))
    if len(parts) != 5:
        raise ValueError('The Volvo EC530EL work-light layout is incomplete')
    return b''.join(parts)
