import pandas as pd
import numpy as np
from pathlib import Path
import json
from functools import lru_cache
from threading import Lock
_EPHEMERIS_LOCK=Lock()
ROOT=Path(__file__).resolve().parent
OBSERVATORIES=json.loads((ROOT/'Observatories.json').read_text(encoding='utf-8'))
SITES={key: value['timezone'] for key,value in OBSERVATORIES.items()}
DEFAULT={'cloud':12.5,'gust':20,'duration':2,'start':12,'end':22,'darkness':18,'moon':'ignore','humidity':100,'imaging_moon':'ignore','home_timezone':'America/New_York'}
def load(site):
 p=next(p for p in (ROOT/'Data').glob('*.csv') if p.stem.lower()==site.lower())
 meta=pd.read_csv(p,nrows=1).iloc[0]; d=pd.read_csv(p,skiprows=3); d.index=pd.to_datetime(d.pop('time'),utc=True)
 for extra in sorted((ROOT/'Data').glob('*.csv')):
  if extra.stem.lower().startswith(site.lower()+'_'):
   em=pd.read_csv(extra,nrows=1).iloc[0]
   if any(abs(float(em[k])-float(meta[k]))>0.001 for k in ['latitude','longitude']): raise ValueError(f'{extra.name}: grid coordinates differ')
   ed=pd.read_csv(extra,skiprows=3); ed.index=pd.to_datetime(ed.pop('time'),utc=True); d=pd.concat([d,ed]).sort_index()
 if d.index.has_duplicates or not d.index.to_series().diff().dropna().eq(pd.Timedelta(hours=1)).all(): raise ValueError(f'{site}: irregular time series')
 return d,meta


def years_available(sites=None):
    # Common complete calendar years, plus partial years for matched YTD.
    ends=[]; starts=[]
    for site in (sites or SITES):
        d,_=load(site); starts.append(d.index.min()); ends.append(d.index.max())
    return max(starts),min(ends)

def select_period(frame,cfg):
    years=cfg.get('years') or [2021,2022,2023,2024,2025]
    mask=frame.index.year.isin(years)
    if cfg.get('ytd'):
        month,day=cfg['ytd']; mask &= (frame.index.month*100+frame.index.day)<=month*100+day
    return frame.loc[mask]

def divisor(cfg): return len(cfg.get('years') or [2021,2022,2023,2024,2025])
def gust_limit(cfg,site): return cfg.get('site_gusts',{}).get(site,cfg['gust']) if cfg.get('use_site_gusts') else cfg['gust']

def solar(t,lat,lon):
 # NOAA fractional-year approximation, evaluated at hourly midpoint
 t=t+pd.Timedelta(minutes=30); g=2*np.pi/365*(t.dayofyear.to_numpy()-1+(t.hour.to_numpy()+t.minute.to_numpy()/60-12)/24)
 eq=229.18*(.000075+.001868*np.cos(g)-.032077*np.sin(g)-.014615*np.cos(2*g)-.040849*np.sin(2*g))
 dec=.006918-.399912*np.cos(g)+.070257*np.sin(g)-.006758*np.cos(2*g)+.000907*np.sin(2*g)-.002697*np.cos(3*g)+.00148*np.sin(3*g)
 ha=np.radians((t.hour.to_numpy()*60+t.minute.to_numpy()+eq+4*lon)/4-180); l=np.radians(lat)
 return np.degrees(np.arcsin(np.clip(np.sin(l)*np.sin(dec)+np.cos(l)*np.cos(dec)*np.cos(ha),-1,1)))

@lru_cache(maxsize=20)
def moon_altitudes(times,lon,lat,elev):
 import swisseph as swe
 jd=(np.array(times)/1e9+1800)/86400+2440587.5
 flags=swe.FLG_MOSEPH|swe.FLG_EQUATORIAL|swe.FLG_TOPOCTR
 with _EPHEMERIS_LOCK:
  swe.set_topo(lon,lat,elev)
  return np.array([swe.azalt(j,swe.EQU2HOR,(lon,lat,elev),0,0,swe.calc_ut(j,swe.MOON,flags)[0][:3])[1] for j in jd])

def humidity_mask(d,cfg):
 limit=cfg.get("humidity",100)
 return np.ones(len(d),dtype=bool) if limit==100 else d["relative_humidity_2m (%)"].to_numpy()<=limit

def run(cfg=DEFAULT):
 monthly=[]; annual=[]; daily={}; validation=[]
 for site in cfg.get("sites",list(SITES)):
  tz=SITES[site]
  d,m=load(site); t=d.index; local=t.tz_convert(tz); fl=(t+pd.Timedelta(minutes=30)).tz_convert(cfg.get('home_timezone','America/New_York')); night=(local.tz_localize(None)-pd.Timedelta(hours=12)).date; date=fl.date
  cloud=d['cloud_cover (%)'].to_numpy()<=cfg['cloud']; weather=cloud & (d['wind_gusts_10m (km/h)'].to_numpy()/1.609344<=gust_limit(cfg,site)); weather &= humidity_mask(d,cfg); alt=solar(t,m.latitude,m.longitude); dark=alt<=-cfg['darkness']; daytime=d['is_day ()'].to_numpy()==0
  # Exclude boundary site nights lacking full data; grouping by local noon
  imaging=dark&weather
  if cfg.get('imaging_moon')=='down': imaging &= moon_altitudes(tuple(t.asi8),float(m.longitude),float(m.latitude),float(m.elevation))<0
  w=pd.DataFrame({'night':night,'dark':daytime,'clear':daytime&cloud,'astro':dark&cloud,'imaging':imaging}); n=w.groupby('night').sum(); n=n.iloc[1:-1]; n.index=pd.to_datetime(n.index); n=select_period(n,cfg); ratio=n.clear/n.dark; n['clear_night']=ratio>=.8; n['mostly_clear']=ratio.ge(.3)&ratio.lt(.8); n['qualifying']=ratio>=.3
  h=fl.hour.to_numpy()+fl.minute.to_numpy()/60; good=dark&weather&(h>=cfg['start'])&(h<cfg['end']);
  if cfg.get('moon')=='down':
   good &= moon_altitudes(tuple(t.asi8),float(m.longitude),float(m.latitude),float(m.elevation))<0
  q=pd.DataFrame({'date':date,'good':good}); q['run']=q.groupby(['date',(~q.good).cumsum()]).good.cumsum(); e=q.groupby('date').agg(hours=('good','sum'),longest=('run','max')); e.index=pd.to_datetime(e.index); e=select_period(e.iloc[1:-1],cfg); e['session']=e.longest>=cfg['duration']; daily[site]=e.session
  for period,group in n.groupby(n.index.year):
   ee=e[e.index.year==period]; annual.append({'site':site,'year':period,'qualifying_nights':int(group.qualifying.sum()),'clear_nights':int(group.clear_night.sum()),'mostly_clear_nights':int(group.mostly_clear.sum()),'clear_dark_hours':int(group.astro.sum()),'wind_limited_dark_hours':int(group.imaging.sum()),'eaa_days':int(ee.session.sum()),'eaa_hours':int(ee.hours.sum())})
  for month in range(1,13):
   g=n[n.index.month==month]; ee=e[e.index.month==month]; monthly.append({'site':site,'month':month,'qualifying_nights':g.qualifying.sum()/divisor(cfg),'clear_dark_hours':g.astro.sum()/divisor(cfg),'eaa_days':ee.session.sum()/divisor(cfg),'eaa_hours':ee.hours.sum()/divisor(cfg)})
  validation.append({'site':site,'rows':len(d),'missing':int(d.isna().sum().sum()),'latitude':m.latitude,'longitude':m.longitude,'elevation':m.elevation})
 pairs=[]
 from itertools import combinations
 for left,right in combinations(daily,2):
  a,b=daily[left].align(daily[right],join='inner'); pairs.append({'pair':left+' + '+right,'annual_unique_days':(a|b).sum()/divisor(cfg),'annual_both_days':(a&b).sum()/divisor(cfg)})
 return {**{k:pd.DataFrame(v) for k,v in [('monthly',monthly),('annual',annual),('validation',validation)]},'pairs':pd.DataFrame(pairs,columns=['pair','annual_unique_days','annual_both_days'])}

def scenarios(cfg):
 rows=[]; months=[]
 for moon in ['ignore','down']:
  for end in [22,23,24]:
   c={**cfg,'end':end,'moon':moon}; r=run(c) if cfg['start']<end else None
   if r is None: continue
   a=r['annual'].groupby('site',as_index=False)[['eaa_days','eaa_hours']].mean(); a['finish']=end; a['moon']=moon; rows.append(a)
   m=r['monthly'].copy(); m['finish']=end; m['moon']=moon; months.append(m)
 return {'scenarios':pd.concat(rows,ignore_index=True),'scenario_monthly':pd.concat(months,ignore_index=True)}

def save(results,cfg):
 out=ROOT/'Results';out.mkdir(exist_ok=True)
 for k,v in results.items():v.to_csv(out/f'{k}.csv',index=False)
 (out/'configuration.json').write_text(json.dumps(cfg,indent=2))


def imaging_comparison(cfg):
 """Site-local noon-to-noon windows, unrestricted by Florida hours; optional Moon and humidity filters."""
 rows=[]; monthly=[]; sensitivity=[]; eaa_sensitivity=[]; humidity_sensitivity=[]
 for site in cfg.get("sites",list(SITES)):
  tz=SITES[site]
  d,m=load(site); t=d.index
  night=pd.Series((t.tz_convert(tz).tz_localize(None)-pd.Timedelta(hours=12)).date,index=t)
  dark=solar(t,m.latitude,m.longitude)<=-cfg['darkness']
  cloud=d['cloud_cover (%)'].to_numpy(); gust=d['wind_gusts_10m (km/h)'].to_numpy()/1.609344
  base=dark.copy()
  if cfg.get('imaging_moon')=='down': base &= moon_altitudes(tuple(t.asi8),float(m.longitude),float(m.latitude),float(m.elevation))<0
  selected=base&humidity_mask(d,cfg)
  def summarize(good):
   q=pd.DataFrame({'night':night,'good':good},index=t)
   q['run']=q.groupby(['night',(~q.good).cumsum()]).good.cumsum()
   n=q.groupby('night').agg(hours=('good','sum'),longest=('run','max')).iloc[1:-1]
   n.index=pd.to_datetime(n.index)
   for h in (2,4,6,8): n[f'nights_{h}h']=n.longest>=h
   return select_period(n.drop(columns='longest'),cfg)
  n=summarize(selected&(cloud<=cfg['cloud'])&(gust<=gust_limit(cfg,site)))
  for year,g in n.groupby(n.index.year): rows.append({'site':site,'year':year,**g.sum().to_dict()})
  for month,g in n.groupby(n.index.month): monthly.append({'site':site,'month':month,**(g.sum()/divisor(cfg)).to_dict()})
  for c in sorted(set([5,12.5,20,cfg['cloud']])):
   for w in sorted(set([15,20,25,30,cfg['gust']])):
    n=summarize(selected&(cloud<=c)&(gust<=w))
    sensitivity.append({'site':site,'cloud':c,'gust':w,**(n.sum()/divisor(cfg)).to_dict()})
  for limit in sorted(set([80,85,90,95,100,cfg.get('humidity',100)])):
   n=summarize(base&(cloud<=cfg['cloud'])&(gust<=gust_limit(cfg,site))&humidity_mask(d,{'humidity':limit}))
   humidity_sensitivity.append({'site':site,'humidity':limit,**(n.sum()/divisor(cfg)).to_dict()})
 # The selected EAA Moon and Florida settings remain in force for duration comparison.
 for duration in [1,2]:
  a=run({**cfg,'duration':duration})['annual'].groupby('site',as_index=False)[['eaa_days','eaa_hours']].mean()
  a['duration']=duration; eaa_sensitivity.append(a)
 return {'imaging_annual':pd.DataFrame(rows),'imaging_monthly':pd.DataFrame(monthly),'imaging_sensitivity':pd.DataFrame(sensitivity),'humidity_sensitivity':pd.DataFrame(humidity_sensitivity),'eaa_duration':pd.concat(eaa_sensitivity,ignore_index=True)}

if __name__=='__main__':
 cfg={**DEFAULT,**json.loads((ROOT/'Configuration.json').read_text())}; r=run(cfg);r.update(scenarios(cfg));r.update(imaging_comparison(cfg));save(r,cfg);print(r['annual'].groupby('site').mean(numeric_only=True).round(1).to_string());print(r['pairs'].to_string(index=False))

