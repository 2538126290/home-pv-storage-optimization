from pathlib import Path
import os
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
import json
import numpy as np
import pandas as pd
pd.options.future.infer_string = False
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pypsa

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
C = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 140})
COLORS = ["#34699a", "#e6a23c", "#2a9d8f", "#6c63a9"]

def annuity(rate, years):
    return rate / (1 - (1 + rate) ** -years) if rate else 1 / years

def inputs():
    parts = []
    for path in sorted(DATA.glob("nasa_*.json")):
        raw = json.loads(path.read_text())["properties"]["parameter"]
        part = pd.DataFrame(raw)
        part.index = pd.to_datetime(part.index, format="%Y%m%d%H")
        parts.append(part)
    df = pd.concat(parts).sort_index()
    df.index += pd.Timedelta(hours=8)
    df = df.loc["2023-01-01":"2023-12-31 23:00"].copy()
    assert len(df) == 8760 and not df.index.has_duplicates
    assert (df > -999).all().all()
    df.columns = ["ghi_wh_m2", "temperature_c"]
    h = df.index.hour.to_numpy()
    dow = df.index.dayofweek.to_numpy()
    t = df.temperature_c.to_numpy()
    rng = np.random.default_rng(C["seed"])
    # Illustrative household with morning and evening peaks, weekend and seasonal effects.
    daily = rng.lognormal(mean=-0.02, sigma=0.15, size=365).repeat(24)
    profile = (0.14 + 0.43*np.exp(-((h-7.5)/2.0)**2)
               + 0.91*np.exp(-((h-19.5)/3.0)**2)
               + 0.12*np.exp(-((h-13)/3.5)**2))
    climate = .015*np.maximum(t-25,0) + .008*np.maximum(5-t,0)
    load = np.maximum(.06, (profile+climate)*(1+.16*(dow>=5))*daily
                      + rng.normal(0,.07,len(h)))
    measured = DATA / "load.csv"
    if measured.exists():
        series = pd.read_csv(measured, index_col="local_time", parse_dates=True)["load_kw"]
        if not series.index.equals(df.index) or not np.isfinite(series).all() or (series < 0).any():
            raise ValueError("load.csv must have 8760 local hourly nonnegative values in time order")
        if series.sum() <= 0:
            raise ValueError("annual load must be positive")
        df["load_kw"] = series
    else:
        df["load_kw"] = load * C["annual_load_kwh"] / load.sum()
    # Horizontal irradiance proxy for roof-plane irradiation; aggregate derating.
    df["pv_pu"] = np.clip(df.ghi_wh_m2 / 1000 * C["pv_derating"], 0, 1)
    df.to_csv(OUT/"hourly_inputs.csv", index_label="local_time")
    return df

def bill(imports):
    totals = imports.groupby(imports.index.to_period("M")).sum()
    a, b = C["monthly_tier_limits_kwh"]
    p, q, r = C["tariffs_yuan_kwh"]
    return float((np.minimum(totals,a)*p + np.minimum(np.maximum(totals-a,0),b-a)*q
                  + np.maximum(totals-b,0)*r).sum())

def optimize(df, label, battery_allowed, battery_cost, pv_cost=None):
    pv_cost = C["pv_capex_yuan_kw"] if pv_cost is None else pv_cost
    n = pypsa.Network()
    n.set_snapshots(df.index)
    n.add("Bus", "house", carrier="AC")
    n.add("Carrier", "AC")
    n.add("Load", "household", bus="house", p_set=df.load_kw)
    n.add("Generator", "pv", bus="house", p_nom_extendable=True,
          p_nom_max=C["pv_max_kw"], p_max_pu=df.pv_pu,
          capital_cost=pv_cost*(annuity(C["discount_rate"],C["pv_life_years"])+C["pv_om_fraction"]))
    for i, tariff in enumerate(C["tariffs_yuan_kwh"]):
        n.add("Generator", f"grid_{i}", bus="house", p_nom=100,
              marginal_cost=tariff)
    n.add("Generator", "export", bus="house", p_nom=100,
          p_min_pu=-1, p_max_pu=0, marginal_cost=C["export_yuan_kwh"])
    hours = C["battery_duration_h"]
    n.add("StorageUnit", "battery", bus="house", p_nom_extendable=True,
          p_nom_max=C["battery_max_kwh"]/hours if battery_allowed else 0,
          max_hours=hours, efficiency_store=C["battery_efficiency"],
          efficiency_dispatch=C["battery_efficiency"], cyclic_state_of_charge=True,
          capital_cost=battery_cost*hours*(annuity(C["discount_rate"],C["battery_life_years"])+C["battery_om_fraction"]))
    def monthly_limits(net, snapshots):
        p = net.model.variables["Generator-p"]
        a, b = C["monthly_tier_limits_kwh"]
        for month in range(1,13):
            ts = snapshots[snapshots.month==month]
            for i, limit in enumerate([a,b-a]):
                net.model.add_constraints(p.sel(name=f"grid_{i}",snapshot=ts).sum() <= limit,
                                          name=f"tier_{i}_{month}")
    status, cond = n.optimize(solver_name="highs", extra_functionality=monthly_limits,
                              solver_options={"log_to_console":False})
    if (status,cond) != ("ok","optimal"):
        raise RuntimeError((status,cond))
    gen = n.generators_t.p
    charge = n.storage_units_t.p_store.battery
    discharge = n.storage_units_t.p_dispatch.battery
    imports = gen[[f"grid_{i}" for i in range(3)]].sum(axis=1)
    exports = -gen.export
    pv = float(n.generators.at["pv","p_nom_opt"])
    energy = max(0.0, float(n.storage_units.at["battery","p_nom_opt"])*hours)
    soc = n.storage_units_t.state_of_charge.battery
    balance = gen.pv + imports + discharge - df.load_kw - charge - exports
    assert balance.abs().max() < 1e-5
    assert soc.min() >= -1e-5 and soc.max() <= energy+1e-5
    assert abs(bill(imports) - sum(gen[f"grid_{i}"].sum()*p for i,p in enumerate(C["tariffs_yuan_kwh"]))) < 1e-4
    capital = pv*pv_cost + energy*battery_cost
    om = pv*pv_cost*C["pv_om_fraction"] + energy*battery_cost*C["battery_om_fraction"]
    grid_bill = bill(imports)
    revenue = exports.sum()*C["export_yuan_kwh"]
    saving = bill(df.load_kw)-grid_bill+revenue-om
    payback = capital/saving if saving > 0 and capital > 0 else None
    # 20-year constant annual energy benefit; battery replaced at year 10 if installed.
    horizon = C["pv_life_years"]
    rate = C["discount_rate"]
    replacement = sum(energy*battery_cost/(1+rate)**year
                      for year in range(C["battery_life_years"],horizon,C["battery_life_years"]))
    npv = -capital-replacement+sum(saving/(1+rate)**year for year in range(1,horizon+1))
    dispatch = pd.DataFrame(dict(load_kw=df.load_kw,pv_kw=gen.pv,grid_kw=imports,
                                 export_kw=exports,charge_kw=charge,discharge_kw=discharge,soc_kwh=soc))
    if label in ("joint","cheap_battery"):
        filename = "dispatch.csv" if label == "joint" else "dispatch_cheap_battery.csv"
        dispatch.to_csv(OUT/filename,index_label="local_time")
    return dict(scenario=label,pv_kw=pv,battery_kwh=energy,battery_kw=energy/hours,
                capex_yuan=capital,grid_bill_yuan=grid_bill,export_revenue_yuan=revenue,
                om_yuan=om,saving_yuan_year=saving,annualized_cost_yuan=float(n.objective),
                simple_payback_year=payback,npv_yuan=npv,import_kwh=float(imports.sum()),
                export_kwh=float(exports.sum()),pv_kwh=float(gen.pv.sum()),
                curtailment_kwh=float((df.pv_pu*pv-gen.pv).sum()),max_balance_error_kw=float(balance.abs().max()))

def forecast(df):
    import tensorflow as tf
    tf.keras.utils.set_random_seed(C["seed"])
    tf.config.threading.set_intra_op_parallelism_threads(2)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    daily = df.load_kw.to_numpy().reshape(-1,24)
    # Each target is a complete next day; only seven previous days and known calendar.
    x, y, dates = [], [], []
    for i in range(7,len(daily)):
        week = daily[i-7:i]
        calendar = np.eye(7)[df.index[i*24].dayofweek]
        x.append(np.concatenate([week, np.tile(calendar,(7,1))],axis=1))
        y.append(daily[i])
        dates.append(df.index[i*24])
    x,y = np.asarray(x),np.asarray(y)
    a,b = int(.7*len(x)),int(.85*len(x))
    # Fit scaler using target and history available before validation.
    mean,std = daily[:a+7].mean(),max(daily[:a+7].std(),1e-8)
    x[:,:,:24] = (x[:,:,:24]-mean)/std
    target = (y-mean)/std
    model = tf.keras.Sequential([tf.keras.Input((7,31)),tf.keras.layers.LSTM(32),
                                 tf.keras.layers.Dense(24)])
    model.compile(optimizer="adam",loss="mse")
    hist = model.fit(x[:a],target[:a],validation_data=(x[a:b],target[a:b]),
                     epochs=60,batch_size=32,shuffle=False,verbose=0,
                     callbacks=[tf.keras.callbacks.EarlyStopping(patience=8,restore_best_weights=True)])
    predictions = {"Yesterday":daily[6+b:-1],"Last week":daily[b:len(daily)-7],
                   "LSTM":np.maximum(0,model.predict(x[b:],verbose=0)*std+mean)}
    actual = y[b:]
    rows = []
    for name,pred in predictions.items():
        error=pred-actual
        rows.append(dict(model=name,MAE_kw=float(np.abs(error).mean()),
                         RMSE_kw=float(np.sqrt((error**2).mean())),
                         WAPE_pct=float(np.abs(error).sum()/actual.sum()*100)))
    pd.DataFrame(rows).to_csv(OUT/"forecast_metrics.csv",index=False)
    idx = pd.date_range(dates[b],periods=actual.size,freq="h")
    pred_frame = pd.DataFrame({"Actual":actual.ravel(),**{name:p.ravel() for name,p in predictions.items()}},index=idx)
    pred_frame.to_csv(OUT/"forecast_test.csv",index_label="local_time")
    model.save(OUT/"lstm.keras")
    pd.DataFrame(hist.history).to_csv(OUT/"training_history.csv",index=False)
    return rows,dict(train_days=a,validation_days=b-a,test_days=len(y)-b,
                     validation_start=str(dates[a].date()),test_start=str(dates[b].date()),epochs=len(hist.history["loss"]))

def charts(df, scenarios, metrics):
    d = pd.read_csv(OUT/"dispatch.csv",index_col=0,parse_dates=True)
    day = d.loc["2023-07-15":"2023-07-17"]
    fig,ax=plt.subplots(figsize=(10,3.8))
    for i,key in enumerate(["load_kw","pv_kw","grid_kw","export_kw"]):
        ax.plot(day.index,day[key],label=key.replace("_kw",""),color=COLORS[i])
    ax.set(ylabel="Power (kW)",title="Summer dispatch | 72 hours");ax.legend(ncol=4,frameon=False)
    fig.autofmt_xdate();fig.tight_layout();fig.savefig(OUT/"dispatch.png");plt.close(fig)
    cheap=pd.read_csv(OUT/"dispatch_cheap_battery.csv",index_col=0,parse_dates=True).loc["2023-07-15":"2023-07-17"]
    fig,axes=plt.subplots(2,1,figsize=(10,4.6),sharex=True)
    for i,key in enumerate(["pv_kw","load_kw","charge_kw","discharge_kw"]):
        axes[0].plot(cheap.index,cheap[key],label=key.replace("_kw",""),color=COLORS[i])
    axes[0].set(ylabel="Power (kW)",title="Low battery-cost case | 72-hour dispatch")
    axes[0].legend(ncol=4,frameon=False)
    axes[1].plot(cheap.index,cheap.soc_kwh,color=COLORS[2])
    axes[1].fill_between(cheap.index,0,cheap.soc_kwh,color=COLORS[2],alpha=.18)
    axes[1].set(ylabel="SOC (kWh)")
    fig.autofmt_xdate();fig.tight_layout();fig.savefig(OUT/"storage_dispatch.png");plt.close(fig)
    s=pd.DataFrame(scenarios)
    fig,ax=plt.subplots(figsize=(7.5,4))
    ax.bar(s.scenario,s.annualized_cost_yuan,color=COLORS)
    ax.bar_label(ax.containers[0],fmt="%.0f",padding=3)
    ax.set(ylabel="Annualized cost (CNY/year)",title="Economic scenario comparison")
    ax.set_ylim(0,max(s.annualized_cost_yuan)*1.2);fig.tight_layout();fig.savefig(OUT/"economics.png");plt.close(fig)
    p=pd.read_csv(OUT/"forecast_test.csv",index_col=0,parse_dates=True).iloc[:168]
    fig,ax=plt.subplots(figsize=(10,4))
    for i,key in enumerate(["Actual","Yesterday","LSTM"]):
        ax.plot(p.index,p[key],label=key,color=COLORS[i],alpha=1 if i==0 else .8)
    ax.set(ylabel="Load (kW)",title="First test week | day-ahead forecast")
    ax.legend(ncol=3,frameon=False);fig.autofmt_xdate();fig.tight_layout();fig.savefig(OUT/"prediction.png");plt.close(fig)
    m=pd.DataFrame(metrics)
    fig,ax=plt.subplots(figsize=(6.5,3.6))
    ax.bar(m.model,m.MAE_kw,color=COLORS[:3]);ax.bar_label(ax.containers[0],fmt="%.3f",padding=3)
    ax.set(ylabel="MAE (kW)",title="Held-out test error",ylim=(0,max(m.MAE_kw)*1.2))
    fig.tight_layout();fig.savefig(OUT/"forecast_error.png");plt.close(fig)

def main():
    df=inputs()
    baseline=bill(df.load_kw)
    base=dict(scenario="grid_only",pv_kw=0,battery_kwh=0,battery_kw=0,capex_yuan=0,
              grid_bill_yuan=baseline,export_revenue_yuan=0,om_yuan=0,saving_yuan_year=0,
              annualized_cost_yuan=baseline,simple_payback_year=None,npv_yuan=0,
              import_kwh=float(df.load_kw.sum()),export_kwh=0,pv_kwh=0,curtailment_kwh=0,max_balance_error_kw=0)
    scenarios=[base,optimize(df,"pv_only",False,C["battery_capex_yuan_kwh"]),
               optimize(df,"joint",True,C["battery_capex_yuan_kwh"]),
               optimize(df,"cheap_battery",True,C["sensitivity_battery_yuan_kwh"])]
    pd.DataFrame(scenarios).to_csv(OUT/"scenarios.csv",index=False)
    metrics,split=forecast(df)
    charts(df,scenarios,metrics)
    summary=dict(load_source="user load.csv" if (DATA/"load.csv").exists() else "synthetic household load",annual_load_kwh=float(df.load_kw.sum()),annual_ghi_kwh_m2=float(df.ghi_wh_m2.sum()/1000),
                 annual_pv_yield_kwh_kw=float(df.pv_pu.sum()),scenarios=scenarios,
                 forecast_metrics=metrics,forecast_split=split)
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    main()

