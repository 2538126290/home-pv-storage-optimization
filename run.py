"""Reproduce capacity planning, two forecast benchmarks, and closed-loop dispatch."""
from pathlib import Path
import argparse
import json
import logging
import os
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
import numpy as np
import pandas as pd
pd.options.future.infer_string = False
from inputs import inputs
from planning import optimize
from economics import bill
from forecast import forecast
from control import simulate_dispatch
from charts import charts
from dashboard import create_dashboard

ROOT=Path(__file__).resolve().parent

def validate_config(c):
    a,b=c["monthly_tier_limits_kwh"]
    tariffs=c["tariffs_yuan_kwh"]
    if not 0<a<b or len(tariffs)!=3 or not 0<tariffs[0]<=tariffs[1]<=tariffs[2]:
        raise ValueError("Require increasing positive monthly thresholds and nondecreasing tariffs")
    if not all(0<=price<min(tariffs) for price in [c["export_yuan_kwh"],*c["sensitivity_export_prices"]]):
        raise ValueError("Export price must be below every purchase tariff to avoid grid arbitrage")
    if not (0<c["battery_efficiency"]<=1 and c["battery_duration_h"]>0 and
            c["pv_max_kw"]>0 and c["battery_max_kwh"]>=0 and c["annual_load_kwh"]>0):
        raise ValueError("Invalid load, capacity or battery parameters")
    if not (0<=c["roof_tilt_deg"]<=90 and 0<=c["roof_azimuth_deg"]<=360):
        raise ValueError("Roof tilt/azimuth out of range")
    if c["discount_rate"]<0 or min(c["pv_life_years"],c["battery_life_years"])<=0:
        raise ValueError("Invalid economic evaluation horizon")
    if min(c["pv_capex_yuan_kw"],c["battery_capex_yuan_kwh"],c["sensitivity_battery_yuan_kwh"],
           *c["sensitivity_battery_prices"])<0:
        raise ValueError("Capital costs must be nonnegative")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT/"config.json")
    parser.add_argument("--load-csv", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT/"results")
    args=parser.parse_args()
    config=json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    output=args.output
    output.mkdir(parents=True,exist_ok=True)
    load_path=args.load_csv
    if load_path is None and (ROOT/"data/load.csv").exists():
        load_path=ROOT/"data/load.csv"
    (output/"run_config.json").write_text(json.dumps(config,indent=2),encoding="utf-8")
    df=inputs(config,load_path)
    df.to_csv(output/"hourly_inputs.csv",index_label="local_time")
    baseline=bill(df.load_kw,config)
    price=config["battery_capex_yuan_kwh"]
    cheap_price=config["sensitivity_battery_yuan_kwh"]
    base=dict(scenario="grid_only",battery_cost_yuan_kwh=price,
              export_yuan_kwh=config["export_yuan_kwh"],pv_kw=0,battery_kwh=0,battery_kw=0,
              capex_yuan=0,grid_bill_yuan=baseline,export_revenue_yuan=0,om_yuan=0,saving_yuan_year=0,
              annualized_cost_yuan=baseline,simple_payback_year=None,discounted_payback_year=None,
              npv_yuan=0,import_kwh=float(df.load_kw.sum()),export_kwh=0,pv_kwh=0,
              curtailment_kwh=0,grid_buy_reduction_pct=0,pv_not_exported_pct=None,
              battery_discharge_kwh=0,equivalent_full_cycles=0,max_balance_error_kw=0)
    print("Running whole-year capacity cases",flush=True)
    pv=optimize(df,"pv_only",False,price,config)
    joint=optimize(df,"joint",True,price,config,output/"dispatch.csv")
    cheap=optimize(df,"cheap_battery",True,cheap_price,config,output/"dispatch_cheap_battery.csv")
    scenarios=[base,pv,joint,cheap]
    pd.DataFrame(scenarios).to_csv(output/"scenarios.csv",index=False)
    battery_prices=sorted(set([price,cheap_price,*config["sensitivity_battery_prices"]]))
    battery_sensitivity=[]
    already={price:joint,cheap_price:cheap}
    for cost in battery_prices:
        battery_sensitivity.append(already[cost] if cost in already else
            optimize(df,f"battery_{cost}",True,cost,config))
    pd.DataFrame(battery_sensitivity).to_csv(output/"battery_sensitivity.csv",index=False)
    export_sensitivity=[]
    for export in sorted(set(config["sensitivity_export_prices"]+[config["export_yuan_kwh"]])):
        export_sensitivity.append(joint if export==config["export_yuan_kwh"] else
            optimize(df,f"export_{export}",True,price,config,export_price=export))
    pd.DataFrame(export_sensitivity).to_csv(output/"export_sensitivity.csv",index=False)
    horizontal=df.copy()
    horizontal["pv_pu"]=df.horizontal_proxy_pu
    proxy=optimize(horizontal,"horizontal_proxy",True,price,config)
    pd.DataFrame([proxy,joint]).to_csv(output/"pv_model_sensitivity.csv",index=False)
    print("Running both day-ahead forecast benchmarks",flush=True)
    import tensorflow as tf
    tf.config.threading.set_intra_op_parallelism_threads(2)
    tf.config.threading.set_inter_op_parallelism_threads(2)
    metrics,split,pred=forecast(df.load_kw,output,config["seed"])
    measured=pd.read_csv(ROOT/"data/uci_household_2008_hourly.csv",index_col="local_time",parse_dates=True)
    measured_metrics,measured_split,_=forecast(measured.load_kw,output/"uci",config["seed"],measured.valid_minutes)
    print("Simulating realized day-ahead control",flush=True)
    controls=simulate_dispatch(df,pred,config,output)
    charts(output,scenarios,metrics,measured_metrics,battery_sensitivity,controls)
    summary=dict(load_source="user hourly load" if load_path else "synthetic household load",
                 annual_load_kwh=float(df.load_kw.sum()),
                 annual_ghi_kwh_m2=float(df.ghi_wh_m2.sum()/1000),
                 annual_poa_kwh_m2=float(df.poa_w_m2.sum()/1000),
                 annual_pv_yield_kwh_kw=float(df.pv_pu.sum()),
                 horizontal_proxy_yield_kwh_kw=float(df.horizontal_proxy_pu.sum()),
                 scenarios=scenarios,battery_sensitivity=battery_sensitivity,
                 export_sensitivity=export_sensitivity,pv_proxy_scenario=proxy,
                 forecast_metrics=metrics,forecast_split=split,
                 measured_forecast_metrics=measured_metrics,measured_forecast_split=measured_split,
                 control_metrics=controls)
    (output/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False),encoding="utf-8")
    create_dashboard(output)
    print(json.dumps(summary,indent=2))

if __name__=="__main__":
    logging.basicConfig(level=logging.WARNING)
    main()
