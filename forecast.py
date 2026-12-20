"""Time-ordered day-ahead forecast: calendar baselines, Ridge and LSTM."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

def make_windows(load):
    """Each target day uses precisely seven previous complete days and known calendar."""
    if len(load) % 24 or not load.index.equals(pd.date_range(load.index[0], periods=len(load), freq="h")):
        raise ValueError("Forecast input must be continuous hourly full days")
    if load.index[0].hour != 0:
        raise ValueError("Expected midnight start")
    daily = load.to_numpy().reshape(-1,24)
    x, y, dates = [], [], []
    for i in range(7, len(daily)):
        calendar = np.eye(7)[load.index[i*24].dayofweek]
        x.append(np.concatenate([daily[i-7:i], np.tile(calendar,(7,1))],axis=1))
        y.append(daily[i])
        dates.append(load.index[i*24])
    return np.asarray(x), np.asarray(y), pd.DatetimeIndex(dates), daily

def metrics(actual, pred, valid):
    err = (pred-actual)[valid]
    if err.size == 0:
        raise ValueError("No observed test values")
    denom = np.abs(actual[valid]).sum()
    return dict(MAE_kw=float(np.abs(err).mean()), RMSE_kw=float(np.sqrt((err**2).mean())),
                WAPE_pct=float(np.abs(err).sum()/denom*100) if denom else None)

def forecast(load, output, seed, valid_minutes=None):
    import tensorflow as tf
    tf.keras.backend.clear_session()
    tf.keras.utils.set_random_seed(seed)
    output.mkdir(parents=True, exist_ok=True)
    x,y,dates,daily = make_windows(load)
    a,b = int(.70*len(x)),int(.85*len(x))
    if a < 7 or b == a or len(x) == b:
        raise ValueError("Insufficient days for chronological split")
    mean,std = daily[:a+7].mean(),max(daily[:a+7].std(),1e-8)
    scaled = x.copy()
    scaled[:,:,:24] = (scaled[:,:,:24]-mean)/std
    target = (y-mean)/std
    # Ridge selects alpha based only on validation MAE, before the held-out period.
    flattened=scaled.reshape(len(scaled),-1)
    candidates=[]
    for alpha in [0.1,1,10,100]:
        ridge=Ridge(alpha=alpha).fit(flattened[:a],target[:a])
        validation=np.maximum(0,ridge.predict(flattened[a:b])*std+mean)
        candidates.append((np.abs(validation-y[a:b]).mean(),alpha,ridge))
    _,alpha,ridge=min(candidates,key=lambda v:v[0])
    lstm=tf.keras.Sequential([
        tf.keras.Input((7,31)),tf.keras.layers.LSTM(32),tf.keras.layers.Dense(24)])
    lstm.compile(optimizer="adam",loss="mse")
    hist=lstm.fit(scaled[:a],target[:a],validation_data=(scaled[a:b],target[a:b]),
                  epochs=60,batch_size=32,shuffle=False,verbose=0,
                  callbacks=[tf.keras.callbacks.EarlyStopping(patience=8,restore_best_weights=True)])
    predictions = {
        "Yesterday":x[b:,-1,:24],
        "Last week":x[b:,0,:24],
        "7-day mean":x[b:,:,:24].mean(axis=1),
        "Ridge":np.maximum(0,ridge.predict(flattened[b:])*std+mean),
        "LSTM":np.maximum(0,lstm.predict(scaled[b:],verbose=0)*std+mean)
    }
    actual=y[b:]
    idx=pd.date_range(dates[b],periods=actual.size,freq="h")
    valid = np.ones(actual.shape,dtype=bool) if valid_minutes is None else (
        valid_minutes.loc[idx].to_numpy().reshape(actual.shape)==60)
    rows=[dict(model=name,**metrics(actual,pred,valid)) for name,pred in predictions.items()]
    pd.DataFrame(rows).to_csv(output/"forecast_metrics.csv",index=False)
    frame=pd.DataFrame({"Actual":actual.ravel(),**{name:p.ravel() for name,p in predictions.items()},
                        "observed":valid.ravel()},index=idx)
    frame.to_csv(output/"forecast_test.csv",index_label="local_time")
    lstm.save(output/"lstm.keras")
    np.savez(output/"ridge.npz",coefficient=ridge.coef_,intercept=ridge.intercept_,alpha=alpha)
    pd.DataFrame(hist.history).to_csv(output/"training_history.csv",index=False)
    info=dict(train_days=a,validation_days=b-a,test_days=len(y)-b,
              validation_start=str(dates[a].date()),test_start=str(dates[b].date()),
              epochs=len(hist.history["loss"]),ridge_alpha=alpha,
              observed_test_hours=int(valid.sum()),scaler_mean_kw=float(mean),scaler_std_kw=float(std))
    (output/"forecast_meta.json").write_text(json.dumps(info,indent=2), encoding="utf-8")
    return rows,info,frame
