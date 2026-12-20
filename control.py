"""Day-ahead battery planning plus real-time feasibility correction."""
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from economics import tier_charge

def update_soc(net, requested_charge, requested_discharge, soc, capacity, power, eta):
    """net = PV minus household demand. Grid supplies every remaining deficit."""
    charge=min(max(requested_charge,0),max(net,0),power,max(capacity-soc,0)/eta)
    discharge=min(max(requested_discharge,0),max(-net,0),power,max(soc,0)*eta)
    soc=np.clip(soc+eta*charge-discharge/eta,0,capacity)
    residual=net-charge+discharge
    return charge,discharge,float(soc),max(-residual,0),max(residual,0)

def terminal_soc_value(config):
    eta=config["battery_efficiency"]
    # Midpoint of PV charging opportunity cost and retail discharge value.
    return (config["export_yuan_kwh"]/eta+config["tariffs_yuan_kwh"][0]*eta)/2

def plan_day(forecast,pv,soc,monthly_import,capacity,power,config):
    """Solve 24 h LP; charge from predicted PV surplus, discharge against deficit."""
    eta=config["battery_efficiency"]
    surplus=np.maximum(pv-forecast,0)
    deficit=np.maximum(forecast-pv,0)
    a,b=config["monthly_tier_limits_kwh"]
    tier_limits=[max(a-monthly_import,0),max(b-max(monthly_import,a),0),None]
    n=24
    c=np.zeros(3*n+3)
    c[:n]=config["export_yuan_kwh"]+1e-5*np.arange(n)
    c[n:2*n]=1e-5*np.arange(n)
    c[3*n-1]=-terminal_soc_value(config)
    c[3*n:]=config["tariffs_yuan_kwh"]
    A=np.zeros((n+1,3*n+3))
    rhs=np.zeros(n+1)
    for t in range(n):
        A[t,t]=-eta
        A[t,n+t]=1/eta
        A[t,2*n+t]=1
        if t:
            A[t,2*n+t-1]=-1
        else:
            rhs[t]=soc
    A[n,n:2*n]=1
    A[n,3*n:]=1
    rhs[n]=deficit.sum()
    bounds=[(0,min(value,power)) for value in surplus]
    bounds += [(0,min(value,power)) for value in deficit]
    bounds += [(0,capacity)]*n+[(0,value) for value in tier_limits]
    result=linprog(c,A_eq=A,b_eq=rhs,bounds=bounds,method="highs-ds")
    if not result.success:
        # Interior-point is a valid alternate for a degenerate LP basis.
        result=linprog(c,A_eq=A,b_eq=rhs,bounds=bounds,method="highs-ipm")
    if not result.success:
        raise RuntimeError(f"Day-ahead LP failed: {result.message}")
    return result.x[:n],result.x[n:2*n]

def simulate_dispatch(weather, predictions, config, output):
    # Fixed demonstration hardware chosen independently of the test data.
    capacity=config["dispatch_battery_kwh"]
    power=capacity/config["battery_duration_h"]
    pv_kw=config["dispatch_pv_kw"]
    eta=config["battery_efficiency"]
    first, last=predictions.index[0],predictions.index[-1]
    test=weather.loc[first:last]
    if not test.index.equals(predictions.index):
        raise ValueError("Forecast and weather test indexes differ")
    # Warm up common state/first partial month's meter since day 1.
    warmup=weather.loc[first.replace(day=1):first-pd.Timedelta(hours=1)]
    soc=0.0
    month_import=0.0
    for stamp,row in warmup.iterrows():
        _,_,soc,imp,_=update_soc(row.pv_pu*pv_kw-row.load_kw,power,power,soc,capacity,power,eta)
        month_import+=imp
    initial_soc=soc
    initial_month_import=month_import
    results=[]; traces=[]
    for policy in ["Greedy","Yesterday","7-day mean","Ridge","LSTM","Oracle"]:
        soc=initial_soc
        month_import=initial_month_import
        month=first.month
        rows=[]
        for day,daily in test.groupby(test.index.normalize()):
            if day.month!=month:
                month_import=0.0
                month=day.month
            pv=daily.pv_pu.to_numpy()*pv_kw
            actual=daily.load_kw.to_numpy()
            if policy=="Greedy":
                planned_c=np.full(24,power);planned_d=np.full(24,power)
            else:
                predicted=actual if policy=="Oracle" else predictions.loc[daily.index,policy].to_numpy()
                # Solar profile is assumed known to isolate the effect of load forecast error.
                planned_c,planned_d=plan_day(predicted,pv,soc,month_import,capacity,power,config)
            for i,stamp in enumerate(daily.index):
                net=pv[i]-actual[i]
                previous=soc
                c,d,soc,imp,exp=update_soc(net,planned_c[i],planned_d[i],soc,capacity,power,eta)
                cost=float(tier_charge(month_import+imp,config)-tier_charge(month_import,config)
                           -exp*config["export_yuan_kwh"])
                month_import+=imp
                assert abs(net+imp+d-c-exp)<1e-8
                assert abs(soc-previous-c*eta+d/eta)<1e-8
                rows.append(dict(local_time=stamp,policy=policy,load_kw=actual[i],pv_kw=pv[i],
                                 planned_charge_kw=planned_c[i],planned_discharge_kw=planned_d[i],
                                 charge_kw=c,discharge_kw=d,soc_kwh=soc,import_kwh=imp,
                                 export_kwh=exp,net_cost_yuan=cost))
        trace=pd.DataFrame(rows)
        total=trace.net_cost_yuan.sum()
        # Equalize energy remaining at the comparison boundary with the same terminal valuation.
        terminal_value=(soc-initial_soc)*terminal_soc_value(config)
        results.append(dict(policy=policy,days=len(test)//24,import_kwh=float(trace.import_kwh.sum()),
                            export_kwh=float(trace.export_kwh.sum()),net_bill_yuan=float(total),
                            start_soc_kwh=initial_soc,end_soc_kwh=soc,terminal_soc_value_yuan_kwh=terminal_soc_value(config),
                            adjusted_net_bill_yuan=float(total-terminal_value)))
        traces.append(trace)
    pd.DataFrame(results).to_csv(output/"control_metrics.csv",index=False)
    pd.concat(traces,ignore_index=True).to_csv(output/"control_dispatch.csv",index=False)
    return results
