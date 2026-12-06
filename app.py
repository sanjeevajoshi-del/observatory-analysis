import streamlit as st
import pandas as pd
import json,calendar,datetime,inspect
from zoneinfo import available_timezones
import altair as alt
from analysis import ROOT,DEFAULT,SITES,OBSERVATORIES,run,save,scenarios,imaging_comparison,years_available
st.set_page_config(page_title='Observatory Analysis V1.9.1 — Community Beta',layout='wide')
st.markdown('''<style>html {font-size:17px} [data-testid="stSidebar"] {min-width:300px} [data-testid="stSidebar"] label p {font-size:1rem} [data-baseweb="tab"] p {font-size:1rem} [data-testid="stCaptionContainer"] {color:inherit} .block-container {padding-top:2rem} h1 {font-size:2rem !important}
[data-testid="stTabs"] [role="tablist"] {background:#182b41; border-radius:8px; padding:6px; gap:5px; border-bottom:0;}
[data-testid="stTabs"] [role="tab"] {color:#fff !important; border-radius:5px; padding:9px 12px; font-weight:600;}
[data-testid="stTabs"] [role="tab"] p {color:#fff !important; font-weight:600;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {background:#3978ad !important;}
[data-testid="stTabs"] [role="tab"]:hover {background:#294b69;}
[data-testid="stTabs"] [role="tab"]:focus-visible {outline:2px solid #fff; outline-offset:-3px;}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {display:none;}
[data-testid="stTabs"] [data-baseweb="tab-border"] {display:none;}
</style>''',unsafe_allow_html=True)
st.title('Remote Observatory Suitability Analysis')
st.caption('Meridian Astro Systems · V1.9.1 Community Beta')
def reset_preferences():
 for key in list(st.session_state):
  del st.session_state[key]
 st.session_state['_use_defaults']=True
c={**DEFAULT}
files=[(p.name,p.stat().st_mtime_ns,p.stat().st_size) for p in (ROOT/'Data').glob('*.csv')]
available=[s for s in SITES if any(f[0].lower()==s.lower()+'.csv' for f in files)]
missing=[OBSERVATORIES[s]['name'] for s in SITES if s not in available]
if missing: st.info('Weather data unavailable for: '+', '.join(missing))
if not available: st.warning('Weather data unavailable. Please contact the project maintainer.');st.stop()
with st.sidebar:
 st.header('Observer and sites')
 st.button('Reset to defaults',on_click=reset_preferences,key='reset_preferences',help='Reset the settings for your current session.')
 zones=sorted(z for z in available_timezones() if '/' in z and not z.startswith(('posix/','right/','Etc/')))
 zones=['UTC']+zones
 home=c.get('home_timezone','America/New_York');c['home_timezone']=st.selectbox('Observer home time zone',zones,index=zones.index(home) if home in zones else 0)
 continents=sorted({v['continent'] for v in OBSERVATORIES.values()})
 regions=st.multiselect('Continents (empty = all)',continents,default=[x for x in c.get('continents',[]) if x in continents]); c['continents']=regions
 eligible=[s for s in available if not regions or OBSERVATORIES[s]['continent'] in regions]
 selected=st.multiselect('Observatories (empty = all in region)',eligible,default=[s for s in c.get('site_filter',[]) if s in eligible],format_func=lambda s:OBSERVATORIES[s]['name']);c['site_filter']=selected
 c['sites']=selected or eligible
 if not c['sites']:st.warning('No downloaded sites match the selected regions.');st.stop()
@st.cache_data(max_entries=16)
def coverage(files,sites):return years_available(sites)
try: first,last=coverage(files,c['sites'])
except Exception as e: st.error(str(e));st.stop()
all_years=list(range(first.year,last.year+1)); full=[y for y in all_years if (y!=first.year or (first.month,first.day,first.hour)==(1,1,0)) and (y!=last.year or (last.month,last.day,last.hour)==(12,31,23))]
if not full:st.error('No complete calendar years.');st.stop()
with st.sidebar:
 st.header('Analysis period')
 mode=st.radio('Period type',['Complete years','Matched year-to-date'],index=int(bool(c.get('ytd'))))
 avail=full if mode=='Complete years' else [y for y in all_years if y!=first.year or (first.month,first.day,first.hour)==(1,1,0)]
 saved=[y for y in c.get('years',full) if y in avail]
 years=st.multiselect('Years (one or more)',avail,default=saved or full)
 if not years:st.info('Select at least one year.');st.stop()
 prior_ytd=c.get('ytd'); c['years']=sorted(years); c['ytd']=None
 if mode=='Matched year-to-date':
  latest=datetime.date(2000,12,31)
  if last.year in years and last.year not in full:
   safe=(last-pd.Timedelta(days=2)).date();latest=datetime.date(2000,safe.month,safe.day)
  prior=prior_ytd or [11,30]; default=min(datetime.date(2000,*prior),latest)
  cutoff=st.date_input('Through month/day (year 2000 is a template)',default,min_value=datetime.date(2000,1,1),max_value=latest)
  c['ytd']=[cutoff.month,cutoff.day]
 st.header('Common weather criteria')
 c['cloud']=st.slider('Maximum cloud cover (%)',0.,100.,float(c['cloud']),.5)
 c['gust']=st.slider('Common maximum gust (mph)',0.,80.,float(c['gust']),1.)
 c['use_site_gusts']=st.checkbox('Use individual observatory gust limits',value=bool(c.get('use_site_gusts',False)))
 if c['use_site_gusts']:
  c['site_gusts']={**c.get('site_gusts',{}),**{s:st.number_input(OBSERVATORIES[s]['name']+' gust limit (mph)',0.,80.,float(c.get('site_gusts',{}).get(s,c['gust'])),1.) for s in c["sites"]}}
 c['humidity']=st.slider('Maximum relative humidity (%) — 100 = Off',75,100,int(c.get('humidity',100)),5)
 c['darkness']=st.selectbox('Sun below horizon (degrees)',[0,6,12,18],index=[0,6,12,18].index(c['darkness']))
 st.header('Imaging preferences')
 c['imaging_moon']=st.selectbox('Imaging Moon policy (all night)',['ignore','down'],index=['ignore','down'].index(c.get('imaging_moon','ignore')),format_func=lambda x:'Moon ignored' if x=='ignore' else 'Moon below horizon')
 st.header('EAA preferences')
 st.caption('Home time zone is selected at the top of the sidebar.')
 c['duration']=st.slider('Minimum continuous EAA window (hourly samples)',1,6,int(c['duration']))
 c['start'],c['end']=st.slider('Home time window (24-hour clock)',0,24,(int(c['start']),int(c['end'])))
 if c['start']>=c['end']:st.error('Finish must be after start.');st.stop()
 c['moon']=st.selectbox('EAA Moon policy',['ignore','down'],index=['ignore','down'].index(c['moon']),format_func=lambda x:'Moon ignored' if x=='ignore' else 'Moon below horizon')
 st.caption('Moon ignored is a weather-only upper bound, not a guarantee of usable narrowband.')
period=', '.join(map(str,years)) + (f' | Jan 1–{calendar.month_abbr[c["ytd"][0]]} {c["ytd"][1]}' if c['ytd'] else ' | complete calendar years')
advanced=False
st.caption(f'{len(c["sites"])} observatories · {period} · '+('Annual average' if len(years)>1 else 'Single-year totals')+' · '+c['home_timezone'])
@st.cache_data(max_entries=8,show_spinner='Calculating historical opportunities…')
def calculate(cfg,files):return run(cfg)
@st.cache_data(max_entries=8,show_spinner='Calculating imaging and sensitivity comparisons…')
def extra(cfg,files):return imaging_comparison(cfg)
# Costs are separate from the meteorological cache keys.
cfg={k:v for k,v in c.items() if k not in ('costs','continents','site_filter','show_advanced_tabs')}
try:
 r=calculate(cfg,files);more=extra(cfg,files);r.update(more)
except Exception as e:st.error(str(e));st.stop()
order=list(cfg["sites"]); COLORS={s:OBSERVATORIES[s].get('color','#888888') for s in order}
NAMES={s:OBSERVATORIES[s]['name'] for s in order}
LABELS={'site':'Observatory','year':'Year','month':'Month','qualifying_nights':'Qualifying nights','clear_nights':'Clear nights','mostly_clear_nights':'Mostly clear nights','clear_dark_hours':'Clear dark hours','wind_limited_dark_hours':'Usable dark hours','eaa_days':'Potential EAA days','eaa_hours':'Eligible EAA hours','hours':'Imaging hours','annual_cost':'Annual hosting ($)','period_cost':'Period hosting ($)','cost_per_potential_day':'Cost / EAA day ($)','cost_per_imaging_hour':'Cost / imaging hour ($)','cost_per_eaa_hour':'Cost / EAA hour ($)','annual_unique_days':'Days with either site','annual_both_days':'Days with both sites','pair':'Site combination','rows':'Hourly records','missing':'Missing values','latitude':'Latitude','longitude':'Longitude','elevation':'Model elevation (m)','finish':'Finish hour (home time)','moon':'Moon policy','duration':'Session hours','cloud':'Cloud limit (%)','gust':'Gust limit (mph)','humidity':'Humidity limit (%)',**{f'nights_{h}h':f'{h}+ hour nights' for h in [2,4,6,8]}}
def name(s):return NAMES.get(s,s)
def ordered(df):
 if 'site' in df.columns: return df.assign(_order=df.site.map({s:i for i,s in enumerate(order)})).sort_values('_order',kind='stable').drop(columns='_order')
 if df.index.name=='site':return df.reindex([s for s in order if s in df.index])
 return df
def table(df,best=False):
 data=ordered(df.copy()).rename(columns=LABELS)
 if 'Observatory' in data:data['Observatory']=data['Observatory'].map(name)
 if 'Site combination' in data:data['Site combination']=data['Site combination'].map(lambda pair:' + '.join(name(x) for x in pair.split(' + ')))
 if data.index.name=='site':data.index=data.index.map(name);data.index.name='Observatory'
 numeric=data.select_dtypes('number').columns
 fmt={k:('{:,.3f}' if k in ['Latitude','Longitude'] else '{:,.2f}' if 'Cost /' in str(k) else '{:,.0f}') for k in numeric}
 sty=data.style.format(fmt,na_rep='—')
 if best and len(numeric):sty=sty.highlight_max(axis=0,subset=list(numeric),props='background-color:#dbeee4;color:#173c2b;font-weight:bold;')
 # Streamlit's dataframe grid handles native alignment differently across versions.
 # Render a scoped HTML table for reliable centering; numeric sorting uses explicit controls.
 import sys
 caller=sys._getframe(1).f_lineno; count=table.calls.get(caller,0);table.calls[caller]=count+1;key=f'{caller}_{count}'
 label='Sort by'
 if len(data)>1 and len(numeric):
  cols=st.columns([2,1,3]); sort=cols[0].selectbox(label,['Original order']+list(numeric),key=f'sort_{key}'); desc=cols[1].checkbox('Descending',value=True,key=f'desc_{key}')
  if sort!='Original order':sty=sty.data.sort_values(sort,ascending=not desc,kind='stable').style.format(fmt,na_rep='—');sty=sty.highlight_max(axis=0,subset=list(numeric),props='background-color:#dbeee4;color:#173c2b;font-weight:bold;') if best else sty
 if isinstance(data.index,pd.RangeIndex):sty=sty.hide(axis='index')
 sty=sty.set_table_styles([{'selector':'','props':[('border-collapse','collapse'),('width','100%'),('font-size','1rem')]},{'selector':'th, td','props':[('padding','8px 12px'),('border','1px solid #ddd'),('text-align','center')]},{'selector':'th','props':[('font-weight','600')]},{'selector':'.row_heading'+(', .col0' if isinstance(data.index,pd.RangeIndex) and len(data.columns) and data.columns[0] in ['Observatory','Site combination'] else ''),'props':[('text-align','left')]},{'selector':'td','props':[('white-space','nowrap')]}]).format_index(escape='html',axis=0).format_index(escape='html',axis=1).format(fmt,na_rep='—',escape='html')
 st.markdown('<div style="overflow-x:auto">'+sty.to_html()+'</div>',unsafe_allow_html=True)
table.calls={}

def line_chart(data,axis,metric,title,tooltip,tick_step=None):
 domain=[name(s) for s in order if name(s) in set(data.site)]
 colors=[COLORS[next(s for s in order if name(s)==n)] for n in domain]
 patterns=[[1,0],[7,3],[2,3],[10,3,2,3],[5,2,1,2]]
 selection=alt.selection_point(fields=['site'],bind='legend',name='observatory_selection')
 legend=alt.Legend(orient='bottom',columns=3 if len(domain)>6 else 2,labelLimit=420,symbolLimit=1000,title='Observatory — click to highlight; double-click to reset')
 max_y=float(data[metric].max()) if len(data) and data[metric].notna().any() else 0
 if tick_step is None:
  tick_step=5 if max_y<=35 else 25 if max_y<=150 else 50 if max_y<=350 else 100 if max_y<=700 else 250
 yaxis=alt.Axis(grid=True,tickMinStep=1,values=list(range(0,max(tick_step, int(max_y//tick_step+1)*tick_step)+1,tick_step)),format=',.0f')
 ch=alt.Chart(data,title=f'{title} — {len(domain)} observatories').mark_line(point=True,strokeWidth=1.8).encode(x=axis,y=alt.Y(metric+':Q',title=LABELS.get(metric,metric),scale=alt.Scale(zero=True),axis=yaxis),color=alt.Color('site:N',title='Observatory',scale=alt.Scale(domain=domain,range=colors),legend=legend),strokeDash=alt.StrokeDash('site:N',scale=alt.Scale(domain=domain,range=[patterns[list(OBSERVATORIES).index(next(s for s in order if name(s)==n))%len(patterns)] for n in domain]),legend=None),opacity=alt.condition(selection,alt.value(1),alt.value(.12)),tooltip=tooltip).add_params(selection).properties(height=480,autosize=alt.AutoSizeParams(type='fit-x',contains='padding')).configure_axis(labelFontSize=14,titleFontSize=15).configure_legend(labelFontSize=13,titleFontSize=14).configure_title(fontSize=18)
 # Explicit total container height reserves room for the bottom legend.
 legend_cols=3 if len(domain)>6 else 2
 total_height=480+100+((len(domain)+legend_cols-1)//legend_cols)*30
 if 'height' in inspect.signature(st.altair_chart).parameters:
  st.altair_chart(ch,use_container_width=True,height=total_height)
 else:
  st.altair_chart(ch,use_container_width=True)

def chart(df,metric,title,monthly=True):
 data=df.copy();x='month' if monthly else 'year';data['site']=data.site.map(name)
 if monthly:
  if cfg.get('ytd'): data=data[data.month<=cfg['ytd'][0]]
  data['month']=data.month.map(lambda n:calendar.month_abbr[int(n)]);axis=alt.X('month:N',sort=list(calendar.month_abbr)[1:],title='Month',axis=alt.Axis(labelAngle=0))
 else:axis=alt.X('year:O',title='Year',axis=alt.Axis(labelAngle=0))
 line_chart(data,axis,metric,title,[alt.Tooltip('site:N',title='Observatory'),x,alt.Tooltip(metric+':Q',format=',.0f',title=LABELS.get(metric,metric))],tick_step=(5 if monthly and (metric.endswith('nights') or metric=='eaa_days' or metric.startswith('nights_')) else None))
a=r['annual'].groupby('site').mean(numeric_only=True).drop(columns='year').reindex(order); m=r['monthly']; im=more['imaging_annual'].groupby('site').mean(numeric_only=True).drop(columns='year').reindex(order)
all_tabs=st.tabs(['Quick Start','Summary','Weather','EAA','Imaging','Sensitivity','Annual reliability','Site combinations','Economics','EAA Time Comparison','Observatory Directory']+(['Validation & exports'] if advanced else [])+['Definitions'])
tabs=all_tabs[1:-1]
with all_tabs[-1]:
 st.header('Definitions & methodology')
 st.caption('A reference guide to the settings, metrics and interpretation of the historical comparisons.')
 st.info('These estimates describe potential observing opportunities from historical modeled weather, not measured roof uptime, actual imaging productivity or a rating of any hosting provider.')
 st.subheader('1. Weather and darkness settings')
 st.markdown("""
| Setting | Definition |
|---|---|
| Maximum cloud cover | Maximum modeled total cloud cover percentage allowed for an eligible hourly sample. A lower limit is stricter. |
| Common maximum gust | Maximum modeled wind gust at 10 m above ground, in mph. The source values in km/h are converted to mph. This is not an observatory roof policy. |
| Individual observatory gust limits | Optional user-entered gust limits that replace the common limit for the selected sites. |
| Maximum relative humidity | Maximum modeled relative humidity at 2 m above ground. A setting of 100% disables this filter. Humidity is not a direct measurement or prediction of condensation or dew on equipment. |
| Sun below horizon | Solar altitude at or below the negative of the chosen angle: 0° horizon, 6° civil, 12° nautical, 18° astronomical darkness. |
| Moon ignored | No lunar-position restriction. This is an upper bound on weather-based opportunities, not a guarantee of useful narrowband imaging. |
| Moon below horizon | Calculated topocentric geometric lunar altitude must be strictly below 0°. No partial illumination, angular separation or terrain-horizon correction is applied. |
""")
 st.subheader('2. Cloud-only weather metrics')
 st.markdown("""
A site night is grouped from local noon to the following local noon and labeled by the date of its starting noon. The clear fraction uses the weather dataset's nighttime flag, rather than the user-selected solar darkness threshold.

| Metric | Definition |
|---|---|
| Clear nights | At least 80% of nighttime samples satisfy the selected cloud limit. |
| Mostly clear nights | At least 30% but less than 80% of nighttime samples satisfy the cloud limit. |
| Qualifying nights | At least 30% of nighttime samples satisfy the cloud limit; includes clear and mostly clear nights. |
| Clear dark hours | Count of hourly samples meeting the selected solar darkness and cloud limits. Wind, humidity and Moon restrictions are not applied. |

**Why can 2+ hour nights exceed qualifying nights?** The definitions are independent. A ten-hour night with just two consecutive eligible imaging samples can qualify for a two-hour imaging window but have only 20% clear nighttime samples, below the 30% qualifying-night threshold.
""")
 st.subheader('3. Imaging suitability')
 st.markdown("""
Imaging uses site-local nights without restrictions from the observer's home time zone or home observing hours. Eligible samples meet all selected cloud, gust, humidity, solar darkness and imaging Moon criteria.

| Metric | Definition |
|---|---|
| Usable dark hours / Imaging hours | Total count of eligible imaging samples, including isolated samples. |
| 2+, 4+, 6+ and 8+ hour nights | Number of site nights containing at least the indicated number of consecutive eligible hourly samples. Each night is counted at most once per threshold. The categories overlap; an eight-hour night also counts in the shorter categories. |
""")
 st.subheader('4. EAA suitability')
 st.markdown("""
EAA uses the observer's home time zone (including daylight-saving transitions) and the selected home-time interval, while evaluating weather and darkness at the remote observatory. The start is inclusive and the finish exclusive. 24:00 means midnight; a single interval cannot wrap across midnight.

| Metric | Definition |
|---|---|
| Minimum continuous EAA window | Minimum number of consecutive eligible hourly samples within one home calendar day. |
| Potential EAA days | Number of home calendar days with at least one window meeting the selected minimum duration. Multiple windows on one day count as one day. |
| Eligible EAA hours | All hourly samples meeting EAA weather, darkness, Moon and home-time criteria, even on days without a sufficiently long continuous window. |
| 1+ / 2+ hour EAA days | Summary and duration-sensitivity comparisons explicitly evaluate one- and two-sample minimum windows, independent of the sidebar minimum duration. |

Imaging and EAA have separate Moon policies. EAA duration changes the day count, not the eligible-hour count.
""")
 st.subheader('5. Periods, averages and comparisons')
 st.markdown("""
| Term | Definition |
|---|---|
| Complete years | Selectable complete calendar years within the common downloaded data coverage. |
| Matched year-to-date | Compares January 1 through the same selected month/day in each year, subject to common coverage and an end-of-data safety margin for partial years. The year 2000 is only a date-selection template. |
| Annual average | Mean of yearly results for the selected years or matched partial-year periods; not an extrapolation to a complete year. |
| Monthly average | Monthly opportunity counts divided by the number of selected years. A cutoff month can be partial. |
| Annual reliability | Historical year-by-year counts using the selected criteria; not a probability or forecast. |
| Relative to reference | Site metric divided by the reference site's corresponding metric, multiplied by 100. Undefined when the reference value is zero. |
| Days with either site | Home calendar days on which at least one site in the pair has a qualifying EAA window, averaged across selected years. |
| Days with both sites | Home calendar days on which each site has a qualifying EAA window. The windows need not overlap in clock time. |
| Sensitivity | Recalculates imaging metrics across cloud and common gust thresholds, or humidity thresholds. Cloud/gust sweeps use common gust limits instead of site overrides; humidity sweeps retain the selected site gust limits. EAA duration comparisons retain other selected EAA criteria. |
| EAA Time Comparison | Compares selected home finish times under both Moon policies, holding other EAA criteria fixed. |

Site-night statistics and home-calendar EAA statistics use their respective date groupings. Incomplete edge groups are excluded; hourly counts and averages may be rounded for display.
""")
 st.subheader('6. Hosting economics')
 st.markdown("""
| Metric | Definition |
|---|---|
| Annual hosting | User-entered monthly hosting estimate in USD multiplied by 12. Zero means no estimate supplied. |
| Period hosting | Annual estimate for complete years; prorated using the average fraction of calendar days included for matched year-to-date comparisons. |
| Cost / imaging hour | Period hosting divided by average usable imaging hours. |
| Cost / EAA day | Period hosting divided by average potential EAA days using the selected minimum duration. |
| Cost / EAA hour | Period hosting divided by average eligible EAA hours. |

Costs are user estimates, not published provider pricing. Ratios are undefined when costs are not supplied or the corresponding opportunity count is zero.
""")
 st.subheader('7. Data sources and limitations')
 st.markdown("""
- Historical hourly modeled weather is supplied by [Open-Meteo](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Model grid coordinates and elevation can differ from the requested observatory coordinates and actual pier location.
- Solar altitude is estimated using a NOAA fractional-year approximation. Lunar altitude uses Swiss Ephemeris with the Moshier calculation mode and topocentric coordinates. Both are evaluated at the midpoint of each hourly interval.
- Consecutive eligible hourly samples approximate an observing window; conditions between samples are not resolved. These counts do not guarantee uninterrupted clear skies or usable exposures.
- The model does not evaluate target altitude, light pollution, seeing, transparency, smoke, equipment downtime, roof-opening decisions or actual observing productivity. Modeled humidity is not a direct dew prediction.
- Historical variability does not establish the cause of weather changes or predict future observing conditions.
- The source and issue tracker are available on [GitHub](https://github.com/sanjeevajoshi-del/observatory-analysis).
""")
with all_tabs[0]:
 st.header('Quick Start')
 st.markdown("Compare remote observatories worldwide using historical weather and your own observing preferences.")
 st.subheader('Get started in four steps')
 st.markdown("""
1. **Select your home time zone** in the sidebar. Choose a nearby city in your time zone; daylight saving is handled automatically.
2. **Choose continents and observatories**, or leave both filters empty to compare all installed locations.
3. **Choose the analysis period.** Select complete years or matched year-to-date and one or more years.
4. **Open Summary.** Results recalculate automatically when settings change; no Run button is needed.
""")
 st.subheader('Fine-tune your comparison')
 st.markdown("""
- **Common weather criteria:** maximum cloud cover, wind gusts, optional individual site gust limits, relative humidity (100% = off), and Sun below horizon (18° astronomical, 12° nautical).
- **Imaging preferences:** choose Moon ignored or Moon below horizon for overnight imaging, without a home-time restriction.
- **EAA preferences:** choose your local observing hours, minimum consecutive hourly samples, and separate EAA Moon policy.

Start with the defaults, then adjust one setting at a time. Settings and cost estimates are private to your current app session. Reset to defaults restores the initial settings.
""")
 st.subheader('Where to look')
 st.markdown("""
| Tab | Purpose |
|---|---|
| Summary | Overall comparisons and reference-site ratios |
| Weather | Monthly historical weather patterns |
| EAA | Live observing opportunities during your home hours |
| Imaging | Overnight usable hours and continuous windows |
| Sensitivity | Compare cloud, wind, humidity and EAA duration thresholds |
| Annual reliability | Year-to-year variation |
| Site combinations | Opportunities across pairs of observatories |
| Economics | Compare costs using your own USD hosting estimates |
| EAA Time Comparison | Compare evening finish times and Moon policies |
| Observatory Directory | Maps, coordinates and official websites |
| Definitions | Metric definitions, methodology and limitations |
""")
 st.info('Historical modeled weather is not actual roof uptime or measured observing productivity. Hourly samples approximate continuous windows. Humidity does not directly predict dew. Moon ignored is a weather-only upper bound, not guaranteed narrowband suitability. Coordinates are approximate.')
 st.caption('Weather data: Open-Meteo (CC BY 4.0). Meridian Astro Systems — Community Beta.')
# Render economics before summary so costs are available regardless of visible tab.
with tabs[7]:
 st.header('Hosting economics');st.caption('Enter your estimated monthly hosting costs in USD. Zero means not supplied. Matched YTD costs are prorated by calendar days, not actual billing.')
 costs={s:st.number_input(f'{name(s)}: monthly hosting (USD)',min_value=0.,value=float(c.get('costs',{}).get(s,0)),key='cost_'+s,step=10.) for s in order};c['costs']={**c.get('costs',{}),**costs}
 econ=a[['eaa_days','eaa_hours','wind_limited_dark_hours']].copy();econ['annual_cost']=[costs[s]*12 if costs[s]>0 else float('nan') for s in order]
 factor=1.
 if c['ytd']:factor=sum((datetime.date(y,c['ytd'][0],min(c['ytd'][1],calendar.monthrange(y,c['ytd'][0])[1]))-datetime.date(y,1,1)).days/ (366 if calendar.isleap(y) else 365)+1/(366 if calendar.isleap(y) else 365) for y in years)/len(years)
 econ['period_cost']=econ.annual_cost*factor
 for col,den in [('cost_per_potential_day','eaa_days'),('cost_per_imaging_hour','wind_limited_dark_hours'),('cost_per_eaa_hour','eaa_hours')]:econ[col]=econ.period_cost/econ[den].replace(0,float('nan'))
 ec=econ[['annual_cost','period_cost','cost_per_imaging_hour','cost_per_potential_day','cost_per_eaa_hour']];table(ec)
with tabs[0]:
 st.header('Comparison summary');st.caption('Imaging ignores home time and follows its own Moon policy. EAA follows selected home hours and EAA Moon policy. Both apply selected humidity limit. Qualifying weather nights and clear dark hours remain cloud-only.')
 imaging=a[['qualifying_nights','wind_limited_dark_hours']].join(im[[f'nights_{h}h' for h in [2,4,6,8]]]);st.subheader('Imaging suitability');table(imaging,best=True)
 st.subheader('EAA suitability');eaa=more['eaa_duration'].pivot(index='site',columns='duration',values='eaa_days').reindex(order).rename(columns={1:'1+ hour EAA days',2:'2+ hour EAA days'});eaa['Eligible EAA hours']=a.eaa_hours;table(eaa,best=True)
 st.caption('EAA table uses the selected Moon policy. Calculate both policies in EAA Time Comparison, or use the button below.')
 if st.button('Compare Moon-down and Moon-ignored EAA'):
  parts=[]
  for policy in ['ignore','down']:
   z=calculate({**cfg,'moon':policy,'duration':2},files)['annual'].groupby('site').eaa_days.mean();parts.append(z.rename('2+ hour days: '+policy))
  st.session_state['moon_comparison']=(cfg.copy(),pd.concat(parts,axis=1))
 if 'moon_comparison' in st.session_state:
  mc,md=st.session_state['moon_comparison']
  if mc==cfg:table(md.reindex(order),best=True);r['moon_comparison']=md.reset_index()
 ref=st.selectbox('Reference observatory',order,index=0,format_func=name);st.subheader('Relative to '+name(ref));rel=imaging.join(a[['eaa_days','eaa_hours']]);rel=rel.div(rel.loc[ref].replace(0,float('nan')))*100;rel.columns=[LABELS.get(x,x)+' (%)' for x in rel.columns];table(rel);st.caption('100% = selected reference; undefined when reference has zero opportunities.')
 st.subheader('Economics');st.caption('Enter your estimated hosting costs in the Economics tab to populate this comparison.')
 if ec.annual_cost.notna().any():table(ec.loc[ec.annual_cost.notna()])
 summary=imaging.join(a[['eaa_days','eaa_hours']]).join(ec);r['comparison_summary']=summary.reset_index()
 if advanced:st.download_button('Export comparison summary',summary.to_csv(),file_name='comparison_summary.csv')
with tabs[1]:
 table(a);chart(m,'qualifying_nights','Qualifying nights per month');chart(m,'clear_dark_hours','Clear dark hours per month')
with tabs[2]:
 st.header('EAA suitability');st.caption(f'Potential days require {cfg["duration"]} consecutive qualifying hourly samples; eligible hours include all qualifying samples in your home window.')
 table(a[['eaa_days','eaa_hours']],best=True);chart(m,'eaa_days','Potential EAA days per month');chart(m,'eaa_hours','Eligible EAA hours per month')
with tabs[3]:
 st.header('Unrestricted imaging productivity');st.caption('Selected cloud, gust, humidity, darkness and imaging Moon criteria; no home time restriction. Counts of nights with consecutive qualifying hourly samples.');table(im,best=True);chart(more['imaging_monthly'],'hours','Usable imaging hours per month');metric=st.selectbox('Minimum consecutive hours',[2,4,6,8],index=1);chart(more['imaging_monthly'],f'nights_{metric}h',f'Nights with {metric}+ consecutive hours')
with tabs[4]:
 st.header('Sensitivity to weather and session length');st.caption('Cloud and wind sweeps use common limits for all sites, regardless of individual site overrides. EAA duration uses selected limits.')
 ss=more['imaging_sensitivity'];l,b=st.columns(2)
 metric=l.selectbox('Imaging metric',['hours','nights_2h','nights_4h','nights_6h','nights_8h'],index=2,format_func=lambda k:LABELS[k]);gust=b.selectbox('Gust limit (mph)',sorted(ss.gust.unique()),index=list(sorted(ss.gust.unique())).index(20))
 def sweep(data,x,unit):
  pivot=data.pivot(index='site',columns=x,values=metric);pivot.columns=[f'{v:g}{unit}' for v in pivot.columns];table(pivot,best=True)
  d=data.copy();d.site=d.site.map(name);line_chart(d,alt.X(x+':Q',title=LABELS[x]),metric,LABELS[x]+' sensitivity',['site',x,alt.Tooltip(metric+':Q',format=',.0f')])
 st.subheader('Cloud threshold comparison');sweep(ss[ss.gust==gust],'cloud','%');cloud=st.selectbox('Cloud limit (%)',sorted(ss.cloud.unique()),index=list(sorted(ss.cloud.unique())).index(12.5));st.subheader('Wind gust threshold comparison');sweep(ss[ss.cloud==cloud],'gust',' mph');st.subheader('Humidity threshold comparison');st.caption('Uses selected cloud, site gust and imaging Moon limits; 100% = unrestricted. Humidity is not a direct dew or roof-closure prediction.');sweep(more['humidity_sensitivity'],'humidity','%');st.subheader('EAA session duration');table(eaa.drop(columns='Eligible EAA hours'),best=True)
with tabs[5]:
 st.header('Year-by-year reliability');st.caption('Selected years, same criteria and matched cutoff if selected. Select multiple years in the sidebar for trends.')
 for metric in ['qualifying_nights','wind_limited_dark_hours','eaa_days']:chart(r['annual'],metric,LABELS[metric]+' by year',False)
 table(r['annual']);chart(more['imaging_annual'],'nights_4h','Four-hour imaging nights by year',False)
with tabs[6]:
 table(r['pairs']);st.caption('Unique home calendar days, averaged across selected years.')
with tabs[8]:
 st.header('Impact of extending your observing hours')
 st.caption('Compare potential EAA days and eligible hours at different finish times in your home time zone, with and without Moon restrictions. Other EAA criteria remain unchanged.')
 options=list(range(cfg['start']+1,25)); defaults=[h for h in [cfg['end'],min(cfg['end']+1,24),min(cfg['end']+2,24)] if h in options]
 ends=st.multiselect('Compare finish times',options,default=sorted(set(defaults)),format_func=lambda h:f'{h:02}:00' if h<24 else '24:00 (midnight)')
 scenario_cfg={**cfg,'comparison_ends':sorted(ends)}
 if st.button('Calculate time comparisons',disabled=not ends):
  with st.spinner('Calculating scenarios'):
   rows=[];months=[]
   for policy in ['ignore','down']:
    for end in sorted(ends):
     z=calculate({**cfg,'end':end,'moon':policy},files); aa=z['annual'].groupby('site',as_index=False)[['eaa_days','eaa_hours']].mean();aa['finish']=end;aa['moon']=policy;rows.append(aa);mm=z['monthly'].copy();mm['finish']=end;mm['moon']=policy;months.append(mm)
   st.session_state['scenario_result']={'scenarios':pd.concat(rows,ignore_index=True),'scenario_monthly':pd.concat(months,ignore_index=True)};st.session_state['scenario_config']=(scenario_cfg,files)
 if 'scenario_result' in st.session_state:
  if st.session_state.get('scenario_config')!=(scenario_cfg,files):st.warning('Criteria changed; recalculate before using these results.')
  else:
   result=st.session_state['scenario_result'];r.update(result)
   for policy,label in [('ignore','Moon ignored'),('down','Moon below horizon')]:
    st.subheader(label)
    for metric in ['eaa_days','eaa_hours']:
     st.caption(LABELS[metric]); pivot=result['scenarios'].query('moon == @policy').pivot(index='site',columns='finish',values=metric);pivot.columns=[f'{h:02}:00' for h in pivot.columns];table(pivot,best=True)
   if advanced:st.download_button('Export scenarios',result['scenarios'].to_csv(index=False),file_name='scenarios.csv')

with tabs[9]:
 st.header('Observatory directory')
 st.caption('Map pins use the requested weather-analysis coordinates; approximate site locations, not surveyed pier positions. Additional site coordinates are approximate; directory includes sites without downloaded data. No advertised pricing or sky-quality claims included.')
 points=pd.DataFrame([{'latitude':v['latitude'],'longitude':v['longitude'],'Observatory':v['name']} for v in OBSERVATORIES.values()])
 st.map(points,latitude='latitude',longitude='longitude',zoom=1)
 for site in OBSERVATORIES:
  v=OBSERVATORIES[site];st.subheader(v['name'])
  st.write(f"Analysis location: {v['latitude']:.4f}, {v['longitude']:.4f}")
  left,right=st.columns(2)
  left.markdown(f"[Official website]({v['website']})");st.caption(v['continent']+' | '+('Weather data installed' if site in available else 'Weather data not installed'))
  if v.get('coordinate_source'):st.markdown(f"[Location source]({v['coordinate_source']})")
  right.markdown(f"[Google Maps](https://www.google.com/maps/search/?api=1&query={v['latitude']},{v['longitude']})")

st.markdown('---')
st.markdown('[Source code and AGPL-3.0 license](https://github.com/sanjeevajoshi-del/observatory-analysis) · [Feedback and issues](https://github.com/sanjeevajoshi-del/observatory-analysis/issues)')
st.caption('Meridian Astro Systems · Historical modeled weather, not actual roof openings. Weather data: [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Coordinates are approximate.')
