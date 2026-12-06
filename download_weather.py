"""Download missing Open-Meteo historical weather files; never overwrite existing data."""
import csv, io, json, time, urllib.request, urllib.parse, datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent
registry=json.loads((ROOT/'Observatories.json').read_text(encoding='utf-8'))
folder=ROOT/'Data'; folder.mkdir(exist_ok=True)
variables='cloud_cover,cloud_cover_low,cloud_cover_mid,cloud_cover_high,wind_speed_10m,wind_gusts_10m,relative_humidity_2m,is_day'
failed=[]
for site,v in registry.items():
 for suffix,start,end in [('', '2021-01-01','2025-12-31'),('_2026','2026-01-01','2026-11-30')]:
  name=site+suffix+'.csv'; dest=folder/name
  if any(p.name.lower()==name.lower() for p in folder.glob('*.csv')): print('Already present:',name,flush=True);continue
  params=dict(latitude=v['latitude'],longitude=v['longitude'],start_date=start,end_date=end,hourly=variables,timezone='GMT',format='csv',wind_speed_unit='kmh')
  url='https://archive-api.open-meteo.com/v1/archive?'+urllib.parse.urlencode(params)
  print('Downloading:',name,flush=True)
  try:
   with urllib.request.urlopen(url,timeout=120) as r: raw=r.read()
   rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig')))); expected=((datetime.date.fromisoformat(end)-datetime.date.fromisoformat(start)).days+1)*24
   if len(rows)!=expected+4 or rows[3][0]!='time' or any(len(row)!=9 or any(not x.strip() for x in row) for row in rows[4:]): raise ValueError('Incomplete or unexpected CSV; not saved')
   dest.write_bytes(raw); print('Saved:',name,flush=True)
  except Exception as e: failed.append(name); print('FAILED:',name,e,flush=True)
  time.sleep(2)
print('Finished. Failed files:',', '.join(failed) or 'none')
raise SystemExit(bool(failed))
