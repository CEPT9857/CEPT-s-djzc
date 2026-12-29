#!/usr/bin/env python3
# 弹匣压弹/退弹动画补间生成脚本
# 对原有6个关键帧模型（01..06）做线性时间插值，生成逐tick播放的连续帧模型，
# 同步扩展物品模型定义（items/*.json）与数据包帧修饰器（item_modifier/mag_frame、ammo_frame）。
# 用法：python tools/interpolate_mag_frames.py [datapack路径]
import json
import sys
from pathlib import Path

RP = Path(__file__).resolve().parents[1]
ASSETS = RP / 'assets' / 'djzc191'
MODELS = ASSETS / 'models' / 'item'
ITEMS = ASSETS / 'items'
DP = Path(sys.argv[1]) if len(sys.argv) > 1 else (RP.parents[1] / 'saves' / '冬季战场1.0.7' / 'datapacks' / 'djzc444')
MOD_DIR = DP / 'data' / 'djzc191' / 'item_modifier'
KEYFRAMES = Path(__file__).resolve().parent / 'keyframes'

# (模型命名前缀, 目标帧数, 物品定义里的 custom_model_data 前缀)
GROUPS = [
    ('qbz191_mag_load', 20, 'load'),
    ('qbu201_mag_load', 30, 'load'),
    ('ammo_58_feed', 20, 'feed'),
    ('ammo_127_feed', 30, 'feed'),
]
ITEM_PLANS = {
    'qbz191_mag.json': {'load': 20, 'unload': 20},
    'qbu201_mag.json': {'load': 30, 'unload': 30},
    'ammo_58.json': {'feed': 20},
    'ammo_127.json': {'feed': 30},
}
MODIFIER_PLANS = {
    'mag_frame/load': 30,
    'mag_frame/unload': 30,
    'ammo_frame/feed': 30,
}
SKIP_KEYS = {'origin', 'axis'}


def lerp(a, b, t):
    if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return round(a + (b - a) * t, 4)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [lerp(x, y, t) for x, y in zip(a, b)]
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for key in a:
            if key in b and key not in SKIP_KEYS:
                out[key] = lerp(a[key], b[key], t)
        return out
    return a


def interp_frame(frames, t):
    i = min(int(t), len(frames) - 2)
    a = t - i
    fa, fb = frames[i], frames[min(i + 1, len(frames) - 1)]
    out = json.loads(json.dumps(fa))
    if 'display' in fa and 'display' in fb:
        out['display'] = lerp(fa['display'], fb['display'], a)
    if 'elements' in fa and 'elements' in fb and len(fa['elements']) == len(fb['elements']):
        for k, (ea, eb) in enumerate(zip(fa['elements'], fb['elements'])):
            eo = out['elements'][k]
            for key in ('from', 'to'):
                if key in ea and key in eb:
                    eo[key] = lerp(ea[key], eb[key], a)
            if 'rotation' in ea and 'rotation' in eb and 'angle' in ea['rotation'] and 'angle' in eb['rotation']:
                eo['rotation']['angle'] = lerp(ea['rotation']['angle'], eb['rotation']['angle'], a)
    return out


def gen_models():
    for prefix, count, _ in GROUPS:
        frames = []
        for i in range(1, 7):
            p = KEYFRAMES / f'{prefix}_{i:02d}.json'
            frames.append(json.loads(p.read_text(encoding='utf-8')))
        for j in range(1, count + 1):
            t = (j - 1) * 5 / (count - 1)
            obj = interp_frame(frames, t)
            out = MODELS / f'{prefix}_{j:02d}.json'
            out.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        for old in MODELS.glob(f'{prefix}_*.json'):
            try:
                idx = int(old.stem.rsplit('_', 1)[1])
            except ValueError:
                continue
            if idx > count:
                old.unlink()
        print('模型', prefix, '->', count, '帧')


def expand_items():
    for name, plan in ITEM_PLANS.items():
        path = ITEMS / name
        data = json.loads(path.read_text(encoding='utf-8'))
        cases = data['model'].get('cases', [])
        kept = []
        templates = {}
        for c in cases:
            when = c.get('when')
            hit = None
            for p in plan:
                if isinstance(when, str) and when.startswith(p + '_'):
                    hit = p
                    break
            if hit is None:
                kept.append(c)
            else:
                templates[hit] = c['model']['model'].rsplit('_', 1)[0]
        new_cases = list(kept)
        for p in plan:
            if p == 'unload':
                base = templates.get('load')
                if base is None:
                    continue
                total = plan['load']
                for idx in range(1, plan[p] + 1):
                    new_cases.append({'when': f'unload_{idx:02d}', 'model': {'type': 'minecraft:model', 'model': f'{base}_{total + 1 - idx:02d}'}})
            elif p in templates:
                for idx in range(1, plan[p] + 1):
                    new_cases.append({'when': f'{p}_{idx:02d}', 'model': {'type': 'minecraft:model', 'model': f'{templates[p]}_{idx:02d}'}})
        data['model']['cases'] = new_cases
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        print('物品定义', name, {k: len([c for c in new_cases if isinstance(c.get('when'), str) and c['when'].startswith(k + '_')]) for k in plan})


def gen_modifiers():
    for prefix, count in MODIFIER_PLANS.items():
        folder, label = prefix.split('/')
        d = MOD_DIR / folder
        d.mkdir(parents=True, exist_ok=True)
        for j in range(1, count + 1):
            val = f'{label}_{j:02d}'
            obj = {'function': 'minecraft:set_custom_model_data', 'strings': {'values': [val], 'mode': 'replace_all'}}
            (d / f'{label}_{j:02d}.json').write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
        for old in d.glob(f'{label}_*.json'):
            try:
                idx = int(old.stem.rsplit('_', 1)[1])
            except ValueError:
                continue
            if idx > count:
                old.unlink()
        print('帧修饰器', prefix, '->', count, '个')


def cleanup_unload_models():
    for pre in ('qbz191_mag_unload', 'qbu201_mag_unload'):
        for old in MODELS.glob(f'{pre}_*.json'):
            old.unlink()
    print('已清理旧退弹专用帧模型（退弹改倒放压弹帧）')


if __name__ == '__main__':
    gen_models()
    expand_items()
    gen_modifiers()
    cleanup_unload_models()
    print('完成：数据包', DP)
