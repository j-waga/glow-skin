"""n8n の rakuten_/yahoo_ CSV（原本）から data/prices_page.json を作る。⛔️prices.json（診断が読む）は触らない。
使い方: python3 make_prices_page.py rakuten_X.csv yahoo_Y.csv prev_prices.json out.json"""
import csv, json, sys, re
from datetime import datetime
rk, yh, prevf, out = sys.argv[1:5]
KEY = {'COSRX':'cosrx','The Ordinary':'theordinary','ラロッシュポゼ':'lrp','ソフィーナiP':'sofina_ip','無印良品 敏感肌用':'muji',
 '無印良品 エイジングケア':'muji_age','無印良品 薬用クリアケア':'muji_clear','ラネージュ':'laneige','オバジ':'obagi','POLA':'pola',
 'キュレル':'curel','クリニーク':'clinique','anua':'anua','IOPE':'iope','CeraVe':'cerave','エトヴォス':'etvos','ちふれ':'chifure',
 '肌ラボ':'hadalabo','DECORTÉ':'decorte','ミノン':'minon','トランシーノ':'transino','アルージェ':'arouge','アスタリフト':'astalift',
 '雪花秀':'sulwhasoo','アドライズ':'adryS','メラノCC':'melanocc','ビオレ':'biore'}
def rows(f, media):
    for x in csv.DictReader(open(f, encoding='utf-8-sig')):
        if x['ブランド'] == 'POLA' and 'イマース' not in x['商品名']: continue
        yield KEY[x['ブランド']], media, x
def cut(s, n): s = re.sub(r'\s+', ' ', s.replace('　', ' ')).strip(); return s if len(s) <= n else s[:n-1] + '…'
cands = {}
at = None
for f, m in ((rk, '楽天'), (yh, 'Yahoo!')):
    for k, media, x in rows(f, m):
        at = max(at or x['取得日時'], x['取得日時']) if m == 'Yahoo!' else at
        c = dict(media=media, product=cut(x['取得商品名'], 80), shop=cut(x['ショップ名'], 30),
                 url=x['商品URL'] if media == '楽天' else '')
        if x['総額'] and x['成否'].startswith('取得'):
            cands.setdefault(k, []).append(dict(c, total=int(x['総額']), incl=True))
        elif x['本体価格'] and '送料別' in x['成否']:
            cands.setdefault(k, []).append(dict(c, total=int(x['本体価格']), incl=False))
prev = json.load(open(prevf, encoding='utf-8'))
items = {}
for k in KEY.values():
    cs = cands.get(k, [])
    inc = [c for c in cs if c['incl']]
    if inc:
        b = min(inc, key=lambda c: (c['total'], c['media'] != '楽天'))
    else:
        b = min([c for c in cs if c['media'] == '楽天'] or cs, key=lambda c: c['total'])
    live = {kk: b[kk] for kk in ('product', 'media', 'total', 'shop')}
    if b['url']: live['url'] = b['url']
    if not b['incl']: live['note'] = '送料別・要確認'
    p = prev['items'].get(k, {}).get('live')
    if p:
        live['prev'] = p['total']
        # 2026-12-18：前回と土台（送料込み／送料別）が違うときは差を出さない（ページ側で「比較できません」）
        if ('送料別' in p.get('note', '')) != ('送料別' in live.get('note', '')):
            live['prev_note'] = '前回は送料込みの価格でした' if '送料別' in live.get('note', '') else '前回は送料別の価格でした'
        elif p['media'] != live['media']: live['prev_note'] = f"前回は{p['media']}の価格でした"
        elif p.get('shop') != live['shop']: live['prev_note'] = '安い店が入れ替わりました'
    items[k] = {'live': live}
r_at = next(csv.DictReader(open(rk, encoding='utf-8-sig')))['取得日時']
y_at = next(csv.DictReader(open(yh, encoding='utf-8-sig')))['取得日時']
gen = max(r_at, y_at)
json.dump({'schema': 'glow-prices-page-1', 'generated_at': datetime.strptime(gen, '%Y-%m-%d %H:%M').strftime('%Y-%m-%dT%H:%M:00+09:00'),
           'prev_at': prev['generated_at'], 'source': f'n8n CSV原本 {rk.split("/")[-1]} / {yh.split("/")[-1]}（値段帳ページ専用。診断は読まない）',
           'items': items}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for k, v in items.items(): print(k, v['live']['media'], v['live']['total'], v['live']['shop'], v['live'].get('prev'), v['live'].get('prev_note', ''), v['live'].get('note', ''))
