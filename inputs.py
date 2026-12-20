"""Weather/load inputs and rooftop PV yield."""
from pathlib import Path
import numpy as np
import pandas as pd
import pvlib
import json

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

def rooftop_pv(weather, config):
    """Hourly-average AC power per nameplate kW, south-facing by default."""
    midpoint = weather.index.tz_localize("Asia/Shanghai") + pd.Timedelta(minutes=30)
    position = pvlib.solarposition.get_solarposition(
        midpoint, config["latitude"], config["longitude"])
    zenith = position.zenith.to_numpy()
    ghi = weather.ghi_wh_m2.to_numpy().clip(0)
    ghi = np.where(zenith < 90, ghi, 0)
    # Erbs estimates diffuse and direct components from observed horizontal irradiation.
    radiation = pvlib.irradiance.erbs(ghi, zenith, midpoint)
    poa = pvlib.irradiance.get_total_irradiance(
        config["roof_tilt_deg"], config["roof_azimuth_deg"], zenith,
        position.azimuth.to_numpy(), radiation["dni"].to_numpy(), ghi,
        radiation["dhi"].to_numpy(), albedo=config["ground_albedo"], model="isotropic")
    poa_global = np.asarray(poa["poa_global"]).clip(0)
    cell_temperature = pvlib.temperature.faiman(
        poa_global, weather.temperature_c.to_numpy(), wind_speed=config["assumed_wind_m_s"])
    dc_w = pvlib.pvsystem.pvwatts_dc(
        poa_global, cell_temperature, pdc0=1000, gamma_pdc=config["pv_temperature_coeff"])
    ac_pu = np.clip(dc_w * config["pv_ac_loss_factor"] / 1000, 0, 1)
    return poa_global, cell_temperature, ac_pu

def inputs(config, user_load=None):
    parts = []
    for path in sorted(DATA.glob("nasa_*.json")):
        raw = json.loads(path.read_text())["properties"]["parameter"]
        part = pd.DataFrame(raw)
        part.index = pd.to_datetime(part.index, format="%Y%m%d%H")
        parts.append(part)
    df = pd.concat(parts).sort_index()
    df.index += pd.Timedelta(hours=8)
    df = df.loc["2023-01-01":"2023-12-31 23:00"].copy()
    expected = pd.date_range("2023-01-01", periods=8760, freq="h")
    if not df.index.equals(expected) or not np.isfinite(df).all().all() or (df <= -999).any().any():
        raise ValueError("Weather must be complete and ordered for local calendar year 2023")
    df = df.rename(columns={"ALLSKY_SFC_SW_DWN":"ghi_wh_m2","T2M":"temperature_c"})[["ghi_wh_m2","temperature_c"]]
    if user_load:
        measured = pd.read_csv(user_load, index_col="local_time", parse_dates=True)["load_kw"]
        if (not measured.index.equals(df.index) or not np.isfinite(measured).all()
                or (measured < 0).any() or measured.sum() <= 0):
            raise ValueError("Load must contain 8760 nonnegative hourly 2023 values in time order")
        df["load_kw"] = measured
    else:
        h = df.index.hour.to_numpy()
        dow = df.index.dayofweek.to_numpy()
        t = df.temperature_c.to_numpy()
        rng = np.random.default_rng(config["seed"])
        daily = rng.lognormal(mean=-0.02, sigma=0.15, size=365).repeat(24)
        profile = (0.14 + 0.43*np.exp(-((h-7.5)/2.0)**2)
                   + 0.91*np.exp(-((h-19.5)/3.0)**2)
                   + 0.12*np.exp(-((h-13)/3.5)**2))
        climate = .015*np.maximum(t-25,0) + .008*np.maximum(5-t,0)
        load = np.maximum(.06, (profile+climate)*(1+.16*(dow>=5))*daily
                          + rng.normal(0,.07,len(h)))
        df["load_kw"] = load * config["annual_load_kwh"] / load.sum()
    df["poa_w_m2"], df["cell_temperature_c"], df["pv_pu"] = rooftop_pv(df, config)
    df["horizontal_proxy_pu"] = np.clip(df.ghi_wh_m2/1000*config["pv_derating"], 0, 1)
    return df
