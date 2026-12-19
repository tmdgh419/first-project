# 사용자 보고서(코스닥_하락국면예측_현금비중규칙)의 수치를 원자료로 독립 재계산한다.
# 실행: kosdaq_drawdown 폴더에서 python verification/verify_user_report.py
import pandas as pd, numpy as np, glob, warnings; warnings.filterwarnings('ignore')
R='data/raw/'
mk=pd.read_csv(R+'ecos_kosdaq_market_daily.csv',parse_dates=['date']).set_index('date')
rt=pd.read_csv(R+'ecos_rates_fx_daily.csv',parse_dates=['date']).set_index('date')
d=mk.join(rt,how='left').ffill()
c=d.kosdaq_ecos
# weekly: last trading day of each week
wk=d.groupby(d.index.to_period('W-SUN')).tail(1)
wk=wk[(wk.index>='2010-02-05')&(wk.index<='2026-11-20')]
print('weeks',len(wk),wk.index.min().date(),wk.index.max().date())
pos=d.index.get_indexer(wk.index); cv=c.values
yd=np.array([cv[p+1:p+21].min()/cv[p]-1 for p in pos])
wc=d.groupby(d.index.to_period('W-SUN')).tail(1).kosdaq_ecos
wpos=wc.index.get_indexer(wk.index); wv=wc.values
yw=np.array([wv[p+1:p+5].min()/wv[p]-1 for p in wpos])
tr=wk.index<'2022-01-01'
for name,y in [('weekly-close (their def)',yw),('daily 20d (spec)',yd)]:
  for thr in [-0.03,-0.05,-0.10]:
    b=(y<=thr)
    print(f'{name:26s} thr {thr:+.2f}: all {b.mean():.4f} ({b.sum()}/{len(b)}) train {b[tr].mean():.4f} ({b[tr].sum()}/{tr.sum()}) test {b[~tr].mean():.4f} ({b[~tr].sum()}/{(~tr).sum()})')
p=(yw<=-0.05)[~tr].mean(); print('climatology Brier with realized test rate', p*(1-p))
# features
ts=d.ktb10y-d.ktb3y; cs=d.corp3y_aa-d.ktb3y
ma=c/c.rolling(20).mean()-1; r20=np.log(c/c.shift(20)); fx=np.log(d.usdkrw/d.usdkrw.shift(20))
ff=d.foreign_netbuy.rolling(20).sum()/d.kosdaq_value.rolling(20).sum()
cr=pd.read_excel(R+'user_upload/freesis_credit_balance.xlsx',header=None,skiprows=4)[[0,3]]; cr.columns=['date','m']
cr['date']=pd.to_datetime(cr.date); cr['m']=cr.m.astype(str).str.replace(',','').astype(float); cr=cr.set_index('date').sort_index().m
crd=cr.reindex(d.index).ffill().shift(1); mg=np.log(crd/crd.shift(20))
mg_w=np.log(cr/cr.shift(20))
print('margin raw 20d log chg min', mg_w.min(), mg_w.idxmin().date(), ' 4w simple pct min', (cr/cr.shift(20)-1).min())
print(cr.loc['2020-02-20':'2020-04-10'].iloc[::5])
u=pd.read_excel(R+'user_upload/kosdaq_vix_daily_data.xlsx',parse_dates=['Date']).set_index('Date').VIX
vix=pd.merge_asof(pd.DataFrame(index=wk.index).reset_index().rename(columns={'date':'t'}),u.reset_index().rename(columns={'Date':'us'}),left_on='t',right_on='us',allow_exact_matches=False).set_index('t').VIX
X=pd.DataFrame({'term':ts,'credit':cs,'fx20':fx,'foreign_ratio':ff,'margin20':mg,'ma20gap':ma,'ret20':r20,'kosdaq':c,'cd91':d.cd91}).loc[wk.index]
X['vix']=vix.values
print(X.agg(['mean','std','min','max']).T.round(4).to_string())
# backtest buy&hold and static 70/30, weeks in test
wr=wc.pct_change().shift(-1)  # return from t to next week
T=wk.index[~tr]
r=wr.loc[T]; cdw=(d.cd91.loc[T]/100/52)
print('test weeks', len(T), T[0].date(), T[-1].date(), 'B&H cum', (1+r).prod()-1)
st=0.7*r+0.3*cdw; print('static 70/30 cum', (1+st).prod()-1)
def mdd(x): w=(1+x).cumprod(); return (w/w.cummax()-1).min()
def sh(x): ex=x-cdw; return ex.mean()/x.std()*np.sqrt(52)
print('B&H mdd', mdd(r), 'sharpe', sh(r), '| static mdd', mdd(st), 'sharpe', sh(st))
for w in [0.6,0.5]:
  s2=w*r+(1-w)*cdw; print(f'static {int(w*100)}/{int((1-w)*100)}', (1+s2).prod()-1, mdd(s2))
