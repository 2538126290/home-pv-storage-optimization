"""Whole-year PyPSA continuous capacity planning with monthly tariffs."""
import numpy as np
import pandas as pd
import pypsa
from economics import annuity, bill, cashflow

def optimize(df, label, battery_allowed, battery_cost, C, output=None, pv_cost=None, export_price=None):
    export_price = C["export_yuan_kwh"] if export_price is None else export_price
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
        n.add("Generator", f"grid_{i}", bus="house", p_nom=max(100, float(df.load_kw.max())+C["pv_max_kw"]+C["battery_max_kwh"]),
              marginal_cost=tariff)
    n.add("Generator", "export", bus="house", p_nom=max(100, float(df.load_kw.max())+C["pv_max_kw"]+C["battery_max_kwh"]),
          p_min_pu=-1, p_max_pu=0, marginal_cost=export_price)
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
    assert abs(bill(imports,C) - sum(gen[f"grid_{i}"].sum()*p for i,p in enumerate(C["tariffs_yuan_kwh"]))) < 1e-4
    capital = pv*pv_cost + energy*battery_cost
    om = pv*pv_cost*C["pv_om_fraction"] + energy*battery_cost*C["battery_om_fraction"]
    grid_bill = bill(imports,C)
    revenue = exports.sum()*export_price
    saving = bill(df.load_kw,C)-grid_bill+revenue-om
    payback = capital/saving if saving > 0 and capital > 0 else None
    npv,discounted_payback=cashflow(capital,saving,energy*battery_cost,C)
    expected_annualized=grid_bill-revenue+om+pv*pv_cost*annuity(C["discount_rate"],C["pv_life_years"])+energy*battery_cost*annuity(C["discount_rate"],C["battery_life_years"])
    assert abs(n.objective-expected_annualized)<1e-4
    assert (charge <= energy/hours+1e-5).all() and (discharge <= energy/hours+1e-5).all()
    prev_soc=np.roll(soc.to_numpy(),1)
    assert np.max(np.abs(soc.to_numpy()-prev_soc-C["battery_efficiency"]*charge.to_numpy()+discharge.to_numpy()/C["battery_efficiency"]))<1e-5
    dispatch = pd.DataFrame(dict(load_kw=df.load_kw,pv_kw=gen.pv,grid_kw=imports,
                                 export_kw=exports,charge_kw=charge,discharge_kw=discharge,soc_kwh=soc))
    if output is not None:
        dispatch.to_csv(output,index_label="local_time")
    return dict(scenario=label, battery_cost_yuan_kwh=battery_cost, export_yuan_kwh=export_price,pv_kw=pv,battery_kwh=energy,battery_kw=energy/hours,
                capex_yuan=capital,grid_bill_yuan=grid_bill,export_revenue_yuan=revenue,
                om_yuan=om,saving_yuan_year=saving,annualized_cost_yuan=float(n.objective),
                simple_payback_year=payback,discounted_payback_year=discounted_payback,npv_yuan=npv,import_kwh=float(imports.sum()),
                export_kwh=float(exports.sum()),pv_kwh=float(gen.pv.sum()),
                curtailment_kwh=max(0,float((df.pv_pu*pv-gen.pv).sum())),
                grid_buy_reduction_pct=float((1-imports.sum()/df.load_kw.sum())*100),
                pv_not_exported_pct=float((1-exports.sum()/gen.pv.sum())*100) if gen.pv.sum()>0 else None,
                battery_discharge_kwh=float(discharge.sum()),
                equivalent_full_cycles=float(discharge.sum()/energy) if energy>1e-8 else 0,
                max_balance_error_kw=float(balance.abs().max()))
