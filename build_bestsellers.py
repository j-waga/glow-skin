# -*- coding: utf-8 -*-
"""楽天スキンケア売れ筋の値段帳（glow_prices.html の一番上の欄）と、商品ページ（1品1枚）を作る。2026-11-03

使い方:
  python3 build_bestsellers.py rakuten_rank_*.csv ... popular_rakuten_*.csv ...
    rakuten_rank_*    … n8n GlowGuide 05（楽天スキンケア売れ筋120位）。ランキングに出ている店の値段とリンク
    popular_rakuten_* … n8n GlowGuide 07（売れ筋の定番を楽天全体で検索）。送料込みの最安と、送料別も含めた本体最安
  各 popular には、その時刻以前でいちばん新しい rakuten_rank を組み合わせる。
  data/qoo10_*.json  … 6品のQoo10（本人のChromeで取得）／ data/qoo10x_*.json … EXTRA（売れ筋に時々入る商品）のQoo10。形は同じ
  → glow_prices.html の <!--BESTSELLERS-->〜<!--/BESTSELLERS--> を書き換え / glow_item_<slug>.html / bestsellers.json

⛔️楽天のアフィリURLは手で打たない。CSVの affiliateUrl / 商品URL / 本体最安_URL を機械でそのまま入れる。
⛔️リンクの文字に値段を入れない（楽天アフィリエイトのガイドライン）。値段はリンクの外に書く。
⛔️セールの日程を書かない（楽天が公開する前の予告は禁止）。
⭐️送料が分からない店は除外せず「送料は店と地域によって異なります」と添えて本体価格で出す（本人決定 2026-10-09）。
⭐️glow_prices.html の27品の部分は build_prices_page.py が作る。こちらは印の間だけを書き換える（順番はどちらが先でもよい）。
"""
import csv, html, json, re, sys
from urllib.parse import quote
from datetime import datetime

BASE = "https://glow.stats-log.net/"
PAGE = "glow_prices.html"
A8_QOO10 = "https://px.a8.net/svt/ejp?a8mat=4AX8OC+BWOVM+4QYG+BW8O2&a8ejpredirect="   # A8.net Qoo10公式（提携済み・2026-08-28）
AMAZON_TAG = "glowhp-22"   # Amazonアソシエイト（値段は載せない。検索結果へのリンクだけ）
E = html.escape
yen = lambda v: f"{int(v):,}円"

# ── 売れ筋の定番（GlowGuide 07 の商品リストと同じ並び）
# rank_code … GlowGuide 05 の itemCode（ランキングの出品を特定する）
# median    … 10/10〜11/01の売れ筋8回で、8回とも上位。その中央の順位（claude/★実測_楽天スキンケア売れ筋8回分_…_20261101.md）
ITEMS = [
    dict(slug="elixir_retinopower", asin="B0FJXTTPPZ", key="エリクシール レチノパワー", brand="エリクシール", cat="クリーム",
         name="シュペリエル レチノパワー リンクルクリーム ba L 22g", amount=22, unit="g",
         rank_code="rakuten24:11354091", median=7.0, about="シワを改善する医薬部外品のクリーム（資生堂）。"),
    dict(slug="elixir_brightening_refill", asin="B0GC3J1CW7", key="エリクシール ブライトニング", brand="エリクシール", cat="化粧水",
         name="ブライトニング ローション つめかえ用 150mL", amount=150, unit="mL",
         rank_code="rakuten24:11386627", median=11.0, about="しみ・そばかすを防ぐ医薬部外品の化粧水（資生堂）。つめかえ用。"),
    dict(slug="attenir_cleanse_oil_350", asin="B0H29GJK1M", key="アテニア", brand="アテニア", cat="クレンジング",
         name="スキンクリア クレンズ オイル 350mL", amount=350, unit="mL",
         rank_code="attenir:10000252", median=1.5, about="メイク落としのオイル。350mLの大容量。"),
    dict(slug="aestura_atobarrier365", asin="B09YDCCJBJ", key="AESTURA", brand="エストラ", cat="クリーム",
         name="アトバリア365 クリーム 80mL", amount=80, unit="mL",
         rank_code="aestura-japan:10000007", median=17.0, about="セラミド配合の保湿クリーム（韓国 AESTURA）。"),
    dict(slug="fancl_mild_cleansing_oil", asin="B0GK5RBK1W", key="ファンケル", brand="ファンケル", cat="クレンジング",
         name="マイルドクレンジング オイル 120mL", amount=120, unit="mL",
         rank_code="fancl-shop:10009046", median=21.5, about="メイク落としのオイル。"),
    dict(slug="takami_skinpeel", asin="B010FZZWY8", key="タカミ", brand="タカミ", cat="美容液",
         name="タカミスキンピール 30mL", amount=30, unit="mL",
         rank_code="takami-labo:10000519", median=8.5, about="角質ケアの美容液。"),
]
CATS = ["クレンジング", "化粧水", "美容液", "クリーム"]

# ── 売れ筋に「時々」入る商品（2026-11-04 本人決定：記事の出口として商品ページだけ作る）
# ⛔️上の6品（上位に居続ける定番）とは選び方が違うので、値段帳の一覧（glow_prices.html）には載せない。
# ⛔️ページに「上位に居続けている」「8回すべて」と書かない。売れ筋に出た回数を、渡されたランキングから数えて書く。
# ⭐️値段は GlowGuide 07 が楽天全体を毎日2回検索した結果（popular_rakuten_* の同じ key の行）を使う。
EXTRA = [
    dict(slug="lululun_hydra_ex", asin="B0CJN2FRFD", key="ルルルン ハイドラEX", brand="ルルルン", cat="シートマスク",
         name="ハイドラ EX マスク 7枚入", amount=7, unit="枚",
         rank_code="lululun-shop:10000875",
         about="化粧水をふくませたシートマスク（7枚入）。ルルルンのハイドラシリーズの1つです。"),
]


def read(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))


def ts_of(path):
    m = re.search(r"(\d{8})_(\d{4})", path)
    return datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M")


def jdt(d):
    return f"{d.month}月{d.day}日 {d.hour}時"


def aff(u):
    u = (u or "").strip()
    if not u.startswith("https://hb.afl.rakuten.co.jp/"):
        raise SystemExit("⛔️楽天の公式アフィリURLではない値があります（手で直さないこと）")
    return u


def other_amount(name, it):
    import unicodedata
    n = unicodedata.normalize("NFKC", name).lower().replace(" ", "")
    unit = it.get("unit", "").lower()
    if not unit or not it.get("amount"):
        return False
    vals = {float(v) for v in re.findall(r"(\d+(?:\.\d+)?)" + re.escape(unit), n)}
    return any(v != float(it["amount"]) for v in vals)


def snapshot(rank_csv, pop_csv, qoo=None):
    """1回分（ランキング1本＋売れ筋の定番1本）から、商品ごとの候補と最安を出す。"""
    rank = {r["itemCode"]: r for r in read(rank_csv)} if rank_csv else {}
    pop = {r["ブランド"]: r for r in read(pop_csv)}
    out = {}
    for it in ITEMS:
        r, p = rank.get(it["rank_code"]), pop.get(it["key"])
        # 2026-12-25：売れ筋の店の出品も同じく、狙いと違う容量が商品名にあれば外す（12/24 アテニアの「175mL / 350mL」ページが 2,200円＝175mLの値段で出た）
        if r and other_amount(r.get("itemName", ""), it):
            r = None
        cands = []
        if r:
            cands.append(dict(kind="rank", media="楽天市場", shop=r["shopName"].replace("　", " "), price=int(r["itemPrice"]),
                              incl=r["postageFlag"] == "0", url=aff(r["affiliateUrl"]), rank=int(r["rank"]),
                              reviews=int(r["reviewCount"]), avg=float(r["reviewAverage"])))
        # 2026-12-18：狙いと違う容量が商品名に入っている出品（「175mL / 350mL」を選ぶページなど）は、表示の値段が別の容量のものなので外す
        if p and other_amount(p.get("取得商品名", ""), it):
            p = None
        if p and p["成否"] == "取得" and p["総額"]:
            cands.append(dict(kind="incl", media="楽天市場", shop=p["ショップ名"], price=int(p["総額"]), incl=True, url=aff(p["商品URL"])))
        if p and p.get("本体最安_価格"):
            cands.append(dict(kind="body", media="楽天市場", shop=p["本体最安_店"], price=int(p["本体最安_価格"]),
                              incl=p.get("本体最安_送料") == "送料込み", url=aff(p["本体最安_URL"])))
        # Qoo10（本人のChromeで取得・A8.netのリンク）。⛔️売れ筋の店の80%未満でレビュー10件未満は別物の疑いとして出さない
        for q in ((qoo or {}).get("items", {}).get(it["slug"], [])):
            if r and q["price"] < int(r["itemPrice"]) * 0.8 and q["rev"] < 10:
                continue
            cands.append(dict(kind="qoo10", media="Qoo10", shop="Qoo10", price=int(q["price"]), incl=bool(q["free"]),
                              url=A8_QOO10 + quote("https://www.qoo10.jp/g/" + q["code"], safe=""), rev=q["rev"]))
        uniq = []
        for c in cands:
            if not any(u["shop"] == c["shop"] and u["price"] == c["price"] for u in uniq):
                uniq.append(c)
        incl = [c for c in uniq if c["incl"]]
        rk = next((c for c in uniq if c["kind"] == "rank"), None)
        out[it["slug"]] = dict(
            rank=rk, best=min(incl, key=lambda c: c["price"]) if incl else None,
            best_r=min([c for c in incl if c["media"] == "楽天市場"], key=lambda c: c["price"], default=None),
            body=min([c for c in uniq if not c["incl"] and c["kind"] != "rank"], key=lambda c: c["price"], default=None),
            qoo10=min([c for c in uniq if c["kind"] == "qoo10"], key=lambda c: (not c["incl"], c["price"]), default=None))
    return out


def snapshot_qoo_only(qoo, it, rk):
    """前回のQoo10（同じ選び方：送料込みを優先し、その中の最安）"""
    best = None
    for q in qoo.get("items", {}).get(it["slug"], []):
        if rk and q["price"] < rk["price"] * 0.8 and q["rev"] < 10:
            continue
        c = dict(price=int(q["price"]), incl=bool(q["free"]))
        if best is None or (not c["incl"], c["price"]) < (not best["incl"], best["price"]):
            best = c
    return best


def collect(rank_csvs, pop_csvs, qoo=None, qoo_prev=None):
    ranks = sorted(rank_csvs, key=ts_of)
    snaps = []
    for pf in sorted(pop_csvs, key=ts_of):
        before = [r for r in ranks if ts_of(r) <= ts_of(pf)]
        last = pf == sorted(pop_csvs, key=ts_of)[-1]
        rk_file = before[-1] if (before and last) else None   # 売れ筋の店は最新回だけ使う（順位は出さない）
        snaps.append((ts_of(pf), ts_of(rk_file) if rk_file else ts_of(pf), snapshot(rk_file, pf, qoo if last else None)))
    if not snaps:
        raise SystemExit(__doc__)
    at, rank_at, now = snaps[-1]
    prev = snaps[0] if len(snaps) >= 2 else None   # 2026-12-11：毎週更新。比べるのは記録の最初（約1週間前）
    items = []
    for it in ITEMS:
        s = now[it["slug"]]
        if not s["best"]:
            # 2026-12-25：狙いの容量の値段が取れなかった品は、推測で値段を作らず今週は載せない（商品ページは前回のまま）
            print(f"⚠️{it['key']}（{it['slug']}）は今週、狙いの容量の値段が取れなかったので載せません", file=sys.stderr)
            continue
        hist = [dict(at=t.strftime("%Y-%m-%d %H:%M"), price=sn[it["slug"]]["best"]["price"],
                     shop=sn[it["slug"]]["best"]["shop"]) for t, _, sn in snaps if sn[it["slug"]]["best"]]
        # 値下がりは同じ土台（楽天市場の送料込み最安）どうしでしか比べない
        pb = prev[2][it["slug"]]["best_r"] if prev and prev[2][it["slug"]]["best_r"] else None
        qp = None
        if qoo_prev:
            qp = snapshot_qoo_only(qoo_prev, it, s["rank"]) if s["rank"] else None
        items.append(dict(it, rank_now=s["rank"], best=s["best"], body=s["body"], qoo10=s["qoo10"], hist=hist,
                          r_now=s["best_r"], r_prev=pb, q_prev=qp,
                          save=(s["rank"]["price"] - s["best"]["price"]) if s["rank"] else 0,
                          drop=(pb["price"] - s["best_r"]["price"]) if pb and s["best_r"] else 0, prev_price=pb["price"] if pb else None,
                          at=at.strftime("%Y-%m-%d %H:%M"), rank_at=rank_at.strftime("%Y-%m-%d %H:%M")))
    return items, at, (prev[0] if prev else None)


CSS = """<style>
.bs-img{display:block;line-height:0;background:#fff;border:1px solid #eee;border-radius:10px;overflow:hidden;width:max-content}
.bs-img img{display:block;object-fit:contain;background:#fff}
.bs-card .bs-img{margin:0 auto 8px}
td .bs-img{float:left;margin:2px 10px 4px 0}
#bestsellers{scroll-margin-top:60px}
.bs-tools{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 6px}
.bs-tools input{flex:1 1 220px;font-size:16px;padding:10px 12px;border:1px solid #ccc;border-radius:10px}
.bs-cats{display:flex;flex-wrap:wrap;gap:6px}
.bs-cats button{font-size:13px;padding:7px 12px;border:1px solid #ddd;border-radius:999px;background:#fff;cursor:pointer}
.bs-cats button[aria-pressed="true"]{background:#c0392b;color:#fff;border-color:#c0392b}
.bs-top{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:10px 0}
.bs-card{border:2px solid #c0392b;border-radius:14px;padding:12px 14px;background:#fff6f4}
.bs-card .k{font-size:12px;color:#777}.bs-card .n{font-weight:700;margin:2px 0 6px;line-height:1.4}
.bs-card .big{font-size:1.6rem;font-weight:700;color:#c0392b;line-height:1.2}
.bs-card .sv{font-size:.9rem;margin:4px 0 8px}
main.wrap a.buybtn,a.buybtn{display:inline-block;padding:8px 12px;border-radius:8px;background:#c0392b;color:#fff;border:0;text-decoration:none;font-size:.85rem;white-space:nowrap;margin:0}
main.wrap a.buybtn:hover{background:#a93226;color:#fff}
main.wrap a.buybtn.q10{background:#e4004f}main.wrap a.buybtn.amz{background:#232f3e}
.sm{display:block;font-size:.78rem;color:#777;margin-top:2px}
.save{color:#c0392b;font-weight:700}
.dn{display:block;font-size:.8rem;color:#1e7f4f;font-weight:700}.up{display:block;font-size:.8rem;color:#888}
.drop{display:inline-block;font-size:.72rem;background:#1e7f4f;color:#fff;border-radius:4px;padding:1px 6px;margin-left:4px}
table.bstbl td.num,table.bstbl th.num{text-align:right;white-space:nowrap}\ntable.bstbl td.num a.buybtn{margin-top:6px}
.bs-empty{display:none;color:#777}
.verdict{background:#fff6f4;border:2px solid #c0392b;border-radius:14px;padding:16px 18px;margin:14px 0}
.verdict .s{font-size:.85rem;color:#777}
.verdict .big{font-size:2rem;font-weight:700;color:#c0392b;line-height:1.25}
.verdict .sub{font-size:.95rem;margin-top:6px}
.buybox{display:flex;flex-direction:column;gap:10px;margin:14px 0}
.buyrow{display:flex;justify-content:space-between;align-items:center;border:1px solid #ddd;border-radius:10px;padding:10px 12px;gap:10px}
.buyrow.best{border-color:#c0392b;background:#fffaf9}
.buyrow .m{font-weight:700}.buyrow .s{font-size:.8rem;color:#777}
.buyrow .p{font-size:1.2rem;font-weight:700;white-space:nowrap}
.tag{display:inline-block;font-size:.72rem;background:#c0392b;color:#fff;border-radius:4px;padding:1px 6px;margin-left:6px}
.facts{list-style:none;padding:0;margin:10px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}
.facts li{background:#f7f4f1;border-radius:10px;padding:10px 12px;font-size:.85rem}
.facts b{display:block;font-size:1.15rem}
</style>
"""

JS = """<script>
(function(){var q=document.getElementById('bs-q'),bt=[].slice.call(document.querySelectorAll('.bs-cats button')),
rows=[].slice.call(document.querySelectorAll('[data-bs]')),em=document.getElementById('bs-empty'),cat='';
function norm(s){return (s||'').toLowerCase().replace(/\\s+/g,'').replace(/[ァ-ン]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-96)})}
function run(){var v=norm(q.value),n=0;rows.forEach(function(r){var ok=(!v||norm(r.getAttribute('data-bs')).indexOf(v)>=0)&&(!cat||r.getAttribute('data-cat')===cat);r.style.display=ok?'':'none';if(ok&&r.tagName==='TR')n++});em.style.display=n?'none':'block'}
q.addEventListener('input',run);bt.forEach(function(b){b.addEventListener('click',function(){cat=b.getAttribute('data-c');bt.forEach(function(x){x.setAttribute('aria-pressed',x===b?'true':'false')});run()})});})();
</script>"""

HOWTO = """<ul class="howto">
<li>2026年10〜11月に<strong>楽天市場のスキンケア売れ筋ランキング</strong>に続けて出ていた商品を選んでいます（順位は載せていません。すぐ入れ替わるためです）。</li>
<li>その商品の値段を<strong>楽天市場全体で毎日2回（10時台と18時台）自動で記録</strong>し、同じ商品名・同じ容量のものだけを比べています。セット品・容量違いは外しています。<strong>このページは毎週更新</strong>しています（記録の日時は上に表示）。</li>
<li>Qoo10の値段は、調べた週だけ載せています。レビューが極端に少なく、値段が売れ筋の店の8割を下回るものは、別の商品のおそれがあるため載せていません。</li>
<li><strong>送料込みの値段で比べています。</strong>送料が別の店は除外せず、本体の値段に「送料は店と地域によって異なります」と添えて載せています。</li>
<li>クーポンやポイントは含めていません。<strong>値段と在庫は変わります。</strong>買う前に必ずリンク先の表示を確かめてください。</li>
</ul>"""


# ── 商品写真（2026-12-06 GlowGuide）：img/products に写真がある商品だけ、見出しの左に出す。リンク先はAmazonの商品ページ
#    ⛔️楽天の画像をAmazonへのリンクに使わない。写真が無い商品（タカミ等）は見出しだけ
ITEM_IMG = {"aestura_atobarrier365": "aestura_atobarrier365", "attenir_cleanse_oil_350": "attenir_cleanse_oil",
            "elixir_brightening_refill": "elixir_brightening_refill", "elixir_retinopower": "elixir_retinopower",
            "fancl_mild_cleansing_oil": "fancl_mild_cleansing_oil", "lululun_hydra_ex": "lululun_hydra_ex"}
ITEM_IMG_CSS = (".item-head{display:flex;align-items:center;gap:14px}.item-head h1{flex:1;min-width:0}"
                ".item-img{flex:0 0 auto;display:block;width:88px;height:88px;background:#fff;border:1px solid #eee;"
                "border-radius:12px;overflow:hidden;line-height:0}.item-img img{width:100%;height:100%;object-fit:contain}"
                "@media(max-width:600px){.item-img{width:68px;height:68px}.item-head{gap:10px}}")


# ── 値段帳の売れ筋の欄の写真（2026-12-18 本人「商品箇所に画像が無い。購買欲が違う」）。data/product_images.json の bestsellers
#    /img/ で始まるものは保存済みの写真、それ以外は楽天の画像サーバーのパス。写真は商品ページへのリンク（商品名と同じ）
BS_IMG = json.load(open("data/product_images.json", encoding="utf-8"))["bestsellers"]


def bs_img(d, size):
    p = BS_IMG.get(d["slug"], "")
    if not p:
        return ""
    src = p if p.startswith("/img/") else f"https://tshop.r10s.jp/{p}?fitin=275:275"
    return (f'<a class="bs-img" href="/glow_item_{d["slug"]}.html"><img src="{E(src)}" alt="{E(d["brand"])} {E(d["name"])}" '
            f'width="{size}" height="{size}" loading="lazy" referrerpolicy="no-referrer-when-downgrade"></a>')


def h1_block(d, full):
    h1 = f'<h1>{E(full)}は、どこで買うと安いか</h1>'
    img = ITEM_IMG.get(d["slug"])
    if not img or not d.get("asin"):
        return h1
    u = f'https://www.amazon.co.jp/dp/{d["asin"]}?tag={AMAZON_TAG}'
    ev = f"gtag('event','affiliate_click',{{link_type:'amazon_image',event_category:'glow_item',brand_id:'{d['slug']}'}})"
    return (f'<div class="item-head"><a class="item-img" href="{u}" target="_blank" rel="sponsored nofollow noopener" onclick="{ev}">'
            f'<img src="/img/products/{img}.jpg" alt="{E(full)}" width="88" height="88"></a>{h1}</div>')


def breadcrumb_ld(d, full, url):
    """パンくずの構造化データ（2026-12-06）。⛔️Product の構造化データは入れない：値段が古いと検索結果に古い値段が出るため。"""
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Glow", "item": BASE},
        {"@type": "ListItem", "position": 2, "name": "売れ筋の値段帳", "item": f"{BASE}glow_prices.html"},
        {"@type": "ListItem", "position": 3, "name": full, "item": url}]}
    return '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + "</script>\n"


def btn(c):
    return f'<a class="buybtn{" q10" if c.get("media") == "Qoo10" else ""}" href="{E(c["url"])}" target="_blank" rel="sponsored nofollow noopener">{E(c.get("media", "楽天市場"))}で見る</a>'


def amazon_btn(d):
    # ASINが分かる商品はAmazonの商品ページへ直接（2026-11-03 本人のChromeで商品名・容量を照合済み）。無ければ検索結果へ
    if d.get("asin"):
        u = f'https://www.amazon.co.jp/dp/{d["asin"]}?tag={AMAZON_TAG}'
        label = "Amazonで見る"
    else:
        u = "https://www.amazon.co.jp/s?k=" + quote(f'{d["brand"]} {d["name"]}') + "&tag=" + AMAZON_TAG
        label = "Amazonで探す"
    return f'<a class="buybtn amz" href="{E(u)}" target="_blank" rel="sponsored nofollow noopener">{label}</a>'


def chg(now, prev):
    """前回比（同じ土台どうしだけ）。下がった＝緑、上がった＝灰"""
    if not now:
        return ""
    if not prev:
        return '<span class="sm">前回の記録なし（今回から記録）</span>'
    if prev.get("incl") is not None and now.get("incl") is not None and prev["incl"] != now["incl"]:
        return '<span class="sm">前回と送料の条件が違うため比べていません</span>'
    d = now["price"] - prev["price"]
    if d == 0:
        return '<span class="sm">前回と同じ</span>'
    pct = d / prev["price"] * 100
    if d < 0:
        return f'<span class="dn">▼{yen(-d)}（{pct:.1f}%）</span>'
    return f'<span class="up">▲{yen(d)}（+{pct:.1f}%）</span>'


def keyword(d):
    return f'{d["brand"]} {d["key"]} {d["name"]} {d["cat"]}'


def section(items, at, prev_at, qoo_at=None):
    by_save = sorted(items, key=lambda d: (-d["save"], d["brand"]))
    top = [d for d in by_save if d["save"] > 0][:3]
    drops = [d for d in items if d["drop"] > 0]
    cards = "".join(
        f'<div class="bs-card" data-bs="{E(keyword(d))}" data-cat="{d["cat"]}">{bs_img(d, 96)}<div class="k">{d["cat"]}</div>'
        f'<div class="n"><a href="/glow_item_{d["slug"]}.html">{E(d["brand"])} {E(d["name"])}</a></div>'
        f'<div class="big">{yen(d["best"]["price"])}</div>'
        f'<div class="sv">{E(d["best"]["media"])}・売れ筋の店（{yen(d["rank_now"]["price"])}）より<span class="save">{yen(d["save"])}安い</span></div>'
        f'{btn(d["best"])} {amazon_btn(d)}</div>' for d in top)
    if drops:
        drop_html = "<ul>" + "".join(
            f'<li><a href="/glow_item_{d["slug"]}.html">{E(d["brand"])} {E(d["name"])}</a>：'
            f'楽天市場 {yen(d["prev_price"])} → <strong>{yen(d["prev_price"] - d["drop"])}</strong>（{yen(d["drop"])}値下がり）</li>' for d in drops) + "</ul>"
    else:
        drop_html = f'<p>{jdt(prev_at) + "の記録から" if prev_at else "前週の記録から"}値下がりした品はありませんでした。</p>'
    def cell(c, label, prev):
        if not c:
            return f'<td data-l="{label}" class="num"><span class="sm">見つかりませんでした</span></td>'
        ship = "送料込み" if c["incl"] else "送料別"
        return (f'<td data-l="{label}" class="num"><strong>{yen(c["price"])}</strong><span class="sm">{ship}</span>'
                f'{chg(c, prev)}{btn(c)}</td>')
    trs = "".join(
        f'<tr data-bs="{E(keyword(d))}" data-cat="{d["cat"]}">'
        f'<td data-l="商品">{bs_img(d, 56)}<a href="/glow_item_{d["slug"]}.html"><strong>{E(d["brand"])}</strong><br>{E(d["name"])}</a>'
        f'<span class="sm">{d["cat"]}</span>'
        + (f'<span class="sm">売れ筋の店 {yen(d["rank_now"]["price"])}（{E(d["rank_now"]["shop"])}）</span>' if d["rank_now"] else "")
        +         f'{f"<span class=save>最安は売れ筋の店より{yen(d["save"])}安い（{E(d["best"]["media"])}）</span>" if d["save"] > 0 else ("<span class=sm>売れ筋の店がいちばん安い</span>" if d["rank_now"] else "")}</td>'
        + cell(d["r_now"], "楽天市場（送料込みの最安）", d["r_prev"])
        + (cell(d["qoo10"], "Qoo10", d["q_prev"]) if qoo_at else "")
        + f'<td data-l="Amazon" class="num">{amazon_btn(d)}</td></tr>'
        for d in by_save)
    catbtn = '<button type="button" data-c="" aria-pressed="true">すべて</button>' + "".join(
        f'<button type="button" data-c="{c}" aria-pressed="false">{c}</button>' for c in CATS)
    return f"""<!--BESTSELLERS-->
{CSS}<h2 id="bestsellers">楽天スキンケア売れ筋の値段帳（{"楽天市場・Qoo10" if qoo_at else "楽天市場"}・毎週更新）</h2>
<p class="sm">楽天市場 {jdt(at)}時点{f"・Qoo10 {jdt(qoo_at)}時点" if qoo_at else ""}・送料込み・クーポンとポイントは含めていません。このページは毎週更新しています。</p>
<div class="bs-tools"><input id="bs-q" type="search" placeholder="商品名で探す（例：レチノ、クレンジング）" aria-label="商品名で探す"><div class="bs-cats">{catbtn}</div></div>
<h3>{at.month}月{at.day}日の記録でいちばん得な{len(top)}品</h3>
<div class="bs-top">{cards}</div>
<h3>{f"{prev_at.month}月{prev_at.day}日" if prev_at else "前週"}から値下がりした品</h3>
{drop_html}
<h3>売れ筋の一覧（{"楽天市場・Qoo10・Amazon" if qoo_at else "楽天市場・Amazon"}）</h3>\n<p class="sm">並びは「いちばん安い店が、売れ筋の店よりいくら安いか」の大きい順です。▼は{f"{prev_at.month}月{prev_at.day}日" if prev_at else "前週"}の記録から下がった額と率、▲は上がった額と率です。</p>
<table class="bstbl"><thead><tr><th>商品</th><th class="num">楽天市場</th>{'<th class="num">Qoo10</th>' if qoo_at else ""}<th class="num">Amazon</th></tr></thead>
<tbody>{trs}</tbody></table>
<p id="bs-empty" class="bs-empty">見つかりませんでした。別の言葉で探してみてください。</p>
<p class="sm">商品名を押すと、その商品の値段の記録と、送料別の店も含めた比較が見られます。</p>
<h3>売れ筋の値段帳の調べ方</h3>
{HOWTO}
{JS}
<!--/BESTSELLERS-->"""


def item_page(d, items, src):
    head = src.split("<header", 1)[0]
    hdr = "<header" + src.split("<header", 1)[1].split("</header>", 1)[0] + "</header>"
    hdr = hdr.replace(' aria-current="page"', "")
    foot = "<footer" + src.split("<footer", 1)[1]
    best, rk, body = d["best"], d["rank_now"], d["body"]
    full = f'{d["brand"]} {d["name"]}'
    at = datetime.strptime(d["at"], "%Y-%m-%d %H:%M")
    title = f'{full}の最安値は？楽天市場の店を送料込みで比較（毎週更新） - Glow'
    desc = (f'{full}の値段を楽天市場で毎日2回記録し、毎週更新しています。{jdt(at)}時点の送料込みの最安は{yen(best["price"])}'
            f'（{best["shop"]}）。' + (f'売れ筋ランキングに出ている店（{rk["shop"]}）は{yen(rk["price"])}。' if rk else ''))
    url = f'{BASE}glow_item_{d["slug"]}.html'
    head = re.sub(r"<title>.*?</title>", f"<title>{E(title)}</title>", head, flags=re.S)
    head = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + E(desc), head)
    head = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m.group(1) + url, head)
    head = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + E(title), head)
    head = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1) + E(desc), head)
    head = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1) + url, head)
    head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
    head = head.replace("</head>", CSS + "<style>" + ITEM_IMG_CSS + "</style>\n" + breadcrumb_ld(d, full, url) + "</head>")

    def row(c, label, is_best=False):
        ship = "送料込み" if c["incl"] else "送料は店と地域によって異なります"
        tag = '<span class="tag">送料込みで最安</span>' if is_best else ""
        return (f'<div class="buyrow{" best" if is_best else ""}"><div><div class="m">{E(label)}{tag}</div>'
                f'<div class="s">{E(c["shop"]) + "・" if c["media"] != "Qoo10" else ""}{ship}{f"・レビュー{c['rev']}件" if c["media"] == "Qoo10" else ""}</div></div><div class="p">{yen(c["price"])}</div>{btn(c)}</div>')

    rows = [row(best, "売れ筋ランキングに出ている店" if best is rk else f'{best["media"]}で送料込みの最安', True)]
    if rk and rk is not best:
        rows.append(row(rk, "売れ筋ランキングに出ている店"))
    if body and body is not rk and body is not best and body["price"] < best["price"]:
        rows.append(row(body, f'{body["media"]}で本体の値段がいちばん安い店'))
    q = d.get("qoo10")
    if q and q is not best and q is not body:
        rows.append(row(q, "Qoo10"))
    rows.append('<div class="buyrow"><div><div class="m">Amazon</div><div class="s">Amazonの商品ページが開きます</div></div>'
                f'<div class="p"></div>{amazon_btn(d)}</div>')
    if not rk:
        verdict = f'{E(best["shop"])}が、送料込みでいちばん安い値段でした。'
    elif d["save"] > 0:
        verdict = f'売れ筋ランキングに出ている店（{E(rk["shop"])}）の{yen(rk["price"])}より<strong>{yen(d["save"])}安い</strong>店があります。'
    else:
        verdict = f'売れ筋ランキングに出ている店（{E(rk["shop"])}）が、送料込みでいちばん安い値段でした。'
    h = d["hist"]
    if len(h) >= 3:
        hist_block = ('<h2>値段の記録（楽天市場・送料込みの最安・毎朝10時台）</h2><table class="bstbl"><thead><tr><th>日時</th><th class="num">値段</th><th>店</th></tr></thead><tbody>'
                      + "".join(f'<tr><td data-l="日時">{jdt(datetime.strptime(x["at"], "%Y-%m-%d %H:%M"))}</td><td data-l="値段" class="num">{yen(x["price"])}</td><td data-l="店">{E(x["shop"])}</td></tr>' for x in h)
                      + "</tbody></table>")
    else:
        hist_block = (f'<h2>値段の記録</h2><p>この商品の値段の記録は{jdt(datetime.strptime(h[0]["at"], "%Y-%m-%d %H:%M"))}から始めました。'
                      '記録がたまったら、ここに値段の動きを載せます。</p>')
    rk_at = datetime.strptime(d["rank_at"], "%Y-%m-%d %H:%M")
    others = "".join(f'<li><a href="/glow_item_{o["slug"]}.html">{E(o["brand"])} {E(o["name"])}</a></li>'
                     for o in items if o["slug"] != d["slug"])
    main = f"""{hdr}
<main class="wrap">
<p class="pr-inline">※本ページには広告（アフィリエイトリンク）を含みます。報酬の有無は掲載順位に影響していません。</p>
<p class="crumb"><a href="/glow_prices.html#bestsellers">売れ筋の値段帳</a> ＞ {E(d["brand"])}</p>
{h1_block(d, full)}
<p class="lead">2026年10〜11月に楽天市場のスキンケア売れ筋に続けて出ていた商品です。<strong>楽天市場全体の値段を毎日2回、送料込みで記録し、このページは毎週更新</strong>しています。{E(d["about"])}</p>
<div class="verdict">
<div class="s">{jdt(at)}時点・送料込みの最安</div>
<div class="big">{yen(best["price"])}</div>
<div class="sub">{verdict}</div>
<div class="sub">1{d["unit"]}あたり {best["price"] / d["amount"]:.0f}円（{d["amount"]}{d["unit"]}）</div>
</div>
<h2>{at.month}月{at.day}日の値段</h2>
<div class="buybox">{''.join(rows)}</div>
<p class="sm">※クーポン・ポイントは含めていません。値段と在庫は変わります。買う前に必ずリンク先の表示を確かめてください。</p>
{hist_block}
<h2>このページの調べ方</h2>
{HOWTO}
<h2>ほかの売れ筋の値段</h2>
<ul>{others}</ul>
<p><a href="/glow_prices.html#bestsellers">売れ筋の値段帳（一覧）へ</a></p>
</main>
"""
    return head + main + foot


def extra_items(rank_csvs, pop_csvs, qoox=None):
    """売れ筋に時々入る商品（EXTRA）。ランキングに出た回数・最後に出た日と、最新の楽天全体の検索・Qoo10から最安を出す。"""
    ranks = sorted(rank_csvs, key=ts_of)
    pops = sorted(pop_csvs, key=ts_of)
    out = []
    for it in EXTRA:
        seen = []
        for rf in ranks:
            r = {x["itemCode"]: x for x in read(rf)}.get(it["rank_code"])
            if r:
                seen.append((ts_of(rf), r))
        hist, last_pop = [], None
        for pf in pops:
            p = {x["ブランド"]: x for x in read(pf)}.get(it["key"])
            if p and p["成否"] == "取得" and p["総額"]:
                hist.append(dict(at=ts_of(pf).strftime("%Y-%m-%d %H:%M"), price=int(p["総額"]), shop=p["ショップ名"]))
                last_pop = (ts_of(pf), p)
        if not last_pop:
            print(f"⚠️{it['key']} は GlowGuide 07 の記録がまだ無いので、ページを作りません")
            continue
        at, p = last_pop
        cands = [dict(kind="incl", media="楽天市場", shop=p["ショップ名"], price=int(p["総額"]), incl=True, url=aff(p["商品URL"]))]
        if p.get("本体最安_価格"):
            cands.append(dict(kind="body", media="楽天市場", shop=p["本体最安_店"], price=int(p["本体最安_価格"]),
                              incl=p.get("本体最安_送料") == "送料込み", url=aff(p["本体最安_URL"])))
        q_at = None
        if qoox:
            q_at = datetime.strptime(qoox["at"], "%Y-%m-%d %H:%M")
            for q in qoox.get("items", {}).get(it["slug"], []):
                cands.append(dict(kind="qoo10", media="Qoo10", shop="Qoo10", price=int(q["price"]), incl=bool(q["free"]),
                                  url=A8_QOO10 + quote("https://www.qoo10.jp/g/" + q["code"], safe=""), rev=q["rev"]))
        incl = [c for c in cands if c["incl"]]
        best = min(incl, key=lambda c: (c["price"], c["media"] != "楽天市場"))
        body = min([c for c in cands if not c["incl"]], key=lambda c: c["price"], default=None)
        qoo10 = min([c for c in cands if c["kind"] == "qoo10"], key=lambda c: (not c["incl"], c["price"]), default=None)
        last = None
        if seen:
            t, r = seen[-1]
            last = dict(at=t, rank=int(r["rank"]), price=int(r["itemPrice"]), shop=r["shopName"].replace("　", " "),
                        reviews=int(r["reviewCount"] or 0), avg=float(r["reviewAverage"] or 0), url=aff(r["affiliateUrl"]))
        out.append(dict(it, at=at, best=best, body=body, qoo10=qoo10, q_at=q_at, hist=hist, last=last,
                        n_seen=len(seen), n_rank=len(ranks), first_rank=ranks[0] and ts_of(ranks[0]),
                        seen=[(t, int(r["rank"])) for t, r in seen]))
    return out


def extra_page(d, items, src):
    """EXTRA の商品ページ。⛔️「上位に居続けている」とは書かない。"""
    head = src.split("<header", 1)[0]
    hdr = "<header" + src.split("<header", 1)[1].split("</header>", 1)[0] + "</header>"
    hdr = hdr.replace(' aria-current="page"', "")
    foot = "<footer" + src.split("<footer", 1)[1]
    best, body, q, last = d["best"], d["body"], d["qoo10"], d["last"]
    full = f'{d["brand"]} {d["name"]}'
    at = d["at"]
    title = f'{full}の最安値は？楽天市場の店を送料込みで比較（毎週更新） - Glow'
    desc = (f'{full}の値段を楽天市場で毎日2回記録し、毎週更新しています。{jdt(at)}時点の送料込みの最安は'
            f'{yen(best["price"])}（{best["media"]}・{best["shop"] if best["media"] != "Qoo10" else "Qoo10"}）。')
    url = f'{BASE}glow_item_{d["slug"]}.html'
    head = re.sub(r"<title>.*?</title>", f"<title>{E(title)}</title>", head, flags=re.S)
    head = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1) + E(desc), head)
    head = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m.group(1) + url, head)
    head = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1) + E(title), head)
    head = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1) + E(desc), head)
    head = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1) + url, head)
    head = re.sub(r'<script type="application/ld\+json">.*?</script>\s*', "", head, flags=re.S)
    head = head.replace("</head>", CSS + "<style>" + ITEM_IMG_CSS + "</style>\n" + breadcrumb_ld(d, full, url) + "</head>")

    def row(c, label, is_best=False):
        ship = "送料込み" if c["incl"] else "送料は店と地域によって異なります"
        tag = '<span class="tag">送料込みで最安</span>' if is_best else ""
        sub = (f'{E(c["shop"])}・' if c["media"] != "Qoo10" else "") + ship + (f'・レビュー{c["rev"]}件' if c["media"] == "Qoo10" else "")
        return (f'<div class="buyrow{" best" if is_best else ""}"><div><div class="m">{E(label)}{tag}</div>'
                f'<div class="s">{sub}</div></div><div class="p">{yen(c["price"])}</div>{btn(c)}</div>')

    rows = [row(best, f'{best["media"]}で送料込みの最安', True)]
    if body and body["price"] < best["price"]:
        rows.append(row(body, f'{body["media"]}で本体の値段がいちばん安い店'))
    if q and q is not best:
        rows.append(row(q, "Qoo10"))
    rows.append('<div class="buyrow"><div><div class="m">Amazon</div><div class="s">Amazonの商品ページが開きます</div></div>'
                f'<div class="p"></div>{amazon_btn(d)}</div>')
    if q and best["media"] != "Qoo10" and q["incl"] and q["price"] == best["price"]:
        verdict = f'楽天市場とQoo10が同じ{yen(best["price"])}（どちらも送料込み）でした。'
    elif best["media"] == "Qoo10":
        verdict = f'Qoo10がいちばん安い値段でした（楽天市場の送料込みの最安より安い）。'
    else:
        verdict = f'{E(best["shop"])}（{E(best["media"])}）が送料込みでいちばん安い値段でした。'
    h = d["hist"]
    if len(h) >= 3:
        hist_block = ('<h2>値段の記録（楽天市場・送料込みの最安・毎朝10時台）</h2><table class="bstbl"><thead><tr><th>日時</th><th class="num">値段</th><th>店</th></tr></thead><tbody>'
                      + "".join(f'<tr><td data-l="日時">{jdt(datetime.strptime(x["at"], "%Y-%m-%d %H:%M"))}</td><td data-l="値段" class="num">{yen(x["price"])}</td><td data-l="店">{E(x["shop"])}</td></tr>' for x in h)
                      + "</tbody></table>")
    else:
        hist_block = (f'<h2>値段の記録</h2><p>この商品の値段の記録は{jdt(datetime.strptime(h[0]["at"], "%Y-%m-%d %H:%M"))}から始めました。'
                      '記録がたまったら、ここに値段の動きを載せます。</p>')
    f0 = d["first_rank"]
    if last:
        seen_txt = "・".join(f'{t.month}/{t.day} {r}位' for t, r in d["seen"])
        rank_block = (f'<ul class="facts">'
                      f'<li>売れ筋に出た回数<b>{d["n_seen"]}回</b>{f0.month}月{f0.day}日からの記録のうち{d["n_rank"]}回分を調べて</li>'
                      f'<li>最後に出た日<b>{last["at"].month}月{last["at"].day}日 {last["rank"]}位</b>{E(last["shop"])}・{yen(last["price"])}</li>'
                      f'<li>レビュー<b>{last["reviews"]:,}件</b>平均{last["avg"]:.2f}（{E(last["shop"])}・{last["at"].month}月{last["at"].day}日時点）</li>'
                      f'</ul><p class="sm">売れ筋に出た日と順位：{seen_txt}。楽天スキンケア売れ筋（上位120位）に、ずっとではなく時々入る商品です。</p>')
    else:
        rank_block = f'<p>{f0.month}月{f0.day}日からの記録では、楽天スキンケア売れ筋（上位120位）には出ていません。</p>'
    others = "".join(f'<li><a href="/glow_item_{o["slug"]}.html">{E(o["brand"])} {E(o["name"])}</a></li>' for o in items)
    qnote = f'・Qoo10 {jdt(d["q_at"])}時点' if d["q_at"] else ""
    main = f"""{hdr}
<main class="wrap">
<p class="pr-inline">※本ページには広告（アフィリエイトリンク）を含みます。報酬の有無は掲載順位に影響していません。</p>
<p class="crumb"><a href="/glow_prices.html#bestsellers">売れ筋の値段帳</a> ＞ {E(d["brand"])}</p>
{h1_block(d, full)}
<p class="lead">{E(d["about"])}<strong>楽天市場を毎日2回検索して送料込みで記録し、このページは毎週更新</strong>しています。同じ商品名・同じ枚数（7枚入）に限って比べています。検索で見つからなかった店は比べられていないことがあります。</p>
<div class="verdict">
<div class="s">楽天市場 {jdt(at)}時点{qnote}・送料込みの最安</div>
<div class="big">{yen(best["price"])}</div>
<div class="sub">{verdict}</div>
<div class="sub">1{d["unit"]}あたり {best["price"] / d["amount"]:.0f}円（{d["amount"]}{d["unit"]}）</div>
</div>
<h2>{at.month}月{at.day}日の値段</h2>
<div class="buybox">{''.join(rows)}</div>
<p class="sm">※クーポン・ポイントは含めていません。値段と在庫は変わります。買う前に必ずリンク先の表示を確かめてください。28枚入りや複数個のセットは、このページの比較に入れていません。</p>
{hist_block}
<h2>このページの調べ方</h2>
<ul class="howto">
<li><strong>楽天市場を毎日2回（10時台と18時台）検索</strong>し、見つかった店のうち同じ商品名・同じ枚数のものだけを比べています。セット品・枚数違いは外しています。<strong>このページは毎週更新</strong>しています。</li>
<li>Qoo10の値段は、調べた週だけ載せています。</li>
<li><strong>送料込みの値段で比べています。</strong>送料が別の店は除外せず、本体の値段に「送料は店と地域によって異なります」と添えて載せています。</li>
<li>クーポンやポイントは含めていません。<strong>値段と在庫は変わります。</strong>買う前に必ずリンク先の表示を確かめてください。</li>
</ul>
<h2>楽天スキンケア売れ筋の定番の値段</h2>
<ul>{others}</ul>
<p><a href="/glow_prices.html#bestsellers">売れ筋の値段帳（一覧）へ</a></p>
</main>
"""
    return head + main + foot


def main(argv):
    ranks = [a for a in argv if "rakuten_rank_" in a]
    pops = [a for a in argv if "popular_rakuten_" in a]
    qf = [a for a in argv if "qoo10_" in a and "qoo10x_" not in a and a.endswith(".json")]
    qxf = [a for a in argv if "qoo10x_" in a and a.endswith(".json")]
    qoox = json.load(open(sorted(qxf)[-1], encoding="utf-8")) if qxf else None
    qoo = json.load(open(sorted(qf)[-1], encoding="utf-8")) if qf else None
    qoo_prev = json.load(open(sorted(qf)[-2], encoding="utf-8")) if len(qf) >= 2 else None
    qoo_at = datetime.strptime(qoo["at"], "%Y-%m-%d %H:%M") if qoo else None
    if not ranks or not pops:
        raise SystemExit(__doc__)
    items, at, prev_at = collect(ranks, pops, qoo, qoo_prev)
    src = open(PAGE, encoding="utf-8").read()
    if src.count("<!--BESTSELLERS-->") != 1 or src.count("<!--/BESTSELLERS-->") != 1:
        raise SystemExit("⛔️glow_prices.html に印がありません（build_prices_page.py を先に流すこと）")
    new = re.sub(r"<!--BESTSELLERS-->.*?<!--/BESTSELLERS-->", lambda m: section(items, at, prev_at, qoo_at), src, flags=re.S)
    open(PAGE, "w", encoding="utf-8").write(new)
    for d in items:
        open(f'glow_item_{d["slug"]}.html', "w", encoding="utf-8").write(item_page(d, items, new))
    for d in extra_items(ranks, pops, qoox):
        open(f'glow_item_{d["slug"]}.html', "w", encoding="utf-8").write(extra_page(d, items, new))
        print(f'{d["slug"]:28} （時々入る） → 最安 {d["best"]["price"]:>6} {d["best"]["media"]}・{d["best"]["shop"]}')
    json.dump(dict(at=at.strftime("%Y-%m-%d %H:%M"), items=[{k: v for k, v in d.items() if k != "about"} for d in items]),
              open("bestsellers.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for d in sorted(items, key=lambda d: -d["save"]):
        print(f'{d["slug"]:28} 売れ筋の店 {(d["rank_now"] or {}).get("price","-"):>6} → 最安 {d["best"]["price"]:>6}'
              f' {d["best"]["media"]:4} 差{d["save"]:>6}  前回差{d["drop"]:>5}  記録{len(d["hist"])}点')


if __name__ == "__main__":
    main(sys.argv[1:])
