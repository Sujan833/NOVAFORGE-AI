"""Renders a site plan into a complete, polished, fully working single page.

This is NovaForge's "studio" engine. Every site type has its own layout and
interactions; the vibe supplies colours, fonts, radius and hero style. All
forms post to the generated Flask backend (/api/orders, /api/contact) and
fall back to localStorage when the API is unreachable, so the page works in
the preview, from a file and on Render.
"""

import html as _html
import json
from typing import List

import design_systems as ds

E = lambda s: _html.escape(str(s if s is not None else ""), quote=True)  # noqa: E731


def money(value, cur: str) -> str:
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return E(value)
    if v == 0:
        return "Free"
    if cur == "₹":
        n = int(round(v))
        s = str(n)
        if len(s) > 3:  # Indian digit grouping 1,23,456
            head, tail = s[:-3], s[-3:]
            groups = []
            while len(head) > 2:
                groups.insert(0, head[-2:])
                head = head[:-2]
            if head:
                groups.insert(0, head)
            s = ",".join(groups) + "," + tail
        return f"₹{s}"
    return f"{cur}{v:,.0f}" if v >= 100 or v == int(v) else f"{cur}{v:,.2f}"


def _img(photo: dict, w: int = 800, cls: str = "", eager: bool = False) -> str:
    if not photo:
        return ""
    src = photo["url"].replace("w=900", f"w={w}")
    return (f'<img src="{E(src)}" alt="{E(photo.get("alt", ""))}" class="{cls}" '
            f'loading="{"eager" if eager else "lazy"}" decoding="async">')


# ---------------------------------------------------------------- CSS

def _css(v: dict, ptype: str) -> str:
    dark = v["dark"]
    shadow = "0 18px 50px rgba(0,0,0,.35)" if dark else "0 18px 50px rgba(30,20,10,.10)"
    card_bg = {"glass": "color-mix(in srgb, var(--surface) 72%, transparent)",
               "outline": "var(--surface)", "soft": "var(--surface)"}[v["card"]]
    card_border = "1px solid var(--border)"
    return f""":root{{
  --bg:{v['bg']};--surface:{v['surface']};--surface-2:{v['surface2']};--text:{v['text']};--muted:{v['muted']};
  --primary:{v['primary']};--primary-text:{v['primaryText']};--accent:{v['accent']};--border:{v['border']};
  --radius:{v['radius']};--radius-sm:calc({v['radius']} * .6);--shadow:{shadow};--card-bg:{card_bg};
  --font-head:'{v['heading']}',Georgia,serif;--font-body:'{v['body']}',system-ui,-apple-system,'Segoe UI',sans-serif;
  --max:1180px;--header-h:72px
}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{scroll-behavior:smooth;scroll-padding-top:calc(var(--header-h) + 12px)}}
body{{font-family:var(--font-body);background:var(--bg);color:var(--text);line-height:1.6;-webkit-font-smoothing:antialiased;overflow-x:hidden}}
img{{max-width:100%;display:block}}
a{{color:inherit;text-decoration:none}}
button,input,select,textarea{{font:inherit;color:inherit}}
h1,h2,h3,h4{{font-family:var(--font-head);line-height:1.12;letter-spacing:-.01em;font-weight:700}}
.container{{width:min(var(--max),92vw);margin-inline:auto}}
section{{padding:96px 0}}
.section-head{{max-width:680px;margin:0 auto 48px;text-align:center}}
.section-head.left{{margin-left:0;text-align:left}}
.eyebrow{{display:inline-flex;align-items:center;gap:.5rem;font-size:.78rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--primary);margin-bottom:.9rem}}
.eyebrow::before{{content:"";width:22px;height:2px;background:currentColor;border-radius:2px}}
.section-head h2{{font-size:clamp(2rem,4vw,3rem);margin-bottom:.8rem}}
.section-head p,.lead{{color:var(--muted);font-size:1.08rem}}
.btn{{display:inline-flex;align-items:center;justify-content:center;gap:.55rem;padding:.9rem 1.5rem;border-radius:999px;border:1px solid transparent;font-weight:600;cursor:pointer;transition:transform .2s,box-shadow .2s,background .2s,color .2s;white-space:nowrap}}
.btn:hover{{transform:translateY(-2px)}}
.btn:disabled{{opacity:.6;cursor:not-allowed;transform:none}}
.btn-primary{{background:var(--primary);color:var(--primary-text);box-shadow:0 10px 26px color-mix(in srgb,var(--primary) 35%,transparent)}}
.btn-ghost{{background:transparent;border-color:color-mix(in srgb,var(--text) 22%,transparent)}}
.btn-ghost:hover{{border-color:var(--primary);color:var(--primary)}}
.btn-light{{background:#fff;color:#111}}
.btn-sm{{padding:.55rem 1rem;font-size:.9rem}}
.btn-block{{width:100%}}
/* header */
.site-header{{position:fixed;inset:0 0 auto;z-index:50;height:var(--header-h);transition:background .3s,box-shadow .3s,border-color .3s;border-bottom:1px solid transparent}}
.site-header.scrolled,.site-header.solid{{background:color-mix(in srgb,var(--bg) 86%,transparent);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom-color:var(--border)}}
.nav{{height:100%;display:flex;align-items:center;justify-content:space-between;gap:1.5rem}}
.logo{{font-family:var(--font-head);font-weight:800;font-size:1.35rem;display:flex;align-items:center;gap:.6rem}}
.logo-mark{{width:36px;height:36px;border-radius:calc(var(--radius) * .6);background:linear-gradient(135deg,var(--primary),var(--accent));display:grid;place-items:center;color:var(--primary-text);font-size:1rem}}
.nav-links{{display:flex;gap:1.8rem;list-style:none}}
.nav-links a{{font-weight:500;font-size:.95rem;opacity:.85;position:relative;padding:.3rem 0}}
.nav-links a:hover,.nav-links a.active{{opacity:1;color:var(--primary)}}
.nav-actions{{display:flex;align-items:center;gap:.7rem}}
.icon-btn{{position:relative;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:var(--surface);border:1px solid var(--border);cursor:pointer;font-size:1.05rem}}
.badge-count{{position:absolute;top:-4px;right:-4px;min-width:20px;height:20px;border-radius:10px;background:var(--primary);color:var(--primary-text);font-size:.72rem;font-weight:700;display:grid;place-items:center;padding:0 5px}}
.menu-toggle{{display:none}}
.hero-on-image .site-header:not(.scrolled){{color:#fff}}
.hero-on-image .site-header:not(.scrolled) .icon-btn{{background:rgba(255,255,255,.14);border-color:rgba(255,255,255,.3);color:#fff}}
/* hero */
.hero{{position:relative;isolation:isolate;padding:calc(var(--header-h) + 72px) 0 96px;overflow:hidden}}
.hero h1{{font-size:clamp(2.6rem,6vw,4.6rem);margin:.4rem 0 1.2rem}}
.hero p.lead{{font-size:1.18rem;max-width:560px}}
.hero-ctas{{display:flex;flex-wrap:wrap;gap:.9rem;margin-top:2rem}}
.hero-meta{{display:flex;flex-wrap:wrap;gap:1.4rem;margin-top:2.4rem;font-size:.92rem}}
.hero-meta span{{display:flex;align-items:center;gap:.45rem;opacity:.9}}
.hero-fullbleed{{min-height:92vh;display:flex;align-items:center;color:#fff}}
.hero-fullbleed .hero-bg{{position:absolute;inset:0;z-index:-2}}
.hero-fullbleed .hero-bg img{{width:100%;height:100%;object-fit:cover;transform:scale(1.04);animation:slowzoom 18s ease-out forwards}}
.hero-fullbleed::after{{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(100deg,rgba(10,8,6,.78) 0%,rgba(10,8,6,.42) 50%,rgba(10,8,6,.05) 100%)}}
.hero-fullbleed .eyebrow{{color:var(--accent)}}
.hero-fullbleed p.lead{{color:rgba(255,255,255,.86)}}
.hero-fullbleed .btn-ghost{{color:#fff;border-color:rgba(255,255,255,.5)}}
@keyframes slowzoom{{to{{transform:scale(1)}}}}
.hero-split .hero-grid{{display:grid;grid-template-columns:1.05fr .95fr;gap:4rem;align-items:center}}
.hero-visual{{position:relative}}
.hero-visual img{{width:100%;aspect-ratio:4/5;object-fit:cover;border-radius:calc(var(--radius) * 1.4);box-shadow:var(--shadow)}}
.float-card{{position:absolute;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:var(--radius-sm);padding:.9rem 1.1rem;box-shadow:var(--shadow);display:flex;align-items:center;gap:.75rem;font-size:.9rem}}
.float-card strong{{display:block;font-size:1.1rem}}
.float-card.one{{left:-28px;bottom:40px}}
.float-card.two{{right:-18px;top:36px}}
.hero-centered{{text-align:center}}
.hero-centered .hero-inner{{max-width:860px;margin:0 auto}}
.hero-centered p.lead{{margin:0 auto}}
.hero-centered .hero-ctas{{justify-content:center}}
.hero-centered::before{{content:"";position:absolute;inset:-20% -10% auto;height:620px;z-index:-1;background:radial-gradient(600px 300px at 30% 30%,color-mix(in srgb,var(--primary) 45%,transparent),transparent 70%),radial-gradient(500px 280px at 70% 20%,color-mix(in srgb,var(--accent) 35%,transparent),transparent 70%);filter:blur(10px)}}
.gradient-text{{background:linear-gradient(90deg,var(--primary),var(--accent));-webkit-background-clip:text;background-clip:text;color:transparent}}
.browser{{margin:64px auto 0;max-width:1000px;border-radius:var(--radius);border:1px solid var(--border);background:var(--surface);box-shadow:var(--shadow);overflow:hidden}}
.browser-bar{{display:flex;gap:6px;padding:12px 14px;border-bottom:1px solid var(--border)}}
.browser-bar i{{width:11px;height:11px;border-radius:50%;background:var(--border)}}
.browser img{{width:100%;aspect-ratio:16/8;object-fit:cover}}
.pill{{display:inline-flex;align-items:center;gap:.5rem;padding:.4rem .9rem;border-radius:999px;background:color-mix(in srgb,var(--primary) 14%,transparent);color:var(--primary);font-weight:600;font-size:.85rem;border:1px solid color-mix(in srgb,var(--primary) 30%,transparent)}}
.logos{{display:flex;flex-wrap:wrap;justify-content:center;gap:2.6rem;margin-top:3rem;opacity:.55;font-family:var(--font-head);font-weight:700;font-size:1.15rem}}
/* cards & grids */
.grid{{display:grid;gap:1.6rem}}
.grid-2{{grid-template-columns:repeat(2,1fr)}}
.grid-3{{grid-template-columns:repeat(3,1fr)}}
.grid-4{{grid-template-columns:repeat(4,1fr)}}
.card{{background:var(--card-bg);border:{card_border};border-radius:var(--radius);overflow:hidden;transition:transform .25s,box-shadow .25s,border-color .25s;{'backdrop-filter:blur(12px);' if v['card'] == 'glass' else ''}}}
.card:hover{{transform:translateY(-5px);box-shadow:var(--shadow);border-color:color-mix(in srgb,var(--primary) 40%,var(--border))}}
.card-body{{padding:1.35rem 1.4rem 1.5rem}}
.card h3{{font-size:1.22rem;margin-bottom:.35rem}}
.card p{{color:var(--muted);font-size:.95rem}}
.card-media{{position:relative;overflow:hidden;aspect-ratio:4/3;background:var(--surface-2)}}
.card-media img{{width:100%;height:100%;object-fit:cover;transition:transform .6s}}
.card:hover .card-media img{{transform:scale(1.06)}}
.tag{{position:absolute;top:12px;left:12px;background:var(--primary);color:var(--primary-text);font-size:.72rem;font-weight:700;padding:.3rem .65rem;border-radius:999px;letter-spacing:.02em}}
.price{{font-weight:800;font-size:1.15rem;color:var(--primary);font-family:var(--font-body)}}
.price del{{color:var(--muted);font-weight:500;font-size:.9rem;margin-left:.4rem}}
.card-foot{{display:flex;align-items:center;justify-content:space-between;gap:1rem;margin-top:1rem}}
.icon-tile{{width:52px;height:52px;border-radius:calc(var(--radius) * .7);display:grid;place-items:center;font-size:1.5rem;background:color-mix(in srgb,var(--primary) 14%,transparent);margin-bottom:1rem}}
.feature{{padding:1.8rem}}
.feature h3{{margin-bottom:.5rem}}
/* toolbar & chips */
.toolbar{{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;justify-content:space-between;margin-bottom:2rem}}
.chips{{display:flex;flex-wrap:wrap;gap:.55rem}}
.chip{{padding:.55rem 1.1rem;border-radius:999px;border:1px solid var(--border);background:var(--surface);cursor:pointer;font-weight:600;font-size:.9rem;transition:all .2s}}
.chip:hover{{border-color:var(--primary)}}
.chip.active{{background:var(--primary);border-color:var(--primary);color:var(--primary-text)}}
.search{{position:relative;min-width:240px;flex:0 1 320px}}
.search input,.select{{width:100%;padding:.75rem 1rem .75rem 2.6rem;border-radius:999px;border:1px solid var(--border);background:var(--surface);outline:none}}
.select{{padding-left:1rem;width:auto;cursor:pointer}}
.search::before{{content:"⌕";position:absolute;left:1rem;top:50%;transform:translateY(-52%);opacity:.6;font-size:1.1rem}}
.search input:focus,.select:focus{{border-color:var(--primary)}}
.empty-state{{text-align:center;padding:3rem 1rem;color:var(--muted);display:none}}
.empty-state.show{{display:block}}
.stars{{color:#F5A623;letter-spacing:1px;font-size:.9rem}}
.wish{{position:absolute;top:12px;right:12px;width:38px;height:38px;border-radius:50%;border:none;background:rgba(255,255,255,.92);color:#111;cursor:pointer;font-size:1.05rem;display:grid;place-items:center;transition:transform .2s}}
.wish:hover{{transform:scale(1.1)}}
.wish.on{{color:#e11d48}}
/* split */
.split{{display:grid;grid-template-columns:1fr 1fr;gap:4.5rem;align-items:center}}
.split-media{{position:relative}}
.split-media img{{width:100%;aspect-ratio:5/4;object-fit:cover;border-radius:calc(var(--radius) * 1.3);box-shadow:var(--shadow)}}
.checklist{{list-style:none;display:grid;gap:.8rem;margin:1.6rem 0}}
.checklist li{{display:flex;gap:.7rem;align-items:flex-start}}
.checklist li::before{{content:"✓";flex:none;width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-size:.8rem;font-weight:800;background:color-mix(in srgb,var(--primary) 16%,transparent);color:var(--primary)}}
.stats{{display:grid;grid-template-columns:repeat(4,1fr);gap:1.2rem;margin-top:2.2rem}}
.stat strong{{display:block;font-family:var(--font-head);font-size:2.1rem;color:var(--primary)}}
.stat span{{color:var(--muted);font-size:.9rem}}
.alt-bg{{background:var(--surface-2)}}
/* testimonials */
.quote{{padding:2rem;display:flex;flex-direction:column;gap:1.2rem;height:100%}}
.quote blockquote{{font-size:1.05rem;line-height:1.7}}
.person{{display:flex;align-items:center;gap:.8rem;margin-top:auto}}
.person img{{width:48px;height:48px;border-radius:50%;object-fit:cover}}
.person small{{display:block;color:var(--muted)}}
/* gallery */
.gallery{{display:grid;grid-template-columns:repeat(4,1fr);grid-auto-rows:220px;gap:1rem}}
.gallery figure{{border-radius:var(--radius);overflow:hidden}}
.gallery figure:nth-child(1){{grid-column:span 2;grid-row:span 2}}
.gallery figure:nth-child(4){{grid-column:span 2}}
.gallery img{{width:100%;height:100%;object-fit:cover;transition:transform .6s}}
.gallery figure:hover img{{transform:scale(1.07)}}
/* forms */
.form-card{{background:var(--surface);border:1px solid var(--border);border-radius:calc(var(--radius) * 1.2);padding:2.2rem;box-shadow:var(--shadow)}}
.form-grid{{display:grid;grid-template-columns:1fr 1fr;gap:1rem}}
.field{{display:flex;flex-direction:column;gap:.4rem}}
.field.full{{grid-column:1/-1}}
.field label{{font-size:.85rem;font-weight:600}}
.field input,.field select,.field textarea{{padding:.85rem 1rem;border-radius:var(--radius-sm);border:1px solid var(--border);background:var(--bg);outline:none;transition:border-color .2s,box-shadow .2s;width:100%}}
.field textarea{{min-height:110px;resize:vertical}}
.field input:focus,.field select:focus,.field textarea:focus{{border-color:var(--primary);box-shadow:0 0 0 4px color-mix(in srgb,var(--primary) 16%,transparent)}}
.form-status{{margin-top:1rem;font-weight:600;min-height:1.4em}}
.form-status.ok{{color:#16a34a}}
.form-status.err{{color:#dc2626}}
.success-box{{display:none;text-align:center;padding:1.5rem 0}}
.success-box.show{{display:block}}
.success-box .big{{font-size:3rem}}
/* pricing */
.billing-toggle{{display:inline-flex;padding:5px;border-radius:999px;background:var(--surface);border:1px solid var(--border);margin:0 auto 2.6rem}}
.billing-toggle button{{border:none;background:transparent;padding:.55rem 1.2rem;border-radius:999px;cursor:pointer;font-weight:600}}
.billing-toggle button.active{{background:var(--primary);color:var(--primary-text)}}
.plan{{padding:2.2rem;display:flex;flex-direction:column;gap:1rem;position:relative}}
.plan.highlight{{border-color:var(--primary);box-shadow:0 0 0 2px var(--primary),var(--shadow);transform:translateY(-8px)}}
.plan .amount{{font-family:var(--font-head);font-size:2.8rem;font-weight:800}}
.plan .amount small{{font-size:1rem;color:var(--muted);font-weight:500}}
.plan ul{{list-style:none;display:grid;gap:.6rem;margin:.6rem 0 1.2rem}}
.plan li::before{{content:"✓ ";color:var(--primary);font-weight:800}}
.plan .btn{{margin-top:auto}}
.ribbon{{position:absolute;top:16px;right:16px}}
/* faq */
.faq{{max-width:820px;margin:0 auto;display:grid;gap:.9rem}}
.faq-item{{border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--surface);overflow:hidden}}
.faq-q{{width:100%;text-align:left;padding:1.2rem 1.4rem;background:none;border:none;cursor:pointer;font-weight:600;font-size:1.02rem;display:flex;justify-content:space-between;gap:1rem}}
.faq-q::after{{content:"+";font-size:1.4rem;line-height:1;transition:transform .25s;color:var(--primary)}}
.faq-item.open .faq-q::after{{transform:rotate(45deg)}}
.faq-a{{max-height:0;overflow:hidden;transition:max-height .35s ease;color:var(--muted);padding:0 1.4rem}}
.faq-item.open .faq-a{{max-height:260px;padding-bottom:1.2rem}}
/* timeline */
.timeline{{display:grid;gap:1.2rem;max-width:760px}}
.tl-item{{display:grid;grid-template-columns:150px 1fr;gap:1.5rem;padding:1.4rem 1.6rem;border-left:3px solid var(--primary);background:var(--surface);border-radius:0 var(--radius-sm) var(--radius-sm) 0}}
.tl-item span{{color:var(--muted);font-weight:600}}
.skills{{display:flex;flex-wrap:wrap;gap:.6rem;margin-top:1.4rem}}
.skills span{{padding:.5rem 1rem;border-radius:999px;background:var(--surface);border:1px solid var(--border);font-weight:600;font-size:.9rem}}
/* cta band */
.cta-band{{border-radius:calc(var(--radius) * 1.5);padding:4rem;background:linear-gradient(135deg,var(--primary),color-mix(in srgb,var(--accent) 70%,var(--primary)));color:var(--primary-text);display:flex;align-items:center;justify-content:space-between;gap:2rem;flex-wrap:wrap}}
.cta-band h2{{font-size:clamp(1.8rem,3.4vw,2.6rem)}}
.cta-band .btn{{background:var(--primary-text);color:var(--primary)}}
.inline-form{{display:flex;gap:.6rem;flex-wrap:wrap;max-width:520px}}
.inline-form input{{flex:1;min-width:220px;padding:.9rem 1.2rem;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--text);outline:none}}
.hero-centered .inline-form{{margin:2rem auto 0;justify-content:center}}
/* info */
.info-list{{list-style:none;display:grid;gap:1.1rem;margin-top:1.4rem}}
.info-list li{{display:flex;gap:1rem;align-items:flex-start}}
.info-list .icon-tile{{width:44px;height:44px;font-size:1.15rem;margin:0;flex:none}}
.map-card{{border-radius:var(--radius);overflow:hidden;position:relative;min-height:320px;background:linear-gradient(135deg,var(--surface-2),var(--surface));border:1px solid var(--border);display:grid;place-items:center;text-align:center;padding:2rem}}
.map-card::before{{content:"";position:absolute;inset:0;background-image:linear-gradient(var(--border) 1px,transparent 1px),linear-gradient(90deg,var(--border) 1px,transparent 1px);background-size:40px 40px;opacity:.6}}
.map-card > *{{position:relative}}
.map-pin{{font-size:2.6rem;animation:bob 2s ease-in-out infinite}}
@keyframes bob{{50%{{transform:translateY(-8px)}}}}
/* drawer & modal */
.overlay{{position:fixed;inset:0;background:rgba(0,0,0,.5);backdrop-filter:blur(3px);opacity:0;pointer-events:none;transition:opacity .3s;z-index:80}}
.overlay.show{{opacity:1;pointer-events:auto}}
.drawer{{position:fixed;top:0;right:0;height:100%;width:min(430px,100vw);background:var(--surface);z-index:90;transform:translateX(105%);transition:transform .35s cubic-bezier(.2,.8,.2,1);display:flex;flex-direction:column;box-shadow:-20px 0 60px rgba(0,0,0,.25)}}
.drawer.open{{transform:none}}
.drawer-head,.drawer-foot{{padding:1.3rem 1.5rem;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center}}
.drawer-foot{{border-top:1px solid var(--border);border-bottom:none;flex-direction:column;align-items:stretch;gap:.7rem}}
.drawer-body{{flex:1;overflow:auto;padding:1rem 1.5rem}}
.cart-line{{display:grid;grid-template-columns:64px 1fr auto;gap:.9rem;align-items:center;padding:.9rem 0;border-bottom:1px solid var(--border)}}
.cart-line img{{width:64px;height:64px;object-fit:cover;border-radius:var(--radius-sm)}}
.qty{{display:inline-flex;align-items:center;border:1px solid var(--border);border-radius:999px;margin-top:.35rem}}
.qty button{{width:30px;height:30px;border:none;background:none;cursor:pointer;font-weight:700}}
.qty span{{min-width:22px;text-align:center;font-weight:600}}
.row{{display:flex;justify-content:space-between}}
.row.total{{font-weight:800;font-size:1.15rem}}
.muted{{color:var(--muted)}}
.modal{{position:fixed;inset:0;display:grid;place-items:center;z-index:95;padding:1rem;opacity:0;pointer-events:none;transition:opacity .25s}}
.modal.open{{opacity:1;pointer-events:auto}}
.modal-box{{background:var(--surface);border-radius:calc(var(--radius) * 1.2);width:min(860px,100%);max-height:92vh;overflow:auto;position:relative;box-shadow:0 30px 80px rgba(0,0,0,.4);transform:translateY(16px);transition:transform .25s}}
.modal.open .modal-box{{transform:none}}
.modal-box.narrow{{width:min(520px,100%);padding:2rem}}
.modal-close{{position:absolute;top:14px;right:14px;z-index:2}}
.qv{{display:grid;grid-template-columns:1fr 1fr}}
.qv img{{width:100%;height:100%;min-height:360px;object-fit:cover}}
.qv-body{{padding:2.2rem;display:flex;flex-direction:column;gap:1rem}}
.fab{{position:fixed;right:22px;bottom:22px;z-index:60;box-shadow:var(--shadow)}}
.toast{{position:fixed;left:50%;bottom:28px;transform:translate(-50%,30px);background:var(--text);color:var(--bg);padding:.85rem 1.3rem;border-radius:999px;font-weight:600;opacity:0;transition:all .3s;z-index:120;box-shadow:var(--shadow);max-width:92vw}}
.toast.show{{opacity:1;transform:translate(-50%,0)}}
.promo{{display:grid;grid-template-columns:1.1fr .9fr;border-radius:calc(var(--radius) * 1.4);overflow:hidden;background:var(--surface);border:1px solid var(--border)}}
.promo-body{{padding:3.2rem;display:flex;flex-direction:column;gap:1rem;justify-content:center}}
.promo img{{width:100%;height:100%;object-fit:cover;min-height:320px}}
.countdown{{display:flex;gap:.8rem}}
.countdown div{{background:var(--surface-2);border-radius:var(--radius-sm);padding:.7rem .9rem;text-align:center;min-width:70px}}
.countdown strong{{display:block;font-size:1.6rem;font-family:var(--font-head)}}
.countdown small{{color:var(--muted);font-size:.75rem;text-transform:uppercase;letter-spacing:.08em}}
.trust{{display:grid;grid-template-columns:repeat(4,1fr);gap:1rem;margin-top:2.6rem}}
.trust div{{display:flex;gap:.7rem;align-items:center;font-size:.92rem;font-weight:600}}
.trust b{{font-size:1.3rem}}
.cat-tile{{position:relative;border-radius:var(--radius);overflow:hidden;aspect-ratio:4/5;cursor:pointer;border:none;padding:0;text-align:left;color:#fff}}
.cat-tile img{{width:100%;height:100%;object-fit:cover;transition:transform .6s}}
.cat-tile:hover img{{transform:scale(1.07)}}
.cat-tile span{{position:absolute;inset:auto 0 0;padding:1.4rem;background:linear-gradient(transparent,rgba(0,0,0,.75));font-family:var(--font-head);font-size:1.35rem;font-weight:700}}
.cat-tile small{{display:block;font-family:var(--font-body);font-size:.85rem;font-weight:500;opacity:.85}}
/* footer */
.site-footer{{padding:72px 0 32px;border-top:1px solid var(--border);background:var(--surface)}}
.footer-grid{{display:grid;grid-template-columns:1.6fr 1fr 1fr 1fr;gap:2.5rem}}
.site-footer h4{{font-family:var(--font-body);font-size:.85rem;text-transform:uppercase;letter-spacing:.12em;margin-bottom:1rem;color:var(--muted)}}
.site-footer ul{{list-style:none;display:grid;gap:.6rem}}
.site-footer a:hover{{color:var(--primary)}}
.footer-bottom{{margin-top:3rem;padding-top:1.5rem;border-top:1px solid var(--border);display:flex;justify-content:space-between;flex-wrap:wrap;gap:1rem;color:var(--muted);font-size:.9rem}}
/* reveal */
.reveal{{opacity:0;transform:translateY(26px);transition:opacity .8s ease,transform .8s ease}}
.reveal.in{{opacity:1;transform:none}}
.nf-image-placeholder,.img-fallback{{background:linear-gradient(135deg,color-mix(in srgb,var(--primary) 35%,var(--surface-2)),color-mix(in srgb,var(--accent) 35%,var(--surface-2)))!important;min-height:120px}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}.reveal{{opacity:1;transform:none}}}}
/* responsive */
@media (max-width:1024px){{
  .grid-4{{grid-template-columns:repeat(2,1fr)}}
  .grid-3{{grid-template-columns:repeat(2,1fr)}}
  .footer-grid{{grid-template-columns:1fr 1fr}}
  .gallery{{grid-template-columns:repeat(2,1fr)}}
  .trust{{grid-template-columns:repeat(2,1fr)}}
}}
@media (max-width:820px){{
  section{{padding:72px 0}}
  .menu-toggle{{display:grid}}
  .nav-links{{position:fixed;top:var(--header-h);left:0;right:0;flex-direction:column;gap:0;background:var(--surface);color:var(--text);border-bottom:1px solid var(--border);padding:.5rem 1.2rem 1rem;transform:translateY(-130%);transition:transform .3s;box-shadow:var(--shadow)}}
  .nav-links.open{{transform:none}}
  .nav-links a{{display:block;padding:.9rem 0;border-bottom:1px solid var(--border)}}
  .nav-actions .btn{{display:none}}
  .hero-split .hero-grid,.split,.promo,.qv{{grid-template-columns:1fr}}
  .hero-visual{{order:-1}}
  .float-card.one{{left:10px}}
  .float-card.two{{right:10px}}
  .stats{{grid-template-columns:repeat(2,1fr)}}
  .form-grid{{grid-template-columns:1fr}}
  .tl-item{{grid-template-columns:1fr;gap:.3rem}}
  .cta-band{{padding:2.4rem}}
  .qv img{{min-height:240px}}
}}
@media (max-width:560px){{
  .grid-2,.grid-3,.grid-4,.footer-grid{{grid-template-columns:1fr}}
  .gallery{{grid-template-columns:1fr 1fr;grid-auto-rows:160px}}
  .hero h1{{font-size:2.4rem}}
  .toolbar{{flex-direction:column;align-items:stretch}}
  .search{{flex:1 1 auto;min-width:0}}
}}
"""


# ---------------------------------------------------------------- shared pieces

def _nav(p: dict, links: List[tuple], cta: tuple, cart: bool) -> str:
    items = "".join(f'<li><a href="#{E(i)}">{E(t)}</a></li>' for i, t in links)
    icon = p.get("logo_icon") or p["brand"][:1].upper()
    cart_btn = ('<button class="icon-btn" id="cartBtn" type="button" aria-label="Open cart">🛒'
                '<span class="badge-count" id="cartCount">0</span></button>') if cart else ""
    return f"""<header class="site-header" id="siteHeader">
  <nav class="nav container" aria-label="Main">
    <a href="#home" class="logo"><span class="logo-mark">{E(icon)}</span>{E(p['brand'])}</a>
    <ul class="nav-links" id="navLinks">{items}</ul>
    <div class="nav-actions">
      {cart_btn}
      <a href="#{E(cta[0])}" class="btn btn-primary btn-sm">{E(cta[1])}</a>
      <button class="icon-btn menu-toggle" id="menuToggle" type="button" aria-label="Open menu" aria-expanded="false">☰</button>
    </div>
  </nav>
</header>"""


def _testimonials(p: dict, title: str = "Loved by our community") -> str:
    tests = p.get("testimonials") or []
    if not tests:
        return ""
    cards = ""
    for t in tests:
        stars = "★" * int(t.get("rating") or 5)
        avatar = _img(t.get("avatar"), 120) if t.get("avatar") else ""
        cards += f"""<figure class="card quote reveal">
        <div class="stars" aria-label="{E(t.get('rating') or 5)} out of 5">{stars}</div>
        <blockquote>“{E(t['quote'])}”</blockquote>
        <figcaption class="person">{avatar}<div><strong>{E(t.get('name'))}</strong><small>{E(t.get('role', ''))}</small></div></figcaption>
      </figure>"""
    return f"""<section id="reviews">
  <div class="container">
    <div class="section-head reveal"><span class="eyebrow">Reviews</span><h2>{E(title)}</h2></div>
    <div class="grid grid-3">{cards}</div>
  </div>
</section>"""


def _faq(p: dict) -> str:
    faq = p.get("faq") or []
    if not faq:
        return ""
    items = "".join(
        f'<div class="faq-item"><button class="faq-q" type="button" aria-expanded="false">{E(f.get("q"))}</button>'
        f'<div class="faq-a"><p>{E(f.get("a"))}</p></div></div>' for f in faq if isinstance(f, dict))
    return f"""<section id="faq">
  <div class="container">
    <div class="section-head reveal"><span class="eyebrow">FAQ</span><h2>Questions, answered</h2></div>
    <div class="faq reveal">{items}</div>
  </div>
</section>"""


def _stats(p: dict) -> str:
    return "".join(f'<div class="stat"><strong>{E(s.get("value"))}</strong><span>{E(s.get("label"))}</span></div>'
                   for s in (p.get("stats") or [])[:4] if isinstance(s, dict))


def _contact_info(p: dict) -> str:
    c = p.get("contact") or {}
    hours = "<br>".join(E(h) for h in (c.get("hours") or []))
    return f"""<ul class="info-list">
      <li><span class="icon-tile">📍</span><div><strong>Address</strong><br><span class="muted">{E(c.get('address'))}</span></div></li>
      <li><span class="icon-tile">📞</span><div><strong>Phone</strong><br><a class="muted" href="tel:{E(str(c.get('phone', '')).replace(' ', ''))}">{E(c.get('phone'))}</a></div></li>
      <li><span class="icon-tile">✉️</span><div><strong>Email</strong><br><a class="muted" href="mailto:{E(c.get('email'))}">{E(c.get('email'))}</a></div></li>
      {f'<li><span class="icon-tile">🕒</span><div><strong>Hours</strong><br><span class="muted">{hours}</span></div></li>' if hours else ''}
    </ul>"""


def _contact_form(button: str = "Send message", subject: str = "") -> str:
    return f"""<form class="form-card nf-form" data-endpoint="/api/contact" data-success="Thanks! We'll get back to you within a day." novalidate>
      <div class="form-grid">
        <div class="field"><label for="cName">Name</label><input id="cName" name="name" required placeholder="Your name" autocomplete="name"></div>
        <div class="field"><label for="cEmail">Email</label><input id="cEmail" name="email" type="email" required placeholder="you@example.com" autocomplete="email"></div>
        <div class="field full"><label for="cMsg">Message</label><textarea id="cMsg" name="message" required placeholder="How can we help?">{E(subject)}</textarea></div>
      </div>
      <button class="btn btn-primary btn-block" type="submit" style="margin-top:1.2rem">{E(button)}</button>
      <p class="form-status" role="status" aria-live="polite"></p>
    </form>"""


def _footer(p: dict, links: List[tuple]) -> str:
    c = p.get("contact") or {}
    quick = "".join(f'<li><a href="#{E(i)}">{E(t)}</a></li>' for i, t in links)
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div><a href="#home" class="logo"><span class="logo-mark">{E(p['brand'][:1].upper())}</span>{E(p['brand'])}</a>
        <p class="muted" style="margin-top:1rem;max-width:320px">{E(p.get('tagline') or '')}</p></div>
      <div><h4>Explore</h4><ul>{quick}</ul></div>
      <div><h4>Contact</h4><ul><li class="muted">{E(c.get('address'))}</li><li><a href="mailto:{E(c.get('email'))}">{E(c.get('email'))}</a></li><li>{E(c.get('phone'))}</li></ul></div>
      <div><h4>Follow</h4><ul><li><a href="#home">Instagram</a></li><li><a href="#home">Facebook</a></li><li><a href="#home">LinkedIn</a></li></ul></div>
    </div>
    <div class="footer-bottom"><span>© <span id="year">2026</span> {E(p['brand'])}. All rights reserved.</span><span>Built with NovaForge</span></div>
  </div>
</footer>
<div class="toast" id="toast" role="status" aria-live="polite"></div>"""


def _tokens(p: dict) -> dict:
    return p.get("design_tokens") or ds.get(p.get("vibe"))


def _hero(p: dict, primary: tuple, secondary: tuple, meta: List[str]) -> str:
    v = _tokens(p)
    h = p.get("hero") or {}
    title = h.get("title") or p.get("tagline") or p["brand"]
    sub = h.get("subtitle") or p.get("description", "")[:220]
    eyebrow = h.get("eyebrow") or (p.get("location") or p.get("tagline") or "")
    meta_html = "".join(f"<span>{E(m)}</span>" for m in meta if m)
    ctas = (f'<a href="#{E(primary[0])}" class="btn btn-primary">{E(h.get("cta") or primary[1])}</a>'
            f'<a href="#{E(secondary[0])}" class="btn btn-ghost">{E(secondary[1])}</a>')
    style = v["hero"]
    if style == "fullbleed":
        return f"""<section class="hero hero-fullbleed" id="home">
  <div class="hero-bg">{_img(h.get('image'), 1800, eager=True)}</div>
  <div class="container"><div style="max-width:680px">
    <span class="eyebrow">{E(eyebrow)}</span>
    <h1>{E(title)}</h1>
    <p class="lead">{E(sub)}</p>
    <div class="hero-ctas">{ctas}</div>
    <div class="hero-meta">{meta_html}</div>
  </div></div>
</section>"""
    if style == "centered":
        return f"""<section class="hero hero-centered" id="home">
  <div class="container"><div class="hero-inner">
    <span class="pill">✨ {E(eyebrow or 'New')}</span>
    <h1>{E(title)}</h1>
    <p class="lead">{E(sub)}</p>
    <div class="hero-ctas">{ctas}</div>
    <div class="hero-meta" style="justify-content:center">{meta_html}</div>
  </div>
  <div class="browser reveal"><div class="browser-bar"><i></i><i></i><i></i></div>{_img(h.get('image'), 1600, eager=True)}</div>
  </div>
</section>"""
    stat = (p.get("stats") or [{}])[0]
    stat2 = (p.get("stats") or [{}, {}])[1] if len(p.get("stats") or []) > 1 else {}
    return f"""<section class="hero hero-split" id="home">
  <div class="container hero-grid">
    <div>
      <span class="eyebrow">{E(eyebrow)}</span>
      <h1>{E(title)}</h1>
      <p class="lead">{E(sub)}</p>
      <div class="hero-ctas">{ctas}</div>
      <div class="hero-meta">{meta_html}</div>
    </div>
    <div class="hero-visual">
      {_img(h.get('image'), 1100, eager=True)}
      <div class="float-card one"><span class="icon-tile" style="margin:0">⭐</span><div><strong>{E(stat.get('value', '4.9★'))}</strong><span class="muted">{E(stat.get('label', 'Rating'))}</span></div></div>
      <div class="float-card two"><div><strong>{E(stat2.get('value', '24/7'))}</strong><span class="muted">{E(stat2.get('label', 'Support'))}</span></div></div>
    </div>
  </div>
</section>"""


def _about(p: dict, eyebrow: str, default_title: str) -> str:
    a = p.get("about") or {}
    highlights = a.get("highlights") or []
    hl = "".join(f"<li>{E(x)}</li>" for x in highlights[:4])
    text = a.get("text") or p.get("description", "")
    return f"""<section id="about" class="alt-bg">
  <div class="container split">
    <div class="split-media reveal">{_img(a.get('image'), 1100)}</div>
    <div class="reveal">
      <span class="eyebrow">{E(eyebrow)}</span>
      <h2 style="font-size:clamp(2rem,4vw,2.8rem);margin-bottom:1rem">{E(a.get('title') or default_title)}</h2>
      <p class="lead">{E(text)}</p>
      {f'<ul class="checklist">{hl}</ul>' if hl else ''}
      <div class="stats">{_stats(p)}</div>
    </div>
  </div>
</section>"""


def _booking_form(p: dict, kind: str, options: List[str], title: str, with_guests: bool) -> str:
    opts = "".join(f"<option>{E(o)}</option>" for o in options) or "<option>General</option>"
    guests = ('<div class="field"><label for="bGuests">Guests</label><select id="bGuests" name="guests">'
              + "".join(f"<option>{n}</option>" for n in range(1, 11)) + "</select></div>") if with_guests else ""
    label = "What would you like to book?" if kind != "reservation" else "Reservation type"
    return f"""<form class="form-card nf-form" id="bookingForm" data-endpoint="/api/orders" data-kind="{E(kind)}" data-success="You're booked! A confirmation is on its way to your inbox." novalidate>
      <h3 style="margin-bottom:1.2rem;font-size:1.5rem">{E(title)}</h3>
      <div class="form-grid">
        <div class="field full"><label for="bService">{label}</label><select id="bService" name="service">{opts}</select></div>
        <div class="field"><label for="bDate">Date</label><input id="bDate" name="date" type="date" required></div>
        <div class="field"><label for="bTime">Time</label><input id="bTime" name="time" type="time" required value="19:00"></div>
        {guests}
        <div class="field"><label for="bName">Name</label><input id="bName" name="name" required autocomplete="name" placeholder="Full name"></div>
        <div class="field"><label for="bEmail">Email</label><input id="bEmail" name="email" type="email" required autocomplete="email" placeholder="you@example.com"></div>
        <div class="field"><label for="bPhone">Phone</label><input id="bPhone" name="phone" type="tel" autocomplete="tel" placeholder="Phone number"></div>
        <div class="field full"><label for="bNotes">Notes</label><textarea id="bNotes" name="notes" placeholder="Anything we should know?"></textarea></div>
      </div>
      <button class="btn btn-primary btn-block" type="submit" style="margin-top:1.2rem">Confirm booking</button>
      <p class="form-status" role="status" aria-live="polite"></p>
    </form>"""


def _cart_ui(p: dict, noun: str, checkout_title: str, with_address: bool) -> str:
    address = ('<div class="field full"><label for="coAddr">Delivery address</label>'
               '<textarea id="coAddr" name="address" required placeholder="House, street, area, city, PIN"></textarea></div>'
               '<div class="field full"><label for="coPay">Payment</label><select id="coPay" name="notes">'
               '<option>Cash on delivery</option><option>UPI on delivery</option><option>Card on delivery</option></select></div>'
               ) if with_address else (
               '<div class="field"><label for="coWhen">Pickup time</label><input id="coWhen" name="time" type="time" value="18:30"></div>'
               '<div class="field full"><label for="coNotes">Notes</label><textarea id="coNotes" name="notes" placeholder="Extra hot, oat milk..."></textarea></div>')
    return f"""<div class="overlay" id="overlay"></div>
<aside class="drawer" id="cartDrawer" aria-label="Cart" aria-hidden="true">
  <div class="drawer-head"><h3>Your {E(noun)}</h3><button class="icon-btn" type="button" data-close-drawer aria-label="Close cart">✕</button></div>
  <div class="drawer-body" id="cartLines"><p class="muted" style="padding:2rem 0;text-align:center">Your {E(noun)} is empty.</p></div>
  <div class="drawer-foot">
    <div class="row"><span class="muted">Subtotal</span><span id="cartSubtotal">{money(0, p['currency']).replace('Free', p['currency'] + '0')}</span></div>
    <div class="row"><span class="muted">{'Delivery' if with_address else 'Taxes & fees'}</span><span id="cartShipping">—</span></div>
    <div class="row total"><span>Total</span><span id="cartTotal">{E(p['currency'])}0</span></div>
    <button class="btn btn-primary btn-block" type="button" id="checkoutBtn" disabled>Checkout</button>
  </div>
</aside>
<div class="modal" id="checkoutModal" role="dialog" aria-modal="true" aria-labelledby="coTitle">
  <div class="modal-box narrow">
    <button class="icon-btn modal-close" type="button" data-close-modal aria-label="Close">✕</button>
    <form class="nf-form" id="checkoutForm" data-endpoint="/api/orders" data-kind="order" data-cart="1" data-success="Order placed! We've emailed your receipt." novalidate>
      <h3 id="coTitle" style="font-size:1.6rem;margin-bottom:.3rem">{E(checkout_title)}</h3>
      <p class="muted" style="margin-bottom:1.2rem">Total due: <strong id="coTotal">{E(p['currency'])}0</strong></p>
      <div class="form-grid">
        <div class="field"><label for="coName">Name</label><input id="coName" name="name" required autocomplete="name"></div>
        <div class="field"><label for="coPhone">Phone</label><input id="coPhone" name="phone" type="tel" required autocomplete="tel"></div>
        <div class="field full"><label for="coEmail">Email</label><input id="coEmail" name="email" type="email" required autocomplete="email"></div>
        {address}
      </div>
      <button class="btn btn-primary btn-block" type="submit" style="margin-top:1.2rem">Place order</button>
      <p class="form-status" role="status" aria-live="polite"></p>
    </form>
  </div>
</div>"""


# ---------------------------------------------------------------- type layouts

def _restaurant(p: dict) -> str:
    cur = p["currency"]
    links = [("menu", "Menu"), ("about", "Our Story"), ("reviews", "Reviews"), ("visit", "Visit")]
    booking = p.get("booking") or {}
    head = _nav(p, links, ("reserve", "Reserve"), cart=True)
    rating = (p.get("stats") or [{}, {}])[1].get("value", "4.9★") if len(p.get("stats") or []) > 1 else "4.9★"
    hours = ((p.get("contact") or {}).get("hours") or [""])[0]
    hero = _hero(p, ("menu", "Explore the menu"), ("reserve", "Reserve a table"),
                 [f"⭐ {rating} rated", f"🕒 {hours}", f"📍 {p.get('location') or (p.get('contact') or {}).get('address', '')}"])
    chips = '<button class="chip active" data-filter="all" type="button">All</button>' + "".join(
        f'<button class="chip" data-filter="{E(c)}" type="button">{E(c)}</button>' for c in p["categories"])
    cards = ""
    for i, it in enumerate(p["items"]):
        badge = f'<span class="tag">{E(it["badge"])}</span>' if it.get("badge") else ""
        cards += f"""<article class="card product reveal" data-id="m{i}" data-name="{E(it['name'])}" data-price="{it['price']}" data-category="{E(it['category'])}" data-img="{E(it['image']['url'])}">
        <div class="card-media">{_img(it['image'], 700)}{badge}</div>
        <div class="card-body"><span class="muted" style="font-size:.8rem;font-weight:600;text-transform:uppercase;letter-spacing:.08em">{E(it['category'])}</span>
          <h3>{E(it['name'])}</h3><p>{E(it.get('description', ''))}</p>
          <div class="card-foot"><span class="price">{money(it['price'], cur)}</span><button class="btn btn-primary btn-sm add-to-cart" type="button">+ Add</button></div>
        </div></article>"""
    gallery = ""
    if p.get("gallery"):
        figs = "".join(f"<figure>{_img(g, 900)}</figure>" for g in p["gallery"][:6])
        gallery = f"""<section id="gallery" style="padding-top:0"><div class="container"><div class="section-head reveal"><span class="eyebrow">Inside {E(p['brand'])}</span><h2>A peek behind the counter</h2></div><div class="gallery reveal">{figs}</div></div></section>"""
    options = booking.get("options") or ["Table reservation"]
    return f"""{head}
<main>
{hero}
<section id="menu">
  <div class="container">
    <div class="section-head reveal"><span class="eyebrow">The menu</span><h2>Made fresh, served with love</h2><p>Filter by category, search for a favourite and add it to your order for pickup.</p></div>
    <div class="toolbar"><div class="chips" role="tablist" aria-label="Menu categories">{chips}</div>
      <label class="search"><span class="sr-only" style="position:absolute;left:-9999px">Search the menu</span><input type="search" id="searchInput" placeholder="Search the menu..."></label></div>
    <div class="grid grid-3" id="productGrid">{cards}</div>
    <p class="empty-state" id="emptyState">Nothing matches that search - try another word.</p>
  </div>
</section>
{_about(p, 'Our story', 'From the farm to your cup')}
{gallery}
{_testimonials(p, 'What our guests say')}
<section id="reserve" class="alt-bg">
  <div class="container split">
    <div class="reveal"><span class="eyebrow">Reservations</span><h2 style="font-size:clamp(2rem,4vw,2.8rem);margin-bottom:1rem">{E(booking.get('title') or 'Reserve a table')}</h2>
      <p class="lead">Book a table in seconds{', or save your spot at our ' + E(options[1]) if len(options) > 1 else ''}. We'll confirm by email.</p>
      {_contact_info(p)}</div>
    <div class="reveal">{_booking_form(p, booking.get('kind') or 'reservation', options, 'Book your visit', True)}</div>
  </div>
</section>
<section id="visit">
  <div class="container split">
    <div class="map-card reveal"><div><div class="map-pin">📍</div><h3 style="margin:.6rem 0">{E(p['brand'])}</h3><p class="muted">{E((p.get('contact') or {}).get('address'))}</p></div></div>
    <div class="reveal"><span class="eyebrow">Say hello</span><h2 style="font-size:clamp(1.8rem,3.5vw,2.5rem);margin-bottom:1.2rem">Questions or private events?</h2>{_contact_form()}</div>
  </div>
</section>
</main>
{_footer(p, links)}
<button class="btn btn-primary fab" id="cartFab" type="button">🧾 Your order · <span id="cartFabCount">0</span></button>
{_cart_ui(p, 'order', 'Confirm your pickup order', False)}"""


def _ecommerce(p: dict) -> str:
    cur = p["currency"]
    links = [("shop", "Shop"), ("categories", "Categories"), ("reviews", "Reviews"), ("contact", "Contact")]
    head = _nav(p, links, ("shop", "Shop now"), cart=True)
    hero = _hero(p, ("shop", "Shop the collection"), ("categories", "Browse categories"),
                 ["🚚 Free shipping over " + money(100 * (80 if cur == "₹" else 1) if cur != "₹" else 999, cur),
                  "↩️ 30-day returns", "🔒 Secure checkout"])
    tiles = ""
    for c in p["categories"][:4]:
        first = next((i for i in p["items"] if i["category"] == c), None)
        count = sum(1 for i in p["items"] if i["category"] == c)
        if first:
            tiles += (f'<button class="cat-tile reveal" type="button" data-goto-filter="{E(c)}">{_img(first["image"], 700)}'
                      f'<span>{E(c)}<small>{count} products</small></span></button>')
    chips = '<button class="chip active" data-filter="all" type="button">All</button>' + "".join(
        f'<button class="chip" data-filter="{E(c)}" type="button">{E(c)}</button>' for c in p["categories"])
    cards = ""
    for i, it in enumerate(p["items"]):
        badge = f'<span class="tag">{E(it["badge"])}</span>' if it.get("badge") else ""
        rating = 4 + ((i * 7) % 10) / 10
        compare = it["price"] * 1.25
        old = f"<del>{money(compare, cur)}</del>" if i % 3 == 0 else ""
        cards += f"""<article class="card product reveal" data-id="p{i}" data-name="{E(it['name'])}" data-price="{it['price']}" data-category="{E(it['category'])}" data-rating="{rating:.1f}" data-img="{E(it['image']['url'])}" data-desc="{E(it.get('description', ''))}">
        <div class="card-media">{_img(it['image'], 700)}{badge}<button class="wish" type="button" aria-label="Add to wishlist">♡</button></div>
        <div class="card-body"><span class="muted" style="font-size:.8rem">{E(it['category'])}</span>
          <h3><a href="#shop" class="quick-view">{E(it['name'])}</a></h3>
          <div class="stars">{'★' * int(round(rating))}{'☆' * (5 - int(round(rating)))} <span class="muted">({rating:.1f})</span></div>
          <div class="card-foot"><span class="price">{money(it['price'], cur)}{old}</span><button class="btn btn-primary btn-sm add-to-cart" type="button">Add to cart</button></div>
        </div></article>"""
    deal_item = p["items"][0] if p["items"] else None
    deal = ""
    if deal_item:
        deal = f"""<section id="deal" style="padding-top:0"><div class="container"><div class="promo reveal">
      <div class="promo-body"><span class="eyebrow">Deal of the day</span><h2 style="font-size:clamp(1.8rem,3.5vw,2.6rem)">{E(deal_item['name'])} — 20% off today</h2>
        <p class="lead">{E(deal_item.get('description', ''))}</p>
        <div class="countdown" id="countdown"><div><strong id="cdH">00</strong><small>Hours</small></div><div><strong id="cdM">00</strong><small>Min</small></div><div><strong id="cdS">00</strong><small>Sec</small></div></div>
        <div><button class="btn btn-primary" type="button" data-add-id="p0">Grab the deal</button></div></div>
      {_img(deal_item['image'], 1000)}</div></div></section>"""
    return f"""{head}
<main>
{hero}
<section id="categories">
  <div class="container">
    <div class="section-head reveal"><span class="eyebrow">Categories</span><h2>Shop by category</h2></div>
    <div class="grid grid-4">{tiles}</div>
  </div>
</section>
<section id="shop" class="alt-bg">
  <div class="container">
    <div class="section-head reveal"><span class="eyebrow">The collection</span><h2>Bestsellers &amp; new arrivals</h2><p>Filter, sort, save favourites and check out in under a minute.</p></div>
    <div class="toolbar"><div class="chips">{chips}</div>
      <div class="chips"><label class="search"><input type="search" id="searchInput" placeholder="Search products..." aria-label="Search products"></label>
      <select class="select" id="sortSelect" aria-label="Sort products"><option value="featured">Featured</option><option value="low">Price: low to high</option><option value="high">Price: high to low</option><option value="rating">Top rated</option></select></div></div>
    <div class="grid grid-3" id="productGrid">{cards}</div>
    <p class="empty-state" id="emptyState">No products match your filters.</p>
  </div>
</section>
{deal}
<section style="padding-top:0"><div class="container"><div class="trust reveal">
  <div><b>🚚</b>Fast, tracked delivery</div><div><b>↩️</b>30-day free returns</div><div><b>🔒</b>Secure payments</div><div><b>💬</b>Real human support</div>
</div></div></section>
{_testimonials(p, 'Customers love their orders')}
{_faq(p)}
<section id="contact" class="alt-bg">
  <div class="container split">
    <div class="reveal"><span class="eyebrow">Stay in the loop</span><h2 style="font-size:clamp(1.8rem,3.5vw,2.6rem);margin-bottom:1rem">Get 10% off your first order</h2>
      <p class="lead">Join the list for drops, restocks and members-only offers.</p>
      <form class="inline-form nf-form" data-endpoint="/api/contact" data-message="Newsletter signup" data-success="You're in! Check your inbox for your code." style="margin-top:1.4rem" novalidate>
        <input type="hidden" name="name" value="Newsletter subscriber"><input type="email" name="email" required placeholder="Your email" aria-label="Email address">
        <button class="btn btn-primary" type="submit">Subscribe</button><p class="form-status" role="status" aria-live="polite" style="width:100%"></p></form>
      {_contact_info(p)}</div>
    <div class="reveal">{_contact_form('Send message')}</div>
  </div>
</section>
</main>
{_footer(p, links)}
<div class="modal" id="quickView" role="dialog" aria-modal="true" aria-label="Product details"><div class="modal-box">
  <button class="icon-btn modal-close" type="button" data-close-modal aria-label="Close">✕</button>
  <div class="qv"><img id="qvImg" src="{E(p['items'][0]['image']['url']) if p['items'] else ''}" alt="">
  <div class="qv-body"><span class="muted" id="qvCat"></span><h2 id="qvName"></h2><div class="price" id="qvPrice"></div><p class="muted" id="qvDesc"></p>
    <div class="qty"><button type="button" id="qvMinus" aria-label="Decrease">−</button><span id="qvQty">1</span><button type="button" id="qvPlus" aria-label="Increase">+</button></div>
    <button class="btn btn-primary" type="button" id="qvAdd">Add to cart</button><p class="muted">🚚 Ships in 24 hours · ↩️ Free returns</p></div></div>
</div></div>
{_cart_ui(p, 'cart', 'Checkout', True)}"""


def _saas(p: dict) -> str:
    cur = p["currency"]
    links = [("features", "Features"), ("how", "How it works"), ("pricing", "Pricing"), ("faq", "FAQ")]
    head = _nav(p, links, ("pricing", "Start free"), cart=False)
    h = p.get("hero") or {}
    hero = _hero(p, ("pricing", "Start free trial"), ("features", "See features"),
                 ["✓ No credit card", "✓ 14-day trial", "✓ Cancel anytime"])
    signup = f"""<form class="inline-form nf-form" data-endpoint="/api/orders" data-kind="signup" data-success="Welcome aboard! Check your inbox to activate your account." novalidate>
      <input type="hidden" name="name" value="Early access"><input type="email" name="email" required placeholder="Work email" aria-label="Work email">
      <button class="btn btn-primary" type="submit">{E(h.get('cta') or 'Get early access')}</button><p class="form-status" role="status" aria-live="polite" style="width:100%"></p></form>"""
    hero = hero.replace('<div class="hero-meta"', signup + '<div class="hero-meta"', 1)
    logos = "".join(f"<span>{n}</span>" for n in ["Northwind", "Acme", "Globex", "Umbrella", "Initech", "Hooli"])
    feats = "".join(f"""<article class="card feature reveal"><div class="icon-tile">{E(f.get('icon', '⚡'))}</div><h3>{E(f.get('title'))}</h3><p>{E(f.get('description'))}</p></article>"""
                    for f in (p.get("features") or [])[:6] if isinstance(f, dict))
    steps = "".join(f"""<article class="card feature reveal"><div class="icon-tile" style="font-family:var(--font-head);font-weight:800">{i + 1}</div><h3>{E(s.get('title'))}</h3><p>{E(s.get('description'))}</p></article>"""
                    for i, s in enumerate((p.get("steps") or [])[:3]) if isinstance(s, dict))
    plans = ""
    for t in (p.get("pricing") or [])[:3]:
        price = float(t.get("price") or 0)
        feats_li = "".join(f"<li>{E(x)}</li>" for x in t.get("features") or [])
        hl = " highlight" if t.get("highlight") else ""
        ribbon = '<span class="pill ribbon">Most popular</span>' if t.get("highlight") else ""
        plans += f"""<article class="card plan reveal{hl}">{ribbon}<h3>{E(t.get('name'))}</h3>
        <div class="amount" data-monthly="{price}" data-currency="{E(cur)}">{money(price, cur)}<small>/{E(t.get('period') or 'month')}</small></div>
        <ul>{feats_li}</ul><button class="btn {'btn-primary' if hl else 'btn-ghost'} btn-block choose-plan" type="button" data-plan="{E(t.get('name'))}">Choose {E(t.get('name'))}</button></article>"""
    return f"""{head}
<main>
{hero}
<section style="padding:40px 0"><div class="container"><p class="muted" style="text-align:center">Trusted by fast-moving teams</p><div class="logos">{logos}</div></div></section>
<section id="features"><div class="container">
  <div class="section-head reveal"><span class="eyebrow">Features</span><h2>Everything you need, nothing you don't</h2><p>{E(p.get('tagline'))}</p></div>
  <div class="grid grid-3">{feats}</div></div></section>
<section id="how" class="alt-bg"><div class="container">
  <div class="section-head reveal"><span class="eyebrow">How it works</span><h2>Up and running in three steps</h2></div>
  <div class="grid grid-3">{steps}</div></div></section>
{_about(p, 'Why ' + p['brand'], 'Built for the way modern teams work')}
<section id="pricing"><div class="container" style="text-align:center">
  <div class="section-head reveal"><span class="eyebrow">Pricing</span><h2>Simple, transparent pricing</h2><p>Start free. Upgrade when you're ready.</p></div>
  <div class="billing-toggle" role="group" aria-label="Billing period"><button type="button" class="active" data-billing="monthly">Monthly</button><button type="button" data-billing="yearly">Yearly · save 20%</button></div>
  <div class="grid grid-3" style="text-align:left">{plans}</div></div></section>
{_testimonials(p, 'Teams ship faster with ' + p['brand'])}
{_faq(p)}
<section id="contact"><div class="container">
  <div class="cta-band reveal"><div><h2>Ready to get started?</h2><p style="opacity:.85">Talk to our team or start your free trial today.</p></div><a href="#pricing" class="btn">Start free trial</a></div>
  <div class="split" style="margin-top:4rem"><div class="reveal"><span class="eyebrow">Contact sales</span><h2 style="font-size:clamp(1.8rem,3.5vw,2.5rem)">Let's talk about your team</h2>{_contact_info(p)}</div>
  <div class="reveal">{_contact_form('Request a demo')}</div></div>
</div></section>
</main>
{_footer(p, links)}
<div class="modal" id="planModal" role="dialog" aria-modal="true" aria-labelledby="planTitle"><div class="modal-box narrow">
  <button class="icon-btn modal-close" type="button" data-close-modal aria-label="Close">✕</button>
  <form class="nf-form" data-endpoint="/api/orders" data-kind="signup" data-success="Your workspace is ready! Check your inbox to sign in." novalidate>
    <h3 id="planTitle" style="font-size:1.6rem;margin-bottom:1rem">Start your <span id="planName">free</span> plan</h3>
    <input type="hidden" name="plan" id="planInput" value="">
    <div class="form-grid"><div class="field full"><label for="sName">Full name</label><input id="sName" name="name" required autocomplete="name"></div>
    <div class="field full"><label for="sEmail">Work email</label><input id="sEmail" name="email" type="email" required autocomplete="email"></div>
    <div class="field full"><label for="sTeam">Team size</label><select id="sTeam" name="notes"><option>Just me</option><option>2-10</option><option>11-50</option><option>51+</option></select></div></div>
    <button class="btn btn-primary btn-block" type="submit" style="margin-top:1.2rem">Create account</button><p class="form-status" role="status" aria-live="polite"></p>
  </form></div></div>"""


def _business(p: dict) -> str:
    cur = p["currency"]
    listings = p.get("listings") or []
    links = [("services", "Services"), ("about", "About")] + ([("work", "Explore")] if listings else []) + \
            [("reviews", "Reviews"), ("book", "Book")]
    head = _nav(p, links, ("book", "Book now"), cart=False)
    hero = _hero(p, ("book", "Book an appointment"), ("services", "Our services"),
                 ["⭐ 4.9 from 1,200+ reviews", "📍 " + str((p.get("contact") or {}).get("address", ""))])
    svc = ""
    for s in (p.get("services") or [])[:6]:
        if not isinstance(s, dict):
            continue
        price = f'<span class="price">from {money(s["price"], cur)}</span>' if s.get("price") else '<span class="muted">Custom quote</span>'
        svc += f"""<article class="card feature reveal"><div class="icon-tile">{E(s.get('icon', '✦'))}</div><h3>{E(s.get('name'))}</h3><p>{E(s.get('description'))}</p>
        <div class="card-foot">{price}<button class="btn btn-ghost btn-sm book-service" type="button" data-service="{E(s.get('name'))}">Book</button></div></article>"""
    work = ""
    if listings:
        cards = ""
        for it in listings:
            price = f'<span class="price">{money(it["price"], cur)}</span>' if it.get("price") else ""
            cards += f"""<article class="card reveal"><div class="card-media">{_img(it.get('image'), 800)}</div>
            <div class="card-body"><h3>{E(it.get('name'))}</h3><p>{E(it.get('description'))}</p>
            <div class="card-foot">{price}<button class="btn btn-primary btn-sm book-service" type="button" data-service="{E(it.get('name'))}">Enquire</button></div></div></article>"""
        work = f"""<section id="work"><div class="container"><div class="section-head reveal"><span class="eyebrow">Explore</span><h2>Take a closer look</h2></div>
        <div class="grid grid-3">{cards}</div></div></section>"""
    pricing = ""
    if p.get("pricing"):
        plans = ""
        for t in p["pricing"][:3]:
            hl = " highlight" if t.get("highlight") else ""
            li = "".join(f"<li>{E(x)}</li>" for x in t.get("features") or [])
            plans += f"""<article class="card plan reveal{hl}"><h3>{E(t.get('name'))}</h3><div class="amount">{money(t.get('price'), cur)}<small>/{E(t.get('period') or 'month')}</small></div>
            <ul>{li}</ul><button class="btn {'btn-primary' if hl else 'btn-ghost'} btn-block book-service" type="button" data-service="{E(t.get('name'))} membership">Join {E(t.get('name'))}</button></article>"""
        pricing = f"""<section id="pricing" class="alt-bg"><div class="container"><div class="section-head reveal"><span class="eyebrow">Membership</span><h2>Plans that fit your goals</h2></div><div class="grid grid-3">{plans}</div></div></section>"""
    booking = p.get("booking") or {}
    options = booking.get("options") or [s.get("name") for s in p.get("services") or [] if isinstance(s, dict)]
    options += [it.get("name") for it in listings if it.get("name") not in options]
    return f"""{head}
<main>
{hero}
<section id="services"><div class="container">
  <div class="section-head reveal"><span class="eyebrow">Services</span><h2>How we can help</h2><p>{E(p.get('tagline'))}</p></div>
  <div class="grid grid-{'4' if len(p.get('services') or []) % 4 == 0 else '3'}">{svc}</div></div></section>
{_about(p, 'About us', 'People who care about the details')}
{work}
{pricing}
{_testimonials(p)}
<section id="book" class="alt-bg"><div class="container split">
  <div class="reveal"><span class="eyebrow">Book online</span><h2 style="font-size:clamp(2rem,4vw,2.8rem);margin-bottom:1rem">{E(booking.get('title') or 'Book an appointment')}</h2>
    <p class="lead">Pick a service and a time that works for you. We confirm every booking personally.</p>{_contact_info(p)}</div>
  <div class="reveal">{_booking_form(p, booking.get('kind') or 'booking', options, 'Request a booking', False)}</div></div></section>
{_faq(p)}
<section id="contact"><div class="container"><div class="cta-band reveal"><div><h2>Have a question first?</h2><p style="opacity:.85">Send us a message and we'll reply within a few hours.</p></div><a href="#contactForm" class="btn">Message us</a></div>
  <div style="max-width:720px;margin:3rem auto 0" id="contactForm">{_contact_form()}</div></div></section>
</main>
{_footer(p, links)}"""


def _portfolio(p: dict) -> str:
    links = [("work", "Work"), ("about", "About"), ("experience", "Experience"), ("contact", "Contact")]
    head = _nav(p, links, ("contact", "Hire me"), cart=False)
    h = dict(p.get("hero") or {})
    h.setdefault("title", f"Hi, I'm {p['brand']}. {p.get('role', '')}.")
    h.setdefault("eyebrow", "Available for new projects")
    p = dict(p, hero=h)
    hero = _hero(p, ("work", "View my work"), ("contact", "Get in touch"), ["🟢 Open to work", "🌍 Remote friendly"])
    cats = list(dict.fromkeys(pr.get("category", "Work") for pr in p.get("projects") or []))
    chips = '<button class="chip active" data-filter="all" type="button">All</button>' + "".join(
        f'<button class="chip" data-filter="{E(c)}" type="button">{E(c)}</button>' for c in cats)
    cards = ""
    for i, pr in enumerate(p.get("projects") or []):
        cards += f"""<article class="card product reveal project" data-id="w{i}" data-name="{E(pr.get('title'))}" data-category="{E(pr.get('category', 'Work'))}" data-img="{E(pr['image']['url'])}" data-desc="{E(pr.get('description', ''))}" data-price="0">
        <div class="card-media">{_img(pr['image'], 800)}<span class="tag">{E(pr.get('category', ''))}</span></div>
        <div class="card-body"><h3><a href="#work" class="quick-view">{E(pr.get('title'))}</a></h3><p>{E(pr.get('description'))}</p></div></article>"""
    skills = "".join(f"<span>{E(s)}</span>" for s in p.get("skills") or [])
    tl = "".join(f'<div class="tl-item reveal"><span>{E(e.get("period"))}</span><div><h3>{E(e.get("title"))}</h3><p class="muted">{E(e.get("org"))}</p></div></div>'
                 for e in p.get("experience") or [] if isinstance(e, dict))
    a = p.get("about") or {}
    return f"""{head}
<main>
{hero}
<section id="work"><div class="container">
  <div class="section-head reveal"><span class="eyebrow">Selected work</span><h2>Projects I'm proud of</h2></div>
  <div class="toolbar"><div class="chips">{chips}</div><label class="search"><input type="search" id="searchInput" placeholder="Search projects..." aria-label="Search projects"></label></div>
  <div class="grid grid-3" id="productGrid">{cards}</div><p class="empty-state" id="emptyState">No projects match.</p></div></section>
<section id="about" class="alt-bg"><div class="container split">
  <div class="split-media reveal">{_img(a.get('image') or p.get('avatar'), 1000)}</div>
  <div class="reveal"><span class="eyebrow">About me</span><h2 style="font-size:clamp(2rem,4vw,2.8rem);margin-bottom:1rem">{E(a.get('title') or 'Design with purpose, build with care')}</h2>
  <p class="lead">{E(a.get('text') or p.get('description', ''))}</p><div class="skills">{skills}</div><div class="stats">{_stats(p)}</div></div></div></section>
<section id="experience"><div class="container"><div class="section-head left reveal"><span class="eyebrow">Experience</span><h2>Where I've worked</h2></div><div class="timeline">{tl}</div></div></section>
{_testimonials(p, 'Kind words from clients')}
<section id="contact" class="alt-bg"><div class="container split">
  <div class="reveal"><span class="eyebrow">Contact</span><h2 style="font-size:clamp(2rem,4vw,2.8rem);margin-bottom:1rem">Let's build something great</h2><p class="lead">Tell me about your project, timeline and budget.</p>{_contact_info(p)}</div>
  <div class="reveal">{_contact_form('Send enquiry')}</div></div></section>
</main>
{_footer(p, links)}
<div class="modal" id="quickView" role="dialog" aria-modal="true" aria-label="Project details"><div class="modal-box">
  <button class="icon-btn modal-close" type="button" data-close-modal aria-label="Close">✕</button>
  <div class="qv"><img id="qvImg" src="{E((p.get('projects') or [{'image': {'url': ''}}])[0]['image']['url'])}" alt=""><div class="qv-body"><span class="muted" id="qvCat"></span><h2 id="qvName"></h2><p class="muted" id="qvDesc"></p>
  <a href="#contact" class="btn btn-primary" data-close-modal>Start a similar project</a></div></div></div></div>"""


# ---------------------------------------------------------------- JavaScript

_JS = r"""
(function () {
  'use strict';
  var CONFIG = __CONFIG__;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  // ---------- helpers
  function fmt(n) {
    n = Number(n) || 0;
    var opts = { maximumFractionDigits: n % 1 ? 2 : 0, minimumFractionDigits: n % 1 ? 2 : 0 };
    try { return CONFIG.currency + n.toLocaleString(CONFIG.currency === '₹' ? 'en-IN' : 'en-US', opts); }
    catch (e) { return CONFIG.currency + n.toFixed(n % 1 ? 2 : 0); }
  }
  var toastTimer;
  function toast(msg) {
    var t = $('#toast'); if (!t) return;
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove('show'); }, 3200);
  }
  function store(key, val) {
    try {
      if (val === undefined) return JSON.parse(localStorage.getItem(key) || 'null');
      localStorage.setItem(key, JSON.stringify(val));
    } catch (e) { return null; }
  }
  // NovaForge safe-fetch: POST to the backend; if it is unreachable keep the submission locally so nothing is lost.
  async function api(path, body) {
    try {
      var res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      var data = {};
      try { data = await res.json(); } catch (e) { data = {}; }
      if (res.ok) return data;
      if (res.status >= 400 && res.status < 500 && data && data.error) throw new Error(data.error);
      throw new Error('Server unavailable');
    } catch (err) {
      if (err && err.message && err.message !== 'Server unavailable' && !/fetch|network|load/i.test(err.message)) throw err;
      var outbox = store('nf_outbox') || [];
      outbox.push({ path: path, body: body, at: new Date().toISOString() });
      store('nf_outbox', outbox);
      return { success: true, offline: true, message: 'Saved - we will confirm as soon as we are back online.' };
    }
  }

  // ---------- header, nav, reveal
  var header = $('#siteHeader');
  function onScroll() { if (header) header.classList.toggle('scrolled', window.scrollY > 30); }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();
  var toggle = $('#menuToggle'), links = $('#navLinks');
  if (toggle && links) {
    toggle.addEventListener('click', function () {
      var open = links.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(open)); toggle.textContent = open ? '✕' : '☰';
    });
    $$('a', links).forEach(function (a) { a.addEventListener('click', function () { links.classList.remove('open'); toggle.textContent = '☰'; }); });
  }
  $$('a[href^="#"]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      var id = a.getAttribute('href');
      if (id.length < 2) { e.preventDefault(); return; }
      var target = document.querySelector(id);
      if (target) { e.preventDefault(); target.scrollIntoView({ behavior: 'smooth', block: 'start' }); }
    });
  });
  var sections = $$('main section[id]');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    $$('.reveal').forEach(function (el) { io.observe(el); });
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        $$('.nav-links a').forEach(function (a) { a.classList.toggle('active', a.getAttribute('href') === '#' + en.target.id); });
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    sections.forEach(function (s) { spy.observe(s); });
  } else {
    $$('.reveal').forEach(function (el) { el.classList.add('in'); });
  }
  // broken image -> soft gradient instead of a broken icon
  document.addEventListener('error', function (e) {
    var el = e.target;
    if (el && el.tagName === 'IMG' && !el.dataset.failed) { el.dataset.failed = '1'; el.removeAttribute('src'); el.classList.add('img-fallback'); }
  }, true);
  var year = $('#year'); if (year) year.textContent = new Date().getFullYear();
  $$('input[type="date"]').forEach(function (d) {
    var t = new Date(); var iso = new Date(t.getTime() - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    d.min = iso; if (!d.value) d.value = iso;
  });

  // ---------- modals & drawer
  var overlay = $('#overlay');
  function openModal(m) { if (!m) return; m.classList.add('open'); document.body.style.overflow = 'hidden'; }
  function closeModals() {
    $$('.modal.open').forEach(function (m) { m.classList.remove('open'); });
    var d = $('#cartDrawer'); if (d) { d.classList.remove('open'); d.setAttribute('aria-hidden', 'true'); }
    if (overlay) overlay.classList.remove('show');
    document.body.style.overflow = '';
  }
  $$('[data-close-modal]').forEach(function (b) { b.addEventListener('click', closeModals); });
  $$('[data-close-drawer]').forEach(function (b) { b.addEventListener('click', closeModals); });
  $$('.modal').forEach(function (m) { m.addEventListener('click', function (e) { if (e.target === m) closeModals(); }); });
  if (overlay) overlay.addEventListener('click', closeModals);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeModals(); });

  // ---------- filtering, search, sorting
  var grid = $('#productGrid');
  var state = { filter: 'all', q: '', sort: 'featured' };
  var cards = grid ? $$('.product', grid) : [];
  cards.forEach(function (c, i) { c.dataset.order = i; });
  function applyFilters() {
    if (!grid) return;
    var shown = 0;
    cards.forEach(function (c) {
      var text = (c.dataset.name + ' ' + (c.dataset.desc || '') + ' ' + c.textContent).toLowerCase();
      var ok = (state.filter === 'all' || c.dataset.category === state.filter) && (!state.q || text.indexOf(state.q) !== -1);
      c.style.display = ok ? '' : 'none'; if (ok) { shown++; c.classList.add('in'); }
    });
    var sorted = cards.slice().sort(function (a, b) {
      if (state.sort === 'low') return a.dataset.price - b.dataset.price;
      if (state.sort === 'high') return b.dataset.price - a.dataset.price;
      if (state.sort === 'rating') return (b.dataset.rating || 0) - (a.dataset.rating || 0);
      return a.dataset.order - b.dataset.order;
    });
    sorted.forEach(function (c) { grid.appendChild(c); });
    var empty = $('#emptyState'); if (empty) empty.classList.toggle('show', shown === 0);
  }
  function setFilter(f) {
    state.filter = f;
    $$('.chip[data-filter]').forEach(function (ch) { ch.classList.toggle('active', ch.dataset.filter === f); });
    applyFilters();
  }
  $$('.chip[data-filter]').forEach(function (ch) { ch.addEventListener('click', function () { setFilter(ch.dataset.filter); }); });
  $$('[data-goto-filter]').forEach(function (t) {
    t.addEventListener('click', function () {
      setFilter(t.dataset.gotoFilter);
      var shop = $('#shop') || $('#menu'); if (shop) shop.scrollIntoView({ behavior: 'smooth' });
    });
  });
  var search = $('#searchInput');
  if (search) search.addEventListener('input', function () { state.q = search.value.trim().toLowerCase(); applyFilters(); });
  var sort = $('#sortSelect');
  if (sort) sort.addEventListener('change', function () { state.sort = sort.value; applyFilters(); });

  // ---------- cart
  var cart = store('nf_cart_' + CONFIG.slug) || {};
  function cardById(id) { return grid ? $('.product[data-id="' + id + '"]', grid) : null; }
  function cartItems() {
    return Object.keys(cart).map(function (id) {
      var c = cardById(id); if (!c) return null;
      return { id: id, name: c.dataset.name, price: Number(c.dataset.price), img: c.dataset.img, qty: cart[id] };
    }).filter(Boolean);
  }
  function totals() {
    var sub = cartItems().reduce(function (s, it) { return s + it.price * it.qty; }, 0);
    var ship = 0;
    if (CONFIG.type === 'ecommerce') ship = sub === 0 || sub >= CONFIG.freeShipping ? 0 : CONFIG.shippingFee;
    else ship = Math.round(sub * 0.05 * 100) / 100;
    return { sub: sub, ship: ship, total: sub + ship };
  }
  function renderCart() {
    var items = cartItems(), count = items.reduce(function (s, it) { return s + it.qty; }, 0);
    ['#cartCount', '#cartFabCount'].forEach(function (s) { var el = $(s); if (el) el.textContent = count; });
    var lines = $('#cartLines'); if (!lines) return;
    if (!items.length) {
      lines.innerHTML = '<p class="muted" style="padding:2rem 0;text-align:center">Nothing here yet - add something delicious.</p>';
    } else {
      lines.innerHTML = '';
      items.forEach(function (it) {
        var row = document.createElement('div'); row.className = 'cart-line';
        var img = document.createElement('img'); img.src = it.img; img.alt = it.name;
        var mid = document.createElement('div');
        var nm = document.createElement('strong'); nm.textContent = it.name;
        var pr = document.createElement('div'); pr.className = 'muted'; pr.textContent = fmt(it.price);
        var q = document.createElement('div'); q.className = 'qty';
        q.innerHTML = '<button type="button" aria-label="Decrease">−</button><span></span><button type="button" aria-label="Increase">+</button>';
        q.querySelector('span').textContent = it.qty;
        q.children[0].addEventListener('click', function () { changeQty(it.id, -1); });
        q.children[2].addEventListener('click', function () { changeQty(it.id, 1); });
        mid.appendChild(nm); mid.appendChild(pr); mid.appendChild(q);
        var tot = document.createElement('strong'); tot.textContent = fmt(it.price * it.qty);
        row.appendChild(img); row.appendChild(mid); row.appendChild(tot); lines.appendChild(row);
      });
    }
    var t = totals();
    var set = function (s, v) { var el = $(s); if (el) el.textContent = v; };
    set('#cartSubtotal', fmt(t.sub));
    set('#cartShipping', t.ship ? fmt(t.ship) : (CONFIG.type === 'ecommerce' && t.sub ? 'Free' : '—'));
    set('#cartTotal', fmt(t.total)); set('#coTotal', fmt(t.total));
    var co = $('#checkoutBtn'); if (co) co.disabled = !items.length;
    store('nf_cart_' + CONFIG.slug, cart);
  }
  function changeQty(id, d) { cart[id] = (cart[id] || 0) + d; if (cart[id] <= 0) delete cart[id]; renderCart(); }
  function addToCart(id, qty) {
    var c = cardById(id); if (!c) return;
    cart[id] = (cart[id] || 0) + (qty || 1); renderCart();
    toast('Added ' + c.dataset.name + ' to your ' + (CONFIG.type === 'ecommerce' ? 'cart' : 'order'));
    ['#cartBtn', '#cartFab'].forEach(function (s) { var b = $(s); if (b && b.animate) b.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.15)' }, { transform: 'scale(1)' }], { duration: 300 }); });
  }
  function openCart() {
    var d = $('#cartDrawer'); if (!d) return;
    d.classList.add('open'); d.setAttribute('aria-hidden', 'false'); if (overlay) overlay.classList.add('show');
  }
  $$('.add-to-cart').forEach(function (b) { b.addEventListener('click', function () { addToCart(b.closest('.product').dataset.id, 1); }); });
  $$('[data-add-id]').forEach(function (b) { b.addEventListener('click', function () { addToCart(b.dataset.addId, 1); openCart(); }); });
  ['#cartBtn', '#cartFab'].forEach(function (s) { var b = $(s); if (b) b.addEventListener('click', openCart); });
  var checkoutBtn = $('#checkoutBtn');
  if (checkoutBtn) checkoutBtn.addEventListener('click', function () { closeModals(); renderCart(); openModal($('#checkoutModal')); });
  renderCart();

  // wishlist
  var wish = store('nf_wish_' + CONFIG.slug) || {};
  $$('.wish').forEach(function (b) {
    var id = b.closest('.product').dataset.id;
    if (wish[id]) { b.classList.add('on'); b.textContent = '♥'; }
    b.addEventListener('click', function () {
      wish[id] = !wish[id]; b.classList.toggle('on', wish[id]); b.textContent = wish[id] ? '♥' : '♡';
      store('nf_wish_' + CONFIG.slug, wish); toast(wish[id] ? 'Saved to your wishlist' : 'Removed from wishlist');
    });
  });

  // quick view
  var qv = $('#quickView'), qvQty = 1, qvId = null;
  function openQuickView(card) {
    if (!qv || !card) return;
    qvId = card.dataset.id; qvQty = 1;
    var set = function (s, v) { var el = $(s, qv); if (el) el.textContent = v; };
    var img = $('#qvImg', qv); if (img) { img.src = card.dataset.img; img.alt = card.dataset.name; }
    set('#qvName', card.dataset.name); set('#qvCat', card.dataset.category); set('#qvDesc', card.dataset.desc || '');
    set('#qvPrice', Number(card.dataset.price) ? fmt(card.dataset.price) : ''); set('#qvQty', 1);
    openModal(qv);
  }
  $$('.quick-view').forEach(function (a) { a.addEventListener('click', function (e) { e.preventDefault(); openQuickView(a.closest('.product')); }); });
  $$('.product .card-media img').forEach(function (im) { im.style.cursor = 'zoom-in'; im.addEventListener('click', function () { openQuickView(im.closest('.product')); }); });
  if (qv) {
    var m = $('#qvMinus', qv), p = $('#qvPlus', qv), add = $('#qvAdd', qv);
    if (m) m.addEventListener('click', function () { qvQty = Math.max(1, qvQty - 1); $('#qvQty', qv).textContent = qvQty; });
    if (p) p.addEventListener('click', function () { qvQty += 1; $('#qvQty', qv).textContent = qvQty; });
    if (add) add.addEventListener('click', function () { addToCart(qvId, qvQty); closeModals(); });
  }

  // countdown to midnight
  var cd = $('#countdown');
  if (cd) {
    var tick = function () {
      var now = new Date(), end = new Date(now); end.setHours(23, 59, 59, 999);
      var s = Math.max(0, Math.floor((end - now) / 1000));
      var pad = function (n) { return String(n).padStart(2, '0'); };
      $('#cdH').textContent = pad(Math.floor(s / 3600)); $('#cdM').textContent = pad(Math.floor(s % 3600 / 60)); $('#cdS').textContent = pad(s % 60);
    };
    tick(); setInterval(tick, 1000);
  }

  // FAQ accordion
  $$('.faq-item').forEach(function (item) {
    var q = $('.faq-q', item);
    if (q) q.addEventListener('click', function () {
      var open = !item.classList.contains('open');
      $$('.faq-item').forEach(function (o) { o.classList.remove('open'); var b = $('.faq-q', o); if (b) b.setAttribute('aria-expanded', 'false'); });
      item.classList.toggle('open', open); q.setAttribute('aria-expanded', String(open));
    });
  });

  // pricing toggle + plan modal
  $$('[data-billing]').forEach(function (b) {
    b.addEventListener('click', function () {
      $$('[data-billing]').forEach(function (x) { x.classList.toggle('active', x === b); });
      var yearly = b.dataset.billing === 'yearly';
      $$('.amount[data-monthly]').forEach(function (a) {
        var m = Number(a.dataset.monthly) || 0, v = yearly ? Math.round(m * 0.8 * 100) / 100 : m;
        a.innerHTML = (v ? fmt(v) : 'Free') + '<small>/month' + (yearly && v ? ', billed yearly' : '') + '</small>';
      });
    });
  });
  $$('.choose-plan').forEach(function (b) {
    b.addEventListener('click', function () {
      var name = b.dataset.plan, n = $('#planName'), inp = $('#planInput');
      if (n) n.textContent = name; if (inp) inp.value = name; openModal($('#planModal'));
    });
  });
  // "Book" buttons preselect the service in the booking form
  $$('.book-service').forEach(function (b) {
    b.addEventListener('click', function () {
      var sel = $('#bService'), name = b.dataset.service;
      if (sel) {
        var opt = $$('option', sel).filter(function (o) { return o.value === name; })[0];
        if (!opt) { opt = document.createElement('option'); opt.textContent = name; sel.appendChild(opt); }
        sel.value = name;
      }
      var target = $('#book') || $('#reserve'); if (target) target.scrollIntoView({ behavior: 'smooth' });
      toast(name + ' selected - pick a date and time');
    });
  });

  // ---------- forms (contact, booking, signup, checkout)
  $$('form.nf-form').forEach(function (form) {
    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      var status = $('.form-status', form);
      var setStatus = function (msg, ok) { if (status) { status.textContent = msg; status.className = 'form-status ' + (ok ? 'ok' : 'err'); } };
      if (!form.checkValidity()) {
        var bad = $(':invalid', form); if (bad) bad.focus();
        setStatus('Please fill in the highlighted fields.', false); return;
      }
      var body = {};
      new FormData(form).forEach(function (v, k) { body[k] = typeof v === 'string' ? v.trim() : v; });
      if (form.dataset.kind) body.kind = form.dataset.kind;
      if (form.dataset.message && !body.message) body.message = form.dataset.message;
      if (body.kind === 'reservation' && body.service && !/table/i.test(body.service)) body.kind = 'booking';
      if (form.dataset.cart) {
        var items = cartItems();
        if (!items.length) { setStatus('Your cart is empty.', false); return; }
        body.items = items.map(function (it) { return { name: it.name, price: it.price, qty: it.qty }; });
        body.total = totals().total;
      }
      var btn = $('button[type="submit"]', form), label = btn ? btn.textContent : '';
      if (btn) { btn.disabled = true; btn.textContent = 'Sending...'; }
      try {
        var res = await api(form.dataset.endpoint || '/api/contact', body);
        var msg = (res && res.message && !res.offline ? res.message + ' — ' : '') + (form.dataset.success || 'Thank you!');
        if (res && res.offline) msg = form.dataset.success || res.message;
        setStatus(msg, true); toast(msg); form.reset();
        $$('input[type="date"]', form).forEach(function (d) { d.value = d.min || ''; });
        if (form.dataset.cart) { cart = {}; renderCart(); setTimeout(closeModals, 1800); }
        if (form.closest('#planModal')) setTimeout(closeModals, 1800);
      } catch (err) {
        setStatus((err && err.message) || 'Something went wrong. Please try again.', false);
      } finally {
        if (btn) { btn.disabled = false; btn.textContent = label; }
      }
    });
  });
})();
"""


def render(plan: dict) -> str:
    p = plan
    v = _tokens(p)
    ptype = p["type"]
    body = {"restaurant": _restaurant, "ecommerce": _ecommerce, "saas": _saas,
            "business": _business, "portfolio": _portfolio}.get(ptype, _business)(p)
    on_image = v["hero"] == "fullbleed"
    cur = p["currency"]
    config = {
        "currency": cur, "type": ptype,
        "slug": "".join(ch for ch in p["brand"].lower() if ch.isalnum())[:30] or "site",
        "freeShipping": 999 if cur == "₹" else 100, "shippingFee": 79 if cur == "₹" else 7,
    }
    js = _JS.replace("__CONFIG__", json.dumps(config, ensure_ascii=False))
    title = f"{p['brand']} — {p.get('tagline') or ''}".strip(" —")
    desc = (p.get("hero") or {}).get("subtitle") or p.get("tagline") or p["brand"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="theme-color" content="{v['primary']}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{E(ds.google_fonts_href(v))}">
<style>
{_css(v, ptype)}
</style>
</head>
<body class="{'hero-on-image' if on_image else ''} type-{E(ptype)}">
{body}
<script>
{js}
</script>
</body>
</html>
"""
