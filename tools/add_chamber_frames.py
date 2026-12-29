#!/usr/bin/env python3
# 191上膛（解除空仓挂机）复进归位帧生成脚本
# 空仓挂机时枪栓停在挂机位（bolt_dz_088，即 idle_open / aim_hold_open 的枪栓位置），
# 解除挂机时枪栓不再后拉，直接从挂机位沿导轨向前归位到原位（bolt）：
# 1. 生成 frames/bolt/chamber_01..09.json（9 帧 smoothstep 缓动的枪栓位移，内联 elements，display 取 bolt/idle 的握持姿态）
# 2. 在 items/qbz191.json 的各个自定义模型 select 中加入 chamber_01..09（幂等，重复执行不叠加）：
#    - 枪栓部件指向 bolt/chamber_0X
#    - 其余部件直接复用各自 fallback（即 idle 静态姿态）
# 3. 生成数据包 item_modifier/frame/chamber_01..09.json
# 用法：python tools/add_chamber_frames.py [datapack路径]
import copy
import json
import sys
from pathlib import Path

RP = Path(__file__).resolve().parents[1]
ASSETS = RP / 'assets' / 'djzc191'
ITEMS = ASSETS / 'items'
FRAMES = ASSETS / 'models' / 'item' / 'qbz191' / 'frames'
PARTS = ASSETS / 'models' / 'item' / 'qbz191' / 'parts'
DP = Path(sys.argv[1]) if len(sys.argv) > 1 else (RP.parents[1] / 'saves' / '冬季战场1.0.7' / 'datapacks' / 'djzc444')
MOD_DIR = DP / 'data' / 'djzc191' / 'item_modifier' / 'frame'
COUNT = 9
BOLT_FROM_Z = 8.315   # 枪栓原位（bolt）Z 起点
BOLT_DZ_MAX = 2.249   # 挂机位（bolt_dz_088）相对原位的 Z 位移
BOLT_LEN = 0.360      # 枪栓实体 Z 长度


def gen_bolt_frames():
    idle = json.loads((FRAMES / 'bolt' / 'idle.json').read_text(encoding='utf-8'))
    tmpl = json.loads((PARTS / 'bolt_dz_088.json').read_text(encoding='utf-8'))
    for idx in range(1, COUNT + 1):
        t = (idx - 1) / (COUNT - 1)
        s = t * t * (3 - 2 * t)  # smoothstep：起步缓、中段快、闭锁前减速
        off = round(BOLT_DZ_MAX * (1 - s), 3)
        elements = copy.deepcopy(tmpl['elements'])
        elements[0]['from'][2] = round(BOLT_FROM_Z + off, 3)
        elements[0]['to'][2] = round(BOLT_FROM_Z + off + BOLT_LEN, 3)
        obj = {
            'credit': tmpl['credit'],
            'texture_size': copy.deepcopy(tmpl['texture_size']),
            'textures': copy.deepcopy(tmpl['textures']),
            'elements': elements,
            'display': copy.deepcopy(idle['display']),
            'parent': 'djzc191:item/qbz191/parts/_base',
        }
        out = FRAMES / 'bolt' / f'chamber_{idx:02d}.json'
        out.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('生成 bolt/chamber_01..%02d（挂机位→原位复进归位）' % COUNT)


def patch_items():
    path = ITEMS / 'qbz191.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    hit = {'bolt': 0, 'static': 0}

    def walk(node):
        if isinstance(node, dict):
            if node.get('type') == 'minecraft:select':
                cases = node.get('cases') or []
                probe = None
                for c in cases:
                    if c.get('when') == 'inspect_21':
                        probe = c.get('model')
                        break
                if probe is not None:
                    # 幂等：先移除旧的 chamber_ 帧再重新追加
                    cases = [c for c in cases if not str(c.get('when', '')).startswith('chamber_')]
                    probe_text = json.dumps(probe, ensure_ascii=False)
                    if 'frames/bolt/inspect_21' in probe_text:
                        for idx in range(1, COUNT + 1):
                            cases.append({'when': f'chamber_{idx:02d}', 'model': {'type': 'minecraft:model', 'model': f'djzc191:item/qbz191/frames/bolt/chamber_{idx:02d}'}})
                        hit['bolt'] += 1
                    else:
                        fb = node.get('fallback')
                        for idx in range(1, COUNT + 1):
                            cases.append({'when': f'chamber_{idx:02d}', 'model': copy.deepcopy(fb)})
                        hit['static'] += 1
                    node['cases'] = cases
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('物品定义补帧：枪栓select', hit['bolt'], '静态select', hit['static'])


def gen_modifiers():
    MOD_DIR.mkdir(parents=True, exist_ok=True)
    for idx in range(1, COUNT + 1):
        obj = {'function': 'minecraft:set_custom_model_data', 'strings': {'values': [f'chamber_{idx:02d}'], 'mode': 'replace_section', 'offset': 0, 'size': 1}}
        (MOD_DIR / f'chamber_{idx:02d}.json').write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('生成 item_modifier/frame/chamber_01..%02d' % COUNT)


if __name__ == '__main__':
    gen_bolt_frames()
    patch_items()
    gen_modifiers()
    print('完成：数据包', DP)
