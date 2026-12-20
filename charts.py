"""Generate result charts from the computed CSV and metrics."""
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 150})
COLORS = ["#34699a", "#e6a23c", "#2a9d8f", "#6c63a9"]
def charts(output, scenarios, metrics, measured_metrics, battery_sensitivity, controls):
    d = pd.read_csv(output/"dispatch.csv",index_col=0,parse_dates=True)
    day = d.loc["2023-07-15":"2023-07-17"]
    fig,ax=plt.subplots(figsize=(10,3.8))
    for i,key in enumerate(["load_kw","pv_kw","grid_kw","export_kw"]):
        ax.plot(day.index,day[key],label=key.replace("_kw",""),color=COLORS[i])
    ax.set(ylabel="Power (kW)",title="Summer dispatch | 72 hours");ax.legend(ncol=4,frameon=False)
    fig.autofmt_xdate();fig.tight_layout();fig.savefig(output/"dispatch.png");plt.close(fig)
    cheap=pd.read_csv(output/"dispatch_cheap_battery.csv",index_col=0,parse_dates=True).loc["2023-07-15":"2023-07-17"]
    fig,axes=plt.subplots(2,1,figsize=(10,4.6),sharex=True)
    for i,key in enumerate(["pv_kw","load_kw","charge_kw","discharge_kw"]):
        axes[0].plot(cheap.index,cheap[key],label=key.replace("_kw",""),color=COLORS[i])
    axes[0].set(ylabel="Power (kW)",title="Low battery-cost case | 72-hour dispatch")
    axes[0].legend(ncol=4,frameon=False)
    axes[1].plot(cheap.index,cheap.soc_kwh,color=COLORS[2])
    axes[1].fill_between(cheap.index,0,cheap.soc_kwh,color=COLORS[2],alpha=.18)
    axes[1].set(ylabel="SOC (kWh)")
    fig.autofmt_xdate();fig.tight_layout();fig.savefig(output/"storage_dispatch.png");plt.close(fig)
    s=pd.DataFrame(scenarios)
    fig,ax=plt.subplots(figsize=(7.5,4))
    ax.bar(s.scenario,s.annualized_cost_yuan,color=COLORS)
    ax.bar_label(ax.containers[0],fmt="%.0f",padding=3)
    ax.set(ylabel="Annualized cost (CNY/year)",title="Economic scenario comparison")
    ax.margins(y=.18);fig.tight_layout();fig.savefig(output/"economics.png");plt.close(fig)
    p=pd.read_csv(output/"forecast_test.csv",index_col=0,parse_dates=True).iloc[:168]
    fig,ax=plt.subplots(figsize=(10,4))
    for i,key in enumerate(["Actual","Yesterday","Ridge","LSTM"]):
        ax.plot(p.index,p[key],label=key,color=COLORS[i],alpha=1 if i==0 else .8)
    ax.set(ylabel="Load (kW)",title="First test week | day-ahead forecast")
    ax.legend(ncol=3,frameon=False);fig.autofmt_xdate();fig.tight_layout();fig.savefig(output/"prediction.png");plt.close(fig)
    m=pd.DataFrame(metrics)
    fig,ax=plt.subplots(figsize=(6.5,3.6))
    ax.bar(m.model,m.MAE_kw,color=[COLORS[i%len(COLORS)] for i in range(len(m))]);ax.bar_label(ax.containers[0],fmt="%.3f",padding=3)
    ax.set(ylabel="MAE (kW)",title="Held-out test error",ylim=(0,max(.01,max(m.MAE_kw)*1.2)))
    fig.tight_layout();fig.savefig(output/"forecast_error.png");plt.close(fig)
    ordered=pd.DataFrame(measured_metrics)
    fig,axes=plt.subplots(1,2,figsize=(11,4.2))
    for ax,rows,title in [(axes[0],m,"Taiyuan synthetic load"),(axes[1],ordered,"UCI measured household")]:
        ax.bar(rows.model,rows.MAE_kw,color=[COLORS[i%len(COLORS)] for i in range(len(rows))])
        ax.bar_label(ax.containers[0],fmt="%.3f",padding=3,fontsize=9)
        ax.set(title=title,ylabel="MAE (kW)",ylim=(0,max(.01,rows.MAE_kw.max()*1.23)))
        ax.tick_params(axis="x",labelrotation=22)
    fig.tight_layout();fig.savefig(output/"forecast_comparison.png");plt.close(fig)
    bat=pd.DataFrame(battery_sensitivity).sort_values("battery_cost_yuan_kwh")
    fig,ax=plt.subplots(figsize=(8,4))
    ax.plot(bat.battery_cost_yuan_kwh,bat.battery_kwh,marker="o",color=COLORS[2],linewidth=2,label="Battery (kWh)")
    ax.plot(bat.battery_cost_yuan_kwh,bat.pv_kw,marker="s",color=COLORS[0],linewidth=2,label="PV (kW)")
    ax.set(xlabel="Battery capital cost (CNY/kWh)",ylabel="Optimal capacity",title="Battery-cost sensitivity")
    ax.legend(frameon=False);fig.tight_layout();fig.savefig(output/"sensitivity.png");plt.close(fig)
    c=pd.DataFrame(controls)
    fig,ax=plt.subplots(figsize=(9,4))
    ax.bar(c.policy,c.adjusted_net_bill_yuan,color=[COLORS[i%len(COLORS)] for i in range(len(c))])
    ax.bar_label(ax.containers[0],fmt="%.2f",padding=3)
    ax.set(ylabel="Adjusted net bill (CNY)",title="54-day realized control cost");ax.margins(y=.18)
    fig.tight_layout();fig.savefig(output/"control_cost.png");plt.close(fig)

