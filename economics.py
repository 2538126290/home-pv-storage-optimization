"""Pure billing and investment calculations."""
import numpy as np

def annuity(rate, years):
    return rate / (1 - (1 + rate) ** -years) if rate else 1 / years

def tier_charge(kwh, config):
    """Monthly residential charge for any nonnegative kWh (scalar or array)."""
    a,b=config["monthly_tier_limits_kwh"]
    p,q,r=config["tariffs_yuan_kwh"]
    kwh=np.asarray(kwh,dtype=float)
    if (kwh < -1e-9).any():
        raise ValueError("Meter quantity cannot be negative")
    kwh=np.maximum(kwh,0)
    return np.minimum(kwh,a)*p+np.minimum(np.maximum(kwh-a,0),b-a)*q+np.maximum(kwh-b,0)*r

def bill(imports, config):
    totals=imports.groupby(imports.index.to_period("M")).sum()
    return float(tier_charge(totals,config).sum())

def cashflow(capex, saving, battery_cost, config):
    """Replacement cash flow at each battery lifetime, no terminal value."""
    horizon=config["pv_life_years"]
    rate=config["discount_rate"]
    replacement_years=set(range(config["battery_life_years"],horizon,config["battery_life_years"]))
    yearly=[saving-(battery_cost if y in replacement_years else 0) for y in range(1,horizon+1)]
    discounted=[-capex]+[amount/(1+rate)**year for year,amount in enumerate(yearly,1)]
    npv=float(sum(discounted))
    cumulative=np.cumsum(discounted)
    # Require remaining discounted cash flow to stay nonnegative after break-even.
    discounted_payback=None
    if capex>0:
        for i in range(1,len(cumulative)):
            if cumulative[i]>=0 and (cumulative[i:]>=0).all() and discounted[i]>0:
                discounted_payback=float(i-1+max(0,-cumulative[i-1])/discounted[i])
                break
    return npv,discounted_payback
