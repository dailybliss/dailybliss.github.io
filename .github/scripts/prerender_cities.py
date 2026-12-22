#!/usr/bin/env python3
"""
Pre-render DailyBliss city pages: inject real Brahma Muhurta times into the
built HTML so the source contains them (instead of "Calculating..." + JS).
Run AFTER the Jekyll build, against the built city pages, e.g.:
    python3 .github/scripts/prerender_cities.py ./_site/brahma-muhurta
The client-side JS is left intact and refreshes the values for live visitors.
"""
import sys, os, re, glob, math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

RAD = math.pi/180; DEG = 180/math.pi

def julian_day(y, m, d):
    if m <= 2: y -= 1; m += 12
    A = y//100; B = 2 - A + A//4
    return math.floor(365.25*(y+4716)) + math.floor(30.6001*(m+1)) + d + B - 1524.5

def _sr_min(jd, lat, lon):
    JC = (jd-2451545)/36525
    L0 = (280.46646+JC*(36000.76983+JC*0.0003032)) % 360
    if L0 < 0: L0 += 360
    M = 357.52911+JC*(35999.05029-0.0001537*JC)
    e = 0.016708634-JC*(0.000042037+0.0000001267*JC)
    C = (math.sin(RAD*M)*(1.914602-JC*(0.004817+0.000014*JC))
         + math.sin(RAD*2*M)*(0.019993-0.000101*JC) + math.sin(RAD*3*M)*0.000289)
    lam = (L0+C)-0.00569-0.00478*math.sin(RAD*(125.04-1934.136*JC))
    obliq = 23+(26+((21.448-JC*(46.815+JC*(0.00059-JC*0.001813))))/60)/60
    oc = obliq+0.00256*math.cos(RAD*(125.04-1934.136*JC))
    decl = DEG*math.asin(math.sin(RAD*oc)*math.sin(RAD*lam))
    y = math.tan(RAD*(oc/2)); y = y*y
    eqT = 4*DEG*(y*math.sin(2*RAD*L0)-2*e*math.sin(RAD*M)+4*e*y*math.sin(RAD*M)*math.cos(2*RAD*L0)
                 -0.5*y*y*math.sin(4*RAD*L0)-1.25*e*e*math.sin(2*RAD*M))
    ha = math.cos(RAD*90.833)/(math.cos(RAD*lat)*math.cos(RAD*decl)) - math.tan(RAD*lat)*math.tan(RAD*decl)
    if ha > 1 or ha < -1: return None
    return 720 - 4*(lon+DEG*math.acos(ha)) - eqT

def sunrise_local(year, month, day, lat, lon, tz):
    """Return aware datetime of sunrise in the city's tz (month 1-indexed)."""
    jd0 = julian_day(year, month, day)
    sr = _sr_min(jd0, lat, lon)
    if sr is None: return None
    sr2 = _sr_min(jd0 + sr/1440, lat, lon)
    if sr2 is not None: sr = sr2
    inst = datetime(year, month, day, tzinfo=timezone.utc) + timedelta(minutes=sr)
    return inst.astimezone(ZoneInfo(tz))

def t12(dt):   # "06:07 AM"  (matches JS toLocaleTimeString en-US hour:2-digit)
    return dt.strftime('%I:%M %p')
def dlabel(dt):  # "Wed, Dec 23"
    return dt.strftime('%a, %b ') + str(dt.day)

ROW = ('<tr style="border-bottom:1px solid rgba(160,130,200,0.15);">'
       '<td style="padding:10px 8px;">{lab}</td>'
       '<td class="bm-cell" style="padding:10px 8px; color:var(--gold,#b07820); font-size:17px;">{a} \u2013 {b}</td>'
       '<td style="padding:10px 8px; color:var(--subtle);">{sr}</td></tr>')

def prerender(path):
    s = open(path, encoding='utf-8').read()
    m = re.search(r'var LAT=([\-\d.]+), LON=([\-\d.]+), TZ="([^"]+)"', s)
    if not m or 'id="week-body"' not in s:
        return False
    lat, lon, tz = float(m.group(1)), float(m.group(2)), m.group(3)
    h1 = re.search(r'<h1>Brahma Muhurta Time in (.+?)</h1>', s)
    city = h1.group(1) if h1 else ''
    today = datetime.now(ZoneInfo(tz)).date()

    # 7-day rows
    rows = []
    for i in range(7):
        d = today + timedelta(days=i)
        sr = sunrise_local(d.year, d.month, d.day, lat, lon, tz)
        if not sr: continue
        ws = sr - timedelta(minutes=96); we = ws + timedelta(minutes=48)
        lab = 'Today' if i == 0 else ('Tomorrow' if i == 1 else dlabel(datetime(d.year,d.month,d.day)))
        rows.append(ROW.format(lab=lab, a=t12(ws), b=t12(we), sr=t12(sr)))
    if not rows: return False
    s = re.sub(r'(<tbody id="week-body">).*?(</tbody>)', lambda mm: mm.group(1)+''.join(rows)+mm.group(2), s, flags=re.S)

    # Tomorrow panel
    tom = today + timedelta(days=1)
    srt = sunrise_local(tom.year, tom.month, tom.day, lat, lon, tz)
    if srt:
        wst = srt - timedelta(minutes=96); wet = wst + timedelta(minutes=48)
        s = s.replace('id="tool-result" style="display:none;"', 'id="tool-result" style="display:block;"')
        s = s.replace('<div id="tool-loading" class="tool-window">',
                      '<div id="tool-loading" class="tool-window" style="display:none;">')
        s = s.replace('<div class="tool-time" id="tool-window-display">\u2014</div>',
                      f'<div class="tool-time" id="tool-window-display">{t12(wst)} \u2013 {t12(wet)}</div>')
        s = re.sub(r'(<span id="tool-sunrise">).*?(</span>)', lambda mm: mm.group(1)+t12(srt)+mm.group(2), s)
        s = s.replace('<div class="tool-location" id="tool-loc"></div>',
                      f'<div class="tool-location" id="tool-loc">{city} \u00b7 {dlabel(datetime(tom.year,tom.month,tom.day))}</div>')
    open(path, 'w', encoding='utf-8').write(s)
    return True

def update_sitemap(site_root):
    """Set <lastmod> to today's date for city-page URLs in the built sitemap.xml."""
    sm = os.path.join(site_root, 'sitemap.xml')
    if not os.path.exists(sm):
        print("  (no sitemap.xml found, skipping lastmod update)"); return
    today = datetime.now(ZoneInfo('Asia/Kolkata')).strftime('%Y-%m-%d')
    s = open(sm, encoding='utf-8').read()
    n = 0
    def fix(block):
        nonlocal n
        loc = re.search(r'<loc>(.*?)</loc>', block)
        if not loc: return block
        u = loc.group(1)
        if '/brahma-muhurta/' not in u or '/tools/' in u or '/blog/' in u:
            return block
        n += 1
        if '<lastmod>' in block:
            return re.sub(r'<lastmod>.*?</lastmod>', f'<lastmod>{today}</lastmod>', block)
        return block.replace('</loc>', f'</loc><lastmod>{today}</lastmod>', 1)
    s = re.sub(r'<url>.*?</url>', lambda m: fix(m.group(0)), s, flags=re.S)
    open(sm, 'w', encoding='utf-8').write(s)
    print(f"  sitemap: set <lastmod>={today} on {n} city URLs")

def main():
    root = sys.argv[1] if len(sys.argv) > 1 else './_site/brahma-muhurta'
    files = glob.glob(os.path.join(root, '**', '*.html'), recursive=True)
    done = 0
    for f in sorted(files):
        try:
            if prerender(f): done += 1
        except Exception as e:
            print(f"  skip {f}: {e}")
    print(f"pre-rendered {done} city pages under {root}")
    update_sitemap(os.path.dirname(root.rstrip('/')))

if __name__ == '__main__':
    main()
