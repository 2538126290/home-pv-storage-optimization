import json
import unittest
from pathlib import Path
import numpy as np
import pandas as pd

from economics import annuity, tier_charge, bill, cashflow
from forecast import make_windows
from control import update_soc, plan_day
from inputs import inputs

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/"config.json").read_text(encoding="utf8"))

class ModelTests(unittest.TestCase):
    def test_tier_boundaries_and_month_reset(self):
        c=CONFIG
        self.assertAlmostEqual(float(tier_charge(170,c)),170*.477)
        self.assertAlmostEqual(float(tier_charge(260,c)),170*.477+90*.527)
        self.assertAlmostEqual(float(tier_charge(261,c)),170*.477+90*.527+.777)
        idx=pd.DatetimeIndex(["2023-01-31 23:00","2023-02-01 00:00"])
        self.assertAlmostEqual(bill(pd.Series([170.,170.],index=idx),c),340*.477)
    def test_annuity_and_replacement(self):
        self.assertAlmostEqual(annuity(0,20),.05)
        npv,_=cashflow(500,100,300,dict(CONFIG,discount_rate=0))
        self.assertAlmostEqual(npv,1200)
    def test_day_ahead_information(self):
        time=pd.date_range("2023-01-01",periods=24*10,freq="h")
        load=pd.Series(np.arange(len(time),dtype=float),index=time)
        x,y,dates,_=make_windows(load)
        np.testing.assert_array_equal(x[0,:,:24].ravel(),load.iloc[:168].to_numpy())
        np.testing.assert_array_equal(y[0],load.iloc[168:192].to_numpy())
        self.assertEqual(dates[0],time[168])
        self.assertEqual(np.argmax(x[0,0,24:]),dates[0].dayofweek)
    def test_dispatch_clips_and_balances(self):
        charge,discharge,state,imp,exp=update_soc(1,4,4,0,2,4,.95)
        self.assertEqual(charge,1)
        self.assertEqual(discharge,0)
        self.assertAlmostEqual(state,.95)
        charge,discharge,state,imp,exp=update_soc(-2,4,4,state,2,4,.95)
        self.assertAlmostEqual(discharge,.95**2)
        self.assertAlmostEqual(imp,2-.95**2)
        self.assertEqual(state,0)
        self.assertEqual(exp,0)
    def test_day_plan_feasible(self):
        pv=np.r_[np.zeros(6),np.ones(12)*2,np.zeros(6)]
        load=np.ones(24)
        c,d=plan_day(load,pv,0,250,4,2,CONFIG)
        soc=np.cumsum(c*.95-d/.95)
        self.assertTrue((soc>=-1e-7).all() and (soc<=4+1e-7).all())
        self.assertTrue((c<=np.maximum(pv-load,0)+1e-7).all())
        self.assertTrue((d<=np.maximum(load-pv,0)+1e-7).all())
        self.assertGreater(d.sum(),0)
    def test_rooftop_weather(self):
        df=inputs(CONFIG)
        self.assertEqual(len(df),8760)
        self.assertTrue(df.pv_pu.between(0,1).all())
        self.assertAlmostEqual(df.load_kw.sum(),CONFIG["annual_load_kwh"])
        self.assertEqual(df.loc["2023-07-01 00:00","pv_pu"],0)

if __name__=="__main__":
    unittest.main()
