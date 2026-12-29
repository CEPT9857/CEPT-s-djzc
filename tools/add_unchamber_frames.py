#!/usr/bin/env python3
# 191退膛动画补充帧生成脚本（退膛 = 拔弹匣 → 拉栓归位 → 空放 → 插弹匣 → 收枪回 idle）
# 1. 拉栓归位段 unchamber_bolt_01..09：枪身保持 reload_12 的持枪姿态（其余部件直接复用 reload_12 模型），
#    仅枪栓做 0→挂机位→0 的 smoothstep 往返位移（内联 elements，display 取 bolt/reload_12 的持枪姿态）
# 2. 收枪回 idle 段 unchamber_ret_01..06：逐部件把 reload_26 的 display 按 smoothstep 插值到 idle，
#    末帧与 idle 完全一致，供 lib_animation_finish_unchamber 切 frame/idle 时无缝衔接
# 3. items/qbz191.json 为 15 个部件 select 补充上述新帧（幂等，重复执行不叠加）
# 4. 生成数据包 item_modifier/frame/unchamber_bolt_01..09.json 与 unchamber_ret_01..06.json
# 用法：python tools/add_unchamber_frames.py [datapack路径]
import copy
import json
import re
import sys
from pathlib import Path

RP = Path(__file__).resolve().parents[1]
ASSETS = RP / 'assets' / 'djzc191'
ITEMS = ASSETS / 'items'
FRAMES = ASSETS / 'models' / 'item' / 'qbz191' / 'frames'
PARTS = ASSETS / 'models' / 'item' / 'qbz191' / 'parts'
DP = Path(sys.argv[1]) if len(sys.argv) > 1 else (RP.parents[1] / 'saves' / '冬季战场1.0.7' / 'datapacks' / 'djzc444')
MOD_DIR = DP / 'data' / 'djzc191' / 'item_modifier' / 'frame'
BOLT_COUNT = 9
RET_COUNT = 6
BOLT_FROM_Z = 8.315   # 枪栓原位（bolt）Z 起点
BOLT_DZ_MAX = 2.249   # 挂机位（bolt_dz_088）相对原位的 Z 位移
BOLT_LEN = 0.360      # 枪栓实体 Z 长度

VIEWS = ('rotation', 'translation', 'scale')
DEF = {'rotation': [0.0, 0.0, 0.0], 'translation': [0.0, 0.0, 0.0], 'scale': [1.0, 1.0, 1.0]}


def smooth(t):
    return t * t * (3 - 2 * t)


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def gen_bolt_frames():
    tmpl = load(PARTS / 'bolt_dz_088.json')
    bolt_disp = load(FRAMES / 'bolt' / 'reload_12.json')['display']
    ts = [0.0, 0.25, 0.5, 0.75, 1.0]
    offs = [round(BOLT_DZ_MAX * smooth(t), 3) for t in ts]
    offs = offs + offs[-2::-1]  # 0→挂机位→0 对称往返
    for idx in range(1, BOLT_COUNT + 1):
        off = offs[idx - 1]
        elements = copy.deepcopy(tmpl['elements'])
        elements[0]['from'][2] = round(BOLT_FROM_Z + off, 3)
        elements[0]['to'][2] = round(BOLT_FROM_Z + off + BOLT_LEN, 3)
        obj = {
            'credit': tmpl['credit'],
            'texture_size': copy.deepcopy(tmpl['texture_size']),
            'textures': copy.deepcopy(tmpl['textures']),
            'elements': elements,
            'display': copy.deepcopy(bolt_disp),
            'parent': 'djzc191:item/qbz191/parts/_base',
        }
        (FRAMES / 'bolt' / f'unchamber_bolt_{idx:02d}.json').write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('生成 bolt/unchamber_bolt_01..%02d（拉栓往返，offset=%s）' % (BOLT_COUNT, offs))


def lerp_display(start, end, s):
    out = {}
    for view in end.keys():
        sv = start.get(view, {})
        ev = end.get(view, {})
        vd = {}
        for f in VIEWS:
            a = sv.get(f, DEF[f])
            b = ev.get(f, DEF[f])
            vd[f] = [round(a[i] + (b[i] - a[i]) * s, 3) for i in range(3)]
        out[view] = vd
    return out


def gen_ret_frames():
    parts = sorted(p.name for p in FRAMES.iterdir() if p.is_dir() and (p / 'reload_26.json').exists() and (p / 'idle.json').exists())
    for part in parts:
        src = load(FRAMES / part / 'reload_26.json')
        dst = load(FRAMES / part / 'idle.json')
        for k in range(1, RET_COUNT + 1):
            if k == RET_COUNT:
                disp = copy.deepcopy(dst['display'])
            else:
                disp = lerp_display(src['display'], dst['display'], smooth(k / RET_COUNT))
            obj = {'parent': src.get('parent') or dst.get('parent'), 'display': disp}
            (FRAMES / part / f'unchamber_ret_{k:02d}.json').write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('生成 %d 个部件 × unchamber_ret_01..%02d（reload_26 → idle 收枪过渡）' % (len(parts), RET_COUNT))


def patch_items():
    path = ITEMS / 'qbz191.json'
    data = load(path)
    hit = {'bolt': 0, 'static': 0}

    def walk(node):
        if isinstance(node, dict):
            if node.get('type') == 'minecraft:select':
                cases = node.get('cases') or []
                flat = {}
                for c in cases:
                    w = c.get('when')
                    if isinstance(w, str):
                        flat[w] = c
                    elif isinstance(w, list):
                        for x in w:
                            flat[str(x)] = c
                if 'reload_26' in flat and 'reload_12' in flat:
                    m = re.search(r'frames/([a-z0-9_]+)/reload_26', json.dumps(flat['reload_26'].get('model')))
                    part = m.group(1) if m else None
                    if part:
                        # 幂等：先移除旧的同名新帧
                        cases = [c for c in cases if not (isinstance(c.get('when'), str) and (c['when'].startswith('unchamber_bolt_') or c['when'].startswith('unchamber_ret_')))]
                        r12_model = flat['reload_12'].get('model')
                        for idx in range(1, BOLT_COUNT + 1):
                            if part == 'bolt':
                                model = {'type': 'minecraft:model', 'model': f'djzc191:item/qbz191/frames/bolt/unchamber_bolt_{idx:02d}'}
                            else:
                                model = copy.deepcopy(r12_model)
                            cases.append({'when': f'unchamber_bolt_{idx:02d}', 'model': model})
                        for idx in range(1, RET_COUNT + 1):
                            cases.append({'when': f'unchamber_ret_{idx:02d}', 'model': {'type': 'minecraft:model', 'model': f'djzc191:item/qbz191/frames/{part}/unchamber_ret_{idx:02d}'}})
                        node['cases'] = cases
                        hit['bolt' if part == 'bolt' else 'static'] += 1
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('物品定义补帧：枪栓select', hit['bolt'], '其余部件select', hit['static'])


def gen_modifiers():
    MOD_DIR.mkdir(parents=True, exist_ok=True)
    for name in [f'unchamber_bolt_{i:02d}' for i in range(1, BOLT_COUNT + 1)] + [f'unchamber_ret_{i:02d}' for i in range(1, RET_COUNT + 1)]:
        obj = {'function': 'minecraft:set_custom_model_data', 'strings': {'values': [name], 'mode': 'replace_section', 'offset': 0, 'size': 1}}
        (MOD_DIR / f'{name}.json').write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('生成 item_modifier/frame/unchamber_bolt_01..%02d 与 unchamber_ret_01..%02d' % (BOLT_COUNT, RET_COUNT))


if __name__ == '__main__':
    gen_bolt_frames()
    gen_ret_frames()
    patch_items()
    gen_modifiers()
    print('完成：数据包', DP)
