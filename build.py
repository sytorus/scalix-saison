"""Lädt FX-, Index- und COT-Daten und baut daraus index.html.

  python build.py            Daten laden, data.json und index.html schreiben
  python build.py --offline  nur index.html aus vorhandener data.json bauen

Nur Python-Standardbibliothek. Fällt eine Quelle aus, bleiben ihre letzten guten
Daten stehen und der Fehler landet in warn.txt (die Seite zeigt das Datenalter).
"""
import csv, datetime as dt, io, json, os, sys, time, urllib.parse, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda n: os.path.join(HERE, n)
# Yahoo lehnt Anfragen ohne "Mozilla/5.0" ab, FRED dagegen Anfragen, die wie ein ganzer Browser aussehen
UA = lambda url: {'User-Agent': 'Mozilla/5.0' if 'yahoo' in url else 'scalix-saison/1.0', 'Accept': '*/*'}
CCY = ['EUR', 'GBP', 'AUD', 'NZD', 'CAD', 'CHF', 'JPY']
# Fed-H.10-Kennung, FRED-Kennung, True = Kurs ist Fremdwährung je USD und wird umgedreht
FED = {'EUR': ('RXI$US_N.B.EU', 'DEXUSEU', False), 'GBP': ('RXI$US_N.B.UK', 'DEXUSUK', False),
       'AUD': ('RXI$US_N.B.AL', 'DEXUSAL', False), 'NZD': ('RXI$US_N.B.NZ', 'DEXUSNZ', False),
       'CAD': ('RXI_N.B.CA', 'DEXCAUS', True), 'CHF': ('RXI_N.B.SZ', 'DEXSZUS', True),
       'JPY': ('RXI_N.B.JA', 'DEXJPUS', True)}
CFTC = {'EUR': '099741', 'GBP': '096742', 'JPY': '097741', 'CHF': '092741', 'CAD': '090741',
        'AUD': '232741', 'NZD': '112741', 'USD': '098662', 'NQ': '209742'}
INDEX = {'NQ': '^NDX', 'GER40': '^GDAXI'}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA(url)), timeout=120) as r:
                return r.read()
        except Exception as ex:
            err = ex
            if i < tries - 1:
                time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url[:70]}: {err}')


def num(s):
    try:
        v = float(s)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def load_fed():
    """{datum: {währung: USD-Wert}} aus dem Fed-H.10-Download, ersatzweise FRED."""
    out = {}
    try:
        to = (dt.date.today() + dt.timedelta(days=7)).strftime('%m/%d/%Y')
        txt = get('https://www.federalreserve.gov/datadownload/Output.aspx?rel=H10'
                  '&series=60f32914ab61dfab590e0e470153e3ae&lastobs=&from=12/01/1999&to=' + to +
                  '&filetype=csv&label=include&layout=seriescolumn').decode('utf-8-sig')
        rows = list(csv.reader(io.StringIO(txt)))
        head = next((i for i, r in enumerate(rows) if FED['EUR'][0] in r and FED['JPY'][0] in r
                    and not r[0].lower().startswith('unique')), None)
        if head is None:
            raise RuntimeError(f'Kopfzeile nicht gefunden, {len(txt)} Zeichen, Anfang: {txt[:200]!r}')
        col = {c: rows[head].index(FED[c][0]) for c in CCY}
        for r in rows[head + 1:]:
            if len(r) > max(col.values()) and r[0][:4].isdigit():
                for c in CCY:
                    v = num(r[col[c]])
                    if v:
                        out.setdefault(r[0][:10], {})[c] = 1 / v if FED[c][2] else v
    except Exception as ex:
        print('Fed-Download fehlgeschlagen, versuche FRED:', ex)
        out = {}
        for c in CCY:
            txt = get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={FED[c][1]}&cosd=1999-12-01').decode()
            for r in list(csv.reader(io.StringIO(txt)))[1:]:
                v = num(r[1])
                if v:
                    out.setdefault(r[0], {})[c] = 1 / v if FED[c][2] else v
    return out


def load_ecb():
    z = zipfile.ZipFile(io.BytesIO(get('https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip')))
    out = {}
    for r in csv.DictReader(io.StringIO(z.read(z.namelist()[0]).decode('utf-8-sig'))):
        usd = num(r.get('USD'))
        if usd:
            q = {c: num(r.get(c)) for c in CCY if c != 'EUR'}
            out[r['Date']] = {'EUR': usd, **{c: usd / v for c, v in q.items() if v}}
    return out


def load_fx():
    """Fed-Mittagskurse; für Tage nach dem letzten Fed-Bericht EZB-Referenzkurse."""
    fed, ecb, notes = {}, {}, []
    try:
        fed = load_fed()
    except Exception as ex:
        notes.append(f'Fed: {ex}')
    try:
        ecb = load_ecb()
    except Exception as ex:
        notes.append(f'EZB: {ex}')
    base = fed if len(fed) > 6000 else ecb
    if len(base) < 6000:
        raise RuntimeError('zu wenig Kurse. ' + ' | '.join(notes))
    fed_last = max(fed) if base is fed else ''
    allr = dict(base)
    allr.update({d: v for d, v in ecb.items() if d > fed_last and len(v) == len(CCY)})
    dates, cols, last = [], {c: [] for c in CCY}, {}
    for d in sorted(allr):
        last.update(allr[d])
        if d >= '1999-12-01' and len(last) == len(CCY):
            dates.append(d)
            for c in CCY:
                cols[c].append(float(f'{last[c]:.7g}'))
    return {'dates': dates, 'ccy': cols, 'fedLast': fed_last, 'ecbLast': max(ecb) if ecb else ''}, notes


def load_index(sym):
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}'
           f'?period1=943920000&period2={int(time.time())}&interval=1d')
    r = json.loads(get(url))['chart']['result'][0]
    off, today = r['meta'].get('gmtoffset', 0), dt.datetime.now(dt.timezone.utc).date().isoformat()
    day = {}
    for t, c in zip(r['timestamp'], r['indicators']['quote'][0]['close']):
        if c:
            day[dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat()] = round(c, 2)
    # der heutige Balken kann noch laufen: erst nach US-Schluss übernehmen
    if dt.datetime.now(dt.timezone.utc).hour < 22:
        day.pop(today, None)
    if len(day) < 3000:
        raise RuntimeError(f'{sym}: nur {len(day)} Kurse')
    ds = sorted(day)
    return {'dates': ds, 'close': [day[d] for d in ds]}


def load_cftc(dataset, since, fields):
    """fields: {kurzname: (long-Feld, short-Feld)} -> Nettopositionen je Markt."""
    cols = ['report_date_as_yyyy_mm_dd', 'cftc_contract_market_code'] + [f for p in fields.values() for f in p]
    q = urllib.parse.urlencode({
        '$select': ','.join(cols), '$limit': 50000, '$order': 'report_date_as_yyyy_mm_dd',
        '$where': f"report_date_as_yyyy_mm_dd >= '{since}' AND cftc_contract_market_code in("
                  + ','.join(f"'{v}'" for v in CFTC.values()) + ')'})
    rows = json.loads(get(f'https://publicreporting.cftc.gov/resource/{dataset}.json?{q}'))
    out = {}
    for m, code in CFTC.items():
        by = {r['report_date_as_yyyy_mm_dd'][:10]: r for r in rows if r['cftc_contract_market_code'] == code}
        ds = sorted(by)
        if len(ds) < 200:
            if m == 'NQ':
                print('Hinweis: keine COT-Daten für NQ in', dataset)
                continue
            raise RuntimeError(f'{dataset}: nur {len(ds)} Berichte für {m}')
        n = lambda r, f: int(float(r.get(f) or 0))
        out[m] = {'d': ds, **{k: [n(by[d], a) - n(by[d], b) for d in ds] for k, (a, b) in fields.items()}}
    return out


def refresh(D):
    warn = []

    def step(name, fn):
        try:
            fn()
            print('OK  ', name)
        except Exception as ex:
            print('FEHLT', name, ex)
            warn.append(f'{name}: {ex}')

    def fx():
        new, notes = load_fx()
        warn.extend(notes)
        if D.get('fx') and new['dates'][-1] < D['fx']['dates'][-1]:
            raise RuntimeError('neue Kurse sind älter als die vorhandenen')
        D['fx'] = new

    step('FX (Fed/EZB)', fx)
    step('COT Legacy (CFTC)', lambda: D.update(cot=load_cftc('6dca-aqww', '2005-01-01', {
        'c': ('comm_positions_long_all', 'comm_positions_short_all'),
        'r': ('nonrept_positions_long_all', 'nonrept_positions_short_all')})))
    step('COT TFF (CFTC)', lambda: D.update(tff=load_cftc('gpe5-46if', '2006-06-01', {
        'dl': ('dealer_positions_long_all', 'dealer_positions_short_all'),
        'am': ('asset_mgr_positions_long', 'asset_mgr_positions_short'),
        'lf': ('lev_money_positions_long', 'lev_money_positions_short')})))
    D.setdefault('ix', {})
    for k, sym in INDEX.items():
        step(f'{k} (Yahoo)', lambda k=k, sym=sym: D['ix'].update({k: load_index(sym)}))
    if len(warn) < 5:
        D['built'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    return warn


def main():
    D = json.load(open(P('data.json'), encoding='utf-8')) if os.path.exists(P('data.json')) else {}
    if '--offline' not in sys.argv:
        warn = refresh(D)
        open(P('warn.txt'), 'w', encoding='utf-8').write('\n'.join(warn))
        for k in ('fx', 'cot', 'tff'):
            if k not in D:
                sys.exit(f'Abbruch: {k} fehlt komplett, Seite bleibt unverändert.')
        json.dump(D, open(P('data.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    tpl = open(P('template.html'), encoding='utf-8').read()
    assert tpl.count('/*DATA*/null') == 1
    html = tpl.replace('/*DATA*/null', json.dumps(D, separators=(',', ':')).replace('<', '\\u003c'))
    open(P('index.html'), 'w', encoding='utf-8').write(html)
    print('index.html', len(html) // 1024, 'KB')


if __name__ == '__main__':
    main()
