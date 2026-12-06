"""
Ride Intelligence v2 on REAL data: NYC TLC High-Volume For-Hire Vehicle (Uber / Lyft) trip records.

What changed vs v1 (after a senior review):
  * Service metrics use CLEAN trips only: airport pickups (queue/lot systems) and request-to-pickup gaps of
    30+ minutes (likely scheduled rides) are excluded and reported separately.
  * Waits are kept as 1-minute buckets (0..29) so Power BI can compute median and P90 waits, not just averages.
  * Price index v2: per-month, per-company quadratic fare model fitted on off-peak, non-airport, non-shared trips.
  * Forecast at zone x time band x day; method chosen on validation weeks, reported on test weeks with a bootstrap CI.
  * Plan v3: supply elasticity measured from driver arrivals (drop-offs), per zone-supply tier with bootstrap CIs;
    extra driver-hours rescue long waits through that elasticity, with a volume floor and a best-case bound.
  * Weather effects estimated per borough (hour-of-week + date fixed effects) with bootstrap CIs.

Inputs (Data/raw): fhvhv_tripdata_2026-07/08/09.parquet, taxi_zone_lookup.csv, taxi_zones.zip, weather_<Borough>.json
Outputs (Data):    *.parquet facts/dims, model_card.json, map_polygons.json
"""
import json
import math
import zipfile
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapefile
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "Data" / "raw"
OUT = ROOT / "Data"
MONTHS = ["2026-07", "2026-08", "2026-09"]
COMPANY = {"HV0003": "Uber", "HV0005": "Lyft", "HV0004": "Via", "HV0002": "Juno"}
AIRPORT_ZONES = {1, 132, 138}            # EWR, JFK, LaGuardia
SCHEDULED_MIN = 30                       # request-to-pickup gap treated as a likely pre-booked ride
LONG_WAIT_MIN = 10
BUDGETS = [0, 1000, 2500, 5000, 10000, 25000, 50000, 100000]   # extra driver-hours per week (scenario levels)
HOLIDAYS = {pd.Timestamp("2026-07-03"), pd.Timestamp("2026-07-04"), pd.Timestamp("2026-09-07")}
BANDS = [("Late night", 0, 5), ("Early morning", 5, 7), ("AM peak", 7, 10), ("Midday", 10, 16),
         ("PM peak", 16, 20), ("Evening", 20, 24)]
BAND_OF = np.empty(24, dtype=object)
for _n, _a, _b in BANDS:
    BAND_OF[_a:_b] = _n
RNG = np.random.default_rng(42)


# ----------------------------------------------------------------------------- zones
def lcc_inverse(x_ft, y_ft):
    """EPSG:2263 (NAD83 / New York Long Island, US feet) -> lat/long."""
    a, f = 6378137.0, 1 / 298.257222101
    e = math.sqrt(2 * f - f * f)
    ft = 1200 / 3937
    lat1, lat2, lat0, lon0 = map(math.radians, (41.0333333333, 40.6666666667, 40.1666666667, -74.0))
    def m(p): return math.cos(p) / math.sqrt(1 - e * e * math.sin(p) ** 2)
    def t(p): return math.tan(math.pi / 4 - p / 2) / ((1 - e * math.sin(p)) / (1 + e * math.sin(p))) ** (e / 2)
    n = (math.log(m(lat1)) - math.log(m(lat2))) / (math.log(t(lat1)) - math.log(t(lat2)))
    F = m(lat1) / (n * t(lat1) ** n)
    r0 = a * F * t(lat0) ** n
    X, Y = x_ft * ft - 300000.0, r0 - y_ft * ft
    r = math.copysign(math.hypot(X, Y), n)
    tt = (r / (a * F)) ** (1 / n)
    phi = math.pi / 2 - 2 * math.atan(tt)
    for _ in range(8):
        phi = math.pi / 2 - 2 * math.atan(tt * ((1 - e * math.sin(phi)) / (1 + e * math.sin(phi))) ** (e / 2))
    return math.degrees(phi), math.degrees(math.atan2(X, Y) / n + lon0)


def build_zones():
    lk = pd.read_csv(RAW / "taxi_zone_lookup.csv")
    z = zipfile.ZipFile(RAW / "taxi_zones.zip")
    names = {Path(nm).suffix.lower(): nm for nm in z.namelist() if not nm.endswith("/")}
    sf = shapefile.Reader(shp=BytesIO(z.read(names[".shp"])), dbf=BytesIO(z.read(names[".dbf"])),
                          shx=BytesIO(z.read(names[".shx"])))
    fields = [f[0] for f in sf.fields[1:]]
    rows, polys = [], {}
    for rec, shp in zip(sf.records(), sf.shapes()):
        r = dict(zip(fields, rec))
        lid = int(r.get("LocationID") or r.get("OBJECTID"))
        pts = np.array(shp.points)
        parts = list(shp.parts) + [len(pts)]
        rings = [pts[parts[k]:parts[k + 1]] for k in range(len(parts) - 1)]
        big = max(rings, key=len)
        cx, cy = big[:, 0].mean(), big[:, 1].mean()
        lat, lon = lcc_inverse(cx, cy)
        rows.append((lid, cx, cy, lat, lon))
        polys[lid] = [ring[:: max(1, len(ring) // 60)].round(0).tolist() for ring in rings]
    cen = pd.DataFrame(rows, columns=["LocationID", "MapX", "MapY", "Latitude", "Longitude"]).drop_duplicates("LocationID")
    zone = lk.merge(cen, on="LocationID", how="left")
    zone["Zone"] = zone["Zone"].fillna("Unknown")
    zone["Borough"] = zone["Borough"].replace({"N/A": "Unknown"}).fillna("Unknown")
    zone["service_zone"] = zone["service_zone"].fillna("Unknown")
    zone["ZoneType"] = np.select(
        [zone.LocationID.isin(AIRPORT_ZONES), zone.service_zone == "Yellow Zone", zone.Borough == "Manhattan",
         zone.Borough == "Unknown"], ["Airport", "Manhattan core", "Upper Manhattan", "Unknown"], "Outer borough")
    zone["ZoneLabel"] = zone["Zone"] + " · " + zone["Borough"]
    zone["IsAirport"] = np.where(zone.LocationID.isin(AIRPORT_ZONES), "Airport", "Non-airport")
    zone = zone.rename(columns={"LocationID": "ZoneID", "service_zone": "ServiceZone"})
    (OUT / "map_polygons.json").write_text(json.dumps({str(k): v for k, v in polys.items()}))
    return zone


# ----------------------------------------------------------------------------- price model v2
PRICE_COLS = ["hvfhs_license_num", "request_datetime", "PULocationID", "trip_miles", "trip_time",
              "base_passenger_fare", "shared_request_flag"]


def price_features(miles, minutes):
    return np.c_[miles, minutes, miles ** 2, minutes ** 2, miles * minutes]


def fit_price_models(path, month):
    """Quadratic fare ~ miles, minutes on weekday 10am-2pm, non-airport, non-shared trips (one per company)."""
    pf = pq.ParquetFile(path)
    t = pf.read_row_groups(list(range(min(6, pf.num_row_groups))), columns=PRICE_COLS).to_pandas()
    t = t[(t.trip_miles > 0.3) & (t.trip_miles < 40) & (t.trip_time > 120) & (t.trip_time < 7200)
          & (t.base_passenger_fare > 2) & (t.base_passenger_fare < 400) & (t.shared_request_flag != "Y")
          & ~t.PULocationID.isin(AIRPORT_ZONES)]
    hr, dow = t.request_datetime.dt.hour, t.request_datetime.dt.dayofweek
    off = t[(dow < 5) & (hr >= 10) & (hr < 14)]
    models = {}
    for lic, g in off.groupby("hvfhs_license_num"):
        if len(g) < 5000:
            continue
        X = price_features(g.trip_miles.values, g.trip_time.values / 60)
        lr = LinearRegression().fit(X, g.base_passenger_fare.values)
        models[lic] = lr
        print(f"  price model {month} {lic}: R2={lr.score(X, g.base_passenger_fare.values):.3f} n={len(g):,}")
    return models


# ----------------------------------------------------------------------------- trips -> aggregates
COLS = ["hvfhs_license_num", "request_datetime", "pickup_datetime", "PULocationID", "DOLocationID", "trip_miles",
        "trip_time", "base_passenger_fare", "tolls", "bcf", "sales_tax", "congestion_surcharge", "airport_fee",
        "tips", "driver_pay", "shared_request_flag", "wav_request_flag", "cbd_congestion_fee"]
WM = [f"WM{k}" for k in range(SCHEDULED_MIN)]


def aggregate_month(path, month):
    price = fit_price_models(path, month)
    pf = pq.ParquetFile(path)
    cols = [c for c in COLS if c in set(pf.schema_arrow.names)]
    mstart = pd.Timestamp(month + "-01")
    mend = mstart + pd.offsets.MonthBegin(1)
    zh_parts, od_parts, stats = [], [], {"raw": 0, "kept": 0, "airport": 0, "scheduled": 0}
    for batch in pf.iter_batches(batch_size=2_000_000, columns=cols):
        t = batch.to_pandas()
        stats["raw"] += len(t)
        w = (t.pickup_datetime - t.request_datetime).dt.total_seconds() / 60
        ok = ((t.request_datetime >= mstart) & (t.request_datetime < mend) & w.between(0, 180)
              & (t.trip_miles > 0) & (t.trip_miles < 100) & (t.trip_time > 0) & (t.trip_time < 4 * 3600)
              & (t.base_passenger_fare > 0) & (t.base_passenger_fare < 1000) & t.PULocationID.between(1, 263))
        t, w = t[ok].copy(), w[ok].values
        stats["kept"] += len(t)
        airport = t.PULocationID.isin(AIRPORT_ZONES).values
        sched = (~airport) & (w >= SCHEDULED_MIN)
        clean = (~airport) & (~sched)
        stats["airport"] += int(airport.sum()); stats["scheduled"] += int(sched.sum())
        t["Company"] = t.hvfhs_license_num.map(COMPANY).fillna("Other")
        t["Date"] = t.request_datetime.dt.normalize()
        t["Hour"] = t.request_datetime.dt.hour.astype("int8")
        fee = [c for c in ("tolls", "bcf", "sales_tax", "congestion_surcharge", "airport_fee", "cbd_congestion_fee") if c in t]
        t["RiderFare"] = t.base_passenger_fare + t[fee].fillna(0).sum(axis=1)
        t["CleanTrips"] = clean.astype("int8")
        t["AirportTrips"] = airport.astype("int8")
        t["ScheduledTrips"] = sched.astype("int8")
        t["WaitMinClean"] = np.where(clean, w, 0.0)
        wb = np.floor(np.where(clean, w, -1)).astype(int)
        for k in range(SCHEDULED_MIN):
            t[WM[k]] = (wb == k).astype("int8")
        # price index on non-airport, non-shared trips
        pi_mask = (~airport) & (t.shared_request_flag.values != "Y")
        exp = np.full(len(t), np.nan)
        X = price_features(t.trip_miles.values, t.trip_time.values / 60)
        for lic, mdl in price.items():
            sel = (t.hvfhs_license_num.values == lic) & pi_mask
            if sel.any():
                exp[sel] = np.clip(mdl.predict(X[sel]), 3, None)
        has = ~np.isnan(exp)
        t["PriceTrips"] = has.astype("int8")
        t["BaseFarePI"] = np.where(has, t.base_passenger_fare.values, 0.0)
        t["ExpectedFarePI"] = np.where(has, exp, 0.0)
        t["PremiumTrips"] = (has & (t.base_passenger_fare.values > 1.25 * np.nan_to_num(exp))).astype("int8")
        t["Shared"] = (t.shared_request_flag == "Y").astype("int8")
        t["DriverMin"] = np.where(clean, w + t.trip_time.values / 60, 0.0)
        aggs = dict(Trips=("CleanTrips", "size"), CleanTrips=("CleanTrips", "sum"), AirportTrips=("AirportTrips", "sum"),
                    ScheduledTrips=("ScheduledTrips", "sum"), WaitMinClean=("WaitMinClean", "sum"),
                    **{c: (c, "sum") for c in WM},
                    Miles=("trip_miles", "sum"), TripSec=("trip_time", "sum"), BaseFare=("base_passenger_fare", "sum"),
                    RiderFare=("RiderFare", "sum"), DriverPay=("driver_pay", "sum"), Tips=("tips", "sum"),
                    PriceTrips=("PriceTrips", "sum"), BaseFarePI=("BaseFarePI", "sum"),
                    ExpectedFarePI=("ExpectedFarePI", "sum"), PremiumTrips=("PremiumTrips", "sum"),
                    Shared=("Shared", "sum"), DriverMin=("DriverMin", "sum"))
        zh_parts.append(t.groupby(["Date", "Hour", "PULocationID", "Company"], observed=True).agg(**aggs))
        od_parts.append(t.groupby(["PULocationID", "DOLocationID"]).agg(
            Trips=("CleanTrips", "size"), Miles=("trip_miles", "sum"), RiderFare=("RiderFare", "sum")))
        print(f"  {month}: {stats['raw']:,} read, {stats['kept']:,} kept", flush=True)
    zh = pd.concat(zh_parts).groupby(level=[0, 1, 2, 3], observed=True).sum()
    od = pd.concat(od_parts).groupby(level=[0, 1]).sum()
    return zh, od, stats


# ----------------------------------------------------------------------------- weather effects per borough
def weather_effects(zb):
    """log(trips) and log(avg clean wait) on wet-hour dummy, controlling for hour-of-week and date fixed effects.
    90% CI from a day-clustered bootstrap."""
    rows, wx_all = [], []
    for b in ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]:
        j = json.loads((RAW / f"weather_{b.replace(' ', '_')}.json").read_text())["hourly"]
        wx = pd.DataFrame({"DateTime": pd.to_datetime(j["time"]), "PrecipMM": j["precipitation"],
                           "TempC": j["temperature_2m"], "Code": j["weather_code"]})
        wx["Wet"] = ((wx.PrecipMM.fillna(0) >= 0.2) | wx.Code.between(51, 99)).astype(int)
        wx["Borough"] = b
        wx_all.append(wx)
        g = zb[zb.Borough == b].groupby(["Date", "Hour"]).agg(T=("Trips", "sum"), C=("CleanTrips", "sum"),
                                                               W=("WaitMinClean", "sum")).reset_index()
        g["DateTime"] = g.Date + pd.to_timedelta(g.Hour, "h")
        g = g.merge(wx[["DateTime", "Wet"]], on="DateTime")
        g = g[(g["T"] > 0) & (g["C"] > 20)]
        g["how"] = g.Date.dt.dayofweek * 24 + g.Hour
        days = g.Date.dt.strftime("%Y%m%d").values
        def fit(df, ycol):
            D = pd.get_dummies(df[["how"]].astype(str), drop_first=True).values.astype(float)
            E = pd.get_dummies(df.Date.dt.strftime("%Y%m%d"), drop_first=True).values.astype(float)
            X = np.c_[np.ones(len(df)), df.Wet.values, D, E]
            beta, *_ = np.linalg.lstsq(X, df[ycol].values, rcond=None)
            return beta[1]
        g["ly"] = np.log(g["T"]); g["lw"] = np.log(g.W / g.C)
        for metric, ycol in [("Trips", "ly"), ("Avg clean wait", "lw")]:
            est = fit(g, ycol)
            ud = np.unique(days)
            boots = []
            for _ in range(120):
                pick = RNG.choice(ud, len(ud), replace=True)
                sub = pd.concat([g[days == d_] for d_ in pick], ignore_index=True)
                if sub.Wet.sum() < 5:
                    continue
                boots.append(fit(sub, ycol))
            lo, hi = np.percentile(boots, [5, 95])
            rows.append({"Borough": b, "Metric": metric, "Effect": math.expm1(est), "Lo": math.expm1(lo),
                         "Hi": math.expm1(hi), "WetHours": int(g.Wet.sum()), "Hours": int(len(g)),
                         "Significant": "Yes" if (lo > 0 or hi < 0) else "No"})
        print(f"  weather {b}: done", flush=True)
    return pd.DataFrame(rows), pd.concat(wx_all)


# ----------------------------------------------------------------------------- forecasting (zone x band x day)
def forecast(zb, end):
    zb = zb[~zb.ZoneID.isin(AIRPORT_ZONES) & ~zb.Borough.isin(["Unknown", "EWR"])].copy()
    zb["Band"] = BAND_OF[zb.Hour.values]
    s = zb.groupby(["ZoneID", "Borough", "Band", "Date"]).Trips.sum().unstack("Date").fillna(0)
    dates = pd.DatetimeIndex(s.columns)
    Y = s.values                                   # series x days
    keys = s.index.to_frame(index=False)
    di = {d: k for k, d in enumerate(dates)}
    zcode = keys.ZoneID.astype("category").cat.codes.values
    bcode = keys.Band.astype("category").cat.codes.values

    def lag(d, k):
        t = d - pd.Timedelta(days=k)
        return Y[:, di[t]] if t in di else np.full(len(Y), np.nan)

    def methods(d):
        l7, l14, l21, l28 = lag(d, 7), lag(d, 14), lag(d, 21), lag(d, 28)
        lags = [(l7, d - pd.Timedelta(days=7)), (l14, d - pd.Timedelta(days=14)), (l21, d - pd.Timedelta(days=21))]
        clean = [v for v, t in lags if t not in HOLIDAYS]
        hol = clean[0] if clean else l7
        mean3 = np.nanmean(np.vstack(clean), axis=0) if clean else l7
        return {"Naive": l7, "HolNaive": hol, "Mean3": mean3, "l7": l7, "l14": l14, "l21": l21, "l28": l28}

    def feats(d):
        m = methods(d)
        return np.c_[zcode, bcode, np.full(len(Y), d.dayofweek), np.full(len(Y), int(d in HOLIDAYS)),
                     m["l7"], m["l14"], m["l21"], m["l28"], m["Mean3"]], m

    def train_gbm(origin):
        Xs, ys = [], []
        for d in dates:
            if d > origin or d < dates[0] + pd.Timedelta(days=28):
                continue
            X, m = feats(d)
            Xs.append(X); ys.append(np.log1p(Y[:, di[d]]) - np.log1p(m["Mean3"]))
        X, y = np.vstack(Xs), np.concatenate(ys)
        ok = np.isfinite(y) & np.isfinite(X).all(axis=1)
        return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=6, min_samples_leaf=40,
                                             random_state=7).fit(X[ok], y[ok])

    origins = [end - pd.Timedelta(days=7 * k) for k in (4, 3, 2, 1)]
    recs = []
    for oi, o in enumerate(origins):
        gbm = train_gbm(o)
        for h in range(1, 8):
            d = o + pd.Timedelta(days=h)
            X, m = feats(d)
            ml = np.expm1(gbm.predict(np.nan_to_num(X, nan=0)) + np.log1p(m["Mean3"]))
            recs.append(pd.DataFrame({"row": np.arange(len(Y)), "Date": d, "Origin": o, "Fold": oi, "Horizon": h,
                                      "Actual": Y[:, di[d]], "Naive": m["Naive"], "HolNaive": m["HolNaive"],
                                      "Mean3": m["Mean3"], "ML": np.clip(ml, 0, None)}))
    bt = pd.concat(recs, ignore_index=True)
    cands = ["Naive", "HolNaive", "Mean3", "ML"]
    wape = lambda df, c: np.abs(df.Actual - df[c]).sum() / df.Actual.sum()
    val, test = bt[bt.Fold < 2], bt[bt.Fold >= 2]
    val_w = {c: wape(val, c) for c in cands}
    test_w = {c: wape(test, c) for c in cands}
    best = min(val_w, key=val_w.get)
    # bootstrap CI over test days for shipped vs naive and vs ML
    tdays = test.Date.unique()
    diffs_n, diffs_ml = [], []
    for _ in range(1000):
        pick = RNG.choice(tdays, len(tdays), replace=True)
        sub = pd.concat([test[test.Date == d_] for d_ in pick])
        diffs_n.append(wape(sub, best) - wape(sub, "Naive"))
        diffs_ml.append(wape(sub, best) - wape(sub, "ML"))
    ci_n, ci_ml = np.percentile(diffs_n, [5, 95]), np.percentile(diffs_ml, [5, 95])
    # borough-day roll-up for the chart + percentile errors
    bt = bt.merge(keys.reset_index().rename(columns={"index": "row"}), on="row")
    bd = bt.groupby(["Borough", "Date", "Origin", "Horizon"])[["Actual", "Naive", "HolNaive", "Mean3", "ML"]].sum().reset_index()
    ape = np.abs(bd.Actual - bd[best]) / bd.Actual
    rel = (bd.Actual / bd[best] - 1)
    q = bd.assign(rel=rel).groupby("Horizon").rel.quantile([0.1, 0.9]).unstack()
    # future 7 days with the selected method (refit ML on all data if it won)
    gbm_full = train_gbm(end) if best == "ML" else None
    fut = []
    for h in range(1, 8):
        d = end + pd.Timedelta(days=h)
        Yx = np.c_[Y, np.full((len(Y), 1), np.nan)] if False else None
        m = methods(d)
        if best == "ML":
            X, _ = feats(d)
            val_ = np.expm1(gbm_full.predict(np.nan_to_num(X, nan=0)) + np.log1p(m["Mean3"]))
        else:
            val_ = m[best]
        fut.append(pd.DataFrame({"row": np.arange(len(Y)), "Date": d, "Horizon": h, "Forecast": val_,
                                 "Naive": m["Naive"]}))
    fut = pd.concat(fut).merge(keys.reset_index().rename(columns={"index": "row"}), on="row")
    fb = fut.groupby(["Borough", "Date", "Horizon"])[["Forecast", "Naive"]].sum().reset_index()
    chart = pd.concat([
        bd.rename(columns={"Actual": "Trips", best: "Model"}).assign(Type="Backtest")[
            ["Borough", "Date", "Type", "Origin", "Horizon", "Trips", "Model", "ML", "Naive"]],
        fb.rename(columns={"Forecast": "Model"}).assign(Type="Forecast", Origin=end, Trips=np.nan, ML=np.nan)[
            ["Borough", "Date", "Type", "Origin", "Horizon", "Trips", "Model", "ML", "Naive"]]], ignore_index=True)
    chart["Lower"] = chart.Model * (1 + chart.Horizon.map(q[0.1]))
    chart["Upper"] = chart.Model * (1 + chart.Horizon.map(q[0.9]))
    names = {"Naive": "Seasonal naive (same weekday last week)",
             "HolNaive": "Holiday-aware seasonal naive", "Mean3": "Mean of last 3 same weekdays (holiday-aware)",
             "ML": "Gradient boosting on lagged features"}
    card = {"grain": "zone x time band x day (airports excluded)", "series": int(len(Y)),
            "backtest_origins": [str(o.date()) for o in origins], "validation_folds": "first 2 weeks",
            "test_folds": "last 2 weeks", "metric": "WAPE = sum|error| / sum(actual)",
            "validation_wape": {names[c]: round(v, 4) for c, v in val_w.items()},
            "test_wape": {names[c]: round(v, 4) for c, v in test_w.items()},
            "selected": names[best], "selected_key": best,
            "test_wape_selected": round(test_w[best], 4), "test_wape_naive": round(test_w["Naive"], 4),
            "test_wape_ml": round(test_w["ML"], 4),
            "diff_vs_naive_ci90": [round(float(x), 4) for x in ci_n],
            "diff_vs_ml_ci90": [round(float(x), 4) for x in ci_ml],
            "borough_day_ape_p50": round(float(ape.quantile(0.5)), 4),
            "borough_day_ape_p90": round(float(ape.quantile(0.9)), 4)}
    zone_fc = fut.groupby(["ZoneID", "Borough", "Band"]).Forecast.sum().reset_index()
    return chart, zone_fc, card


# ----------------------------------------------------------------------------- plan
def build_arrivals(cache):
    """Driver arrivals = drop-offs of trips that started in another zone, per drop-off zone x date x hour.
    Each one frees a driver right there, so it is the cleanest supply signal the TLC data offers."""
    path = cache / "arr.parquet"
    if path.exists():
        return pd.read_parquet(path)
    parts = []
    for m in MONTHS:
        f = pq.ParquetFile(RAW / f"fhvhv_tripdata_{m}.parquet")
        for g_ in range(f.num_row_groups):
            d = f.read_row_group(g_, columns=["PULocationID", "DOLocationID", "dropoff_datetime"]).to_pandas()
            d = d[d.PULocationID != d.DOLocationID]
            parts.append(pd.DataFrame({"ZoneID": d.DOLocationID.values, "TS": d.dropoff_datetime.dt.floor("h").values})
                         .value_counts().rename("Arrivals").reset_index())
    a = pd.concat(parts).groupby(["ZoneID", "TS"]).Arrivals.sum().reset_index()
    a["Date"], a["Hour"] = a.TS.dt.normalize(), a.TS.dt.hour
    a = a[(a.Date >= pd.Timestamp(MONTHS[0] + "-01")) & (a.Date <= pd.Timestamp("2026-09-30"))]
    a = a[["ZoneID", "Date", "Hour", "Arrivals"]].astype({"ZoneID": "int64", "Hour": "int64", "Arrivals": "int64"})
    a.to_parquet(path, index=False)
    return a


def lagged_arrivals(arr):
    """Arrivals in hour h-1 aligned to hour h (drivers freed just before the hour are its available supply)."""
    ts = arr.Date + pd.to_timedelta(arr.Hour + 1, unit="h")
    return pd.DataFrame({"ZoneID": arr.ZoneID.values, "Date": ts.dt.normalize().values, "Hour": ts.dt.hour.values,
                         "ArrLag": arr.Arrivals.values})


def supply_elasticity(zb, arr):
    """log(avg clean wait) on log(driver arrivals in the previous hour), holding log(pickups) fixed, with
    zone x weekday x hour and date x hour fixed effects, weighted by clean trips. Estimated per zone-supply tier
    (quartiles of mean arrivals per hour). 90% CI from a day-clustered bootstrap.
    Measurement noise in arrivals biases the estimate toward zero, so it is a conservative (small) effect."""
    g = zb[~zb.ZoneID.isin(AIRPORT_ZONES)].groupby(["ZoneID", "Date", "Hour"]).agg(
        C=("CleanTrips", "sum"), W=("WaitMinClean", "sum"), N=("Trips", "sum")).reset_index()
    g = g.merge(lagged_arrivals(arr), on=["ZoneID", "Date", "Hour"], how="inner")
    g = g[(g.C >= 5) & (g.ArrLag >= 3)].reset_index(drop=True)
    za = g.groupby("ZoneID").ArrLag.mean()
    tier_of = pd.qcut(za, 4, labels=False).astype(int)
    edges = pd.qcut(za, 4, retbins=True)[1]
    g["Tier"] = g.ZoneID.map(tier_of).values
    w = g.C.values.astype(float)
    k1 = (g.ZoneID * 1000 + g.Date.dt.day_of_week * 24 + g.Hour).values
    k2 = (g.Date.dt.day_of_year * 24 + g.Hour).values

    def demean(v):
        v = v.astype(float).copy()
        for _ in range(10):
            for k in (k1, k2):
                v = v - pd.Series(v * w).groupby(k).transform("sum").values / pd.Series(w).groupby(k).transform("sum").values
        return v
    Y, X, Z = demean(np.log(g.W / g.C).values), demean(np.log(g.ArrLag).values), demean(np.log(g.N).values)
    sw = np.sqrt(w)

    def fit(idx):
        A = np.c_[X[idx], Z[idx]] * sw[idx, None]
        return np.linalg.lstsq(A, Y[idx] * sw[idx], rcond=None)[0][0]
    days = g.Date.values
    by_day = {u: np.where(days == u)[0] for u in np.unique(days)}
    uds = np.array(list(by_day))
    rng = np.random.default_rng(11)
    draws = [rng.choice(uds, len(uds)) for _ in range(80)]
    out = {"overall": {}, "tiers": {}}
    bs = [fit(np.concatenate([by_day[u] for u in dr])) for dr in draws]
    out["overall"] = {"beta": round(float(fit(np.arange(len(g)))), 4),
                      "ci90": [round(float(x), 4) for x in np.percentile(bs, [5, 95])]}
    tiers = g.Tier.values
    for t in range(4):
        idx_t = np.where(tiers == t)[0]
        day_t = {u: ix[tiers[ix] == t] for u, ix in by_day.items()}
        bs_t = [fit(np.concatenate([day_t[u] for u in dr])) for dr in draws]
        out["tiers"][t] = {"beta": round(float(fit(idx_t)), 4),
                           "ci90": [round(float(x), 4) for x in np.percentile(bs_t, [5, 95])],
                           "zones": int((tier_of == t).sum()),
                           "arrivals_per_hour": [round(float(edges[t]), 1), round(float(edges[t + 1]), 1)]}
    out["n_zone_hours"] = int(len(g))
    return out, tier_of


def share_at_least(buckets, t):
    """Share of trips (rows = slots, cols = 1-minute wait buckets 0..29) with wait >= t minutes, linear within a bucket."""
    nb = buckets.shape[1]
    t = np.clip(np.asarray(t, dtype=float) * np.ones(len(buckets)), 0, nb)
    m = np.floor(t).astype(int)
    tail = np.concatenate([np.cumsum(buckets[:, ::-1], axis=1)[:, ::-1], np.zeros((len(buckets), 1))], axis=1)
    rows = np.arange(len(buckets))
    above = tail[rows, np.minimum(m + 1, nb)]
    partial = np.where(m >= nb, 0.0, buckets[rows, np.minimum(m, nb - 1)] * (m + 1 - t))
    return (above + partial) / np.maximum(buckets.sum(axis=1), 1)


PLAN_MIN_TRIPS7D, PLAN_MIN_ATRISK = 150, 15     # volume floor: below this a slot is a coverage-policy question, not a staffing one
STEP_SHARE, N_STEPS = 0.10, 10                  # extra driver-hours added in steps of 10% of the slot's own weekly arrivals


def build_plan(zb, zone_fc, end, arr, elas, tier_of):
    recent = zb[(zb.Date > end - pd.Timedelta(days=28)) & ~zb.ZoneID.isin(AIRPORT_ZONES)].copy()
    recent["Band"] = BAND_OF[recent.Hour.values]
    agg = {"Trips28": ("Trips", "sum"), "Clean28": ("CleanTrips", "sum"), "Wait": ("WaitMinClean", "sum"),
           "TripSec": ("TripSec", "sum"), "Fare": ("RiderFare", "sum")}
    agg.update({c_: (c_, "sum") for c_ in WM})
    r = recent.groupby(["ZoneID", "Band"]).agg(**agg).reset_index()
    la = lagged_arrivals(arr)
    la = la[(la.Date > end - pd.Timedelta(days=28)) & (la.Date <= end)].copy()
    la["Band"] = BAND_OF[la.Hour.values]
    r = r.merge(la.groupby(["ZoneID", "Band"]).ArrLag.sum().rename("Arr28").reset_index(), on=["ZoneID", "Band"], how="left")
    p = r.merge(zone_fc, on=["ZoneID", "Band"])
    p = p[(p.Clean28 >= 100) & (p.Arr28 > 0)].copy().reset_index(drop=True)
    B = p[WM].to_numpy(dtype=float)
    p["LongWaitRate"] = share_at_least(B, LONG_WAIT_MIN)
    p["AvgWaitMin"] = p.Wait / p.Clean28
    p["AvgTripMin"] = p.TripSec / 60 / p.Trips28
    p["AvgFare"] = p.Fare / p.Trips28
    p["ForecastTrips7d"] = p.Forecast.round(0)
    p["TripsAtRisk7d"] = (p.Forecast * p.LongWaitRate).round(1)
    p["ArrivalsWeek"] = (p.Arr28 / 4).round(1)
    p["Tier"] = p.ZoneID.map(tier_of).fillna(0).astype(int)
    tb = {t: v["beta"] for t, v in elas["tiers"].items()}
    tlo = {t: v["ci90"][0] for t, v in elas["tiers"].items()}   # more negative = bigger effect
    thi = {t: v["ci90"][1] for t, v in elas["tiers"].items()}
    p["Beta"] = p.Tier.map(tb)
    p["InPlan"] = ((p.ForecastTrips7d >= PLAN_MIN_TRIPS7D) & (p.TripsAtRisk7d >= PLAN_MIN_ATRISK)).astype(int)
    p["BandSort"] = p.Band.map({n_: i for i, (n_, *_r) in enumerate(BANDS)})
    p["SlotKey"] = p.ZoneID.astype(int) * 10 + p.BandSort.astype(int)
    lw0 = p.LongWaitRate.to_numpy()
    fc = p.Forecast.to_numpy()
    arrw = p.ArrivalsWeek.to_numpy()

    def rescued(beta, frac):
        f = (1 + frac) ** np.asarray(beta, dtype=float)       # wait multiplier after adding frac x weekly arrivals
        return fc * (lw0 - share_at_least(B, LONG_WAIT_MIN / f))
    mech = lw0 * 60 / (5 + p.AvgTripMin.to_numpy())           # best case: every positioned driver serves at-risk riders
    steps = []
    prev = {k: np.zeros(len(p)) for k in ("m", "lo", "hi", "best")}
    for k in range(1, N_STEPS + 1):
        frac = STEP_SHARE * k
        cur = {"m": rescued(p.Beta, frac), "lo": rescued(p.Tier.map(thi), frac), "hi": rescued(p.Tier.map(tlo), frac),
               "best": np.minimum(p.TripsAtRisk7d.to_numpy(), arrw * frac * mech)}
        steps.append(pd.DataFrame({"SlotKey": p.SlotKey, "ZoneID": p.ZoneID, "Step": k, "Hours": arrw * STEP_SHARE,
                                   "Rescued": cur["m"] - prev["m"], "RescuedLo": cur["lo"] - prev["lo"],
                                   "RescuedHi": cur["hi"] - prev["hi"], "RescuedBest": cur["best"] - prev["best"],
                                   "InPlan": p.InPlan}))
        prev = cur
    st = pd.concat(steps, ignore_index=True)
    st = st[st.InPlan == 1].drop(columns="InPlan")
    st["Rate"] = st.Rescued / st.Hours
    st = st.sort_values(["SlotKey", "Step"])
    st["RateAdj"] = st.groupby("SlotKey").Rate.cummin()          # keeps each slot's steps in order (concave returns)
    st = st.sort_values(["RateAdj", "SlotKey", "Step"], ascending=[False, True, True]).reset_index(drop=True)
    st["Order"] = np.arange(1, len(st) + 1)
    st["CumHours"] = st.Hours.cumsum()
    first = st.groupby("SlotKey").Order.min()
    p["Rank"] = p.SlotKey.map(first.rank(method="first")).fillna(0).astype(int)
    p["FirstStepRate"] = p.SlotKey.map(st[st.Step == 1].set_index("SlotKey").Rate).fillna(0)
    p = p.rename(columns={"Band": "TimeBand"})
    plan = p[["SlotKey", "ZoneID", "TimeBand", "BandSort", "Trips28", "ForecastTrips7d", "AvgWaitMin", "LongWaitRate",
              "TripsAtRisk7d", "AvgTripMin", "ArrivalsWeek", "Tier", "Beta", "InPlan", "Rank", "FirstStepRate", "AvgFare"]].copy()
    for c_ in ["AvgWaitMin", "LongWaitRate", "AvgTripMin", "Beta", "FirstStepRate", "AvgFare"]:
        plan[c_] = plan[c_].astype(float).round(4)
    st = st[["SlotKey", "ZoneID", "Step", "Order", "Hours", "CumHours", "Rescued", "RescuedLo", "RescuedHi", "RescuedBest", "Rate"]].copy()
    for c_ in ["Hours", "CumHours", "Rescued", "RescuedLo", "RescuedHi", "RescuedBest", "Rate"]:
        st[c_] = st[c_].astype(float).round(4)
    total_h = float(st.Hours.sum())
    grid = np.unique(np.r_[np.linspace(0, min(total_h, max(BUDGETS)), 41), [b_ for b_ in BUDGETS if b_ <= total_h]]).round(0)

    def upto(b_, col):
        full = st[st.CumHours <= b_]
        nxt = st[st.CumHours > b_].head(1)
        part = 0.0
        if len(nxt):
            used = full.Hours.sum() if len(full) else 0.0
            part = float((b_ - used) / nxt.Hours.iloc[0] * nxt[col].iloc[0])
        return float(full[col].sum()) + part
    curve = pd.DataFrame({"BudgetHours": grid})
    for col in ["Rescued", "RescuedLo", "RescuedHi", "RescuedBest"]:
        curve[col] = [round(upto(b_, col), 1) for b_ in curve.BudgetHours]
    atrisk = float(plan.loc[plan.InPlan == 1, "TripsAtRisk7d"].sum())
    curve["Coverage"] = (curve.Rescued / atrisk).round(5)
    curve["CoverageBest"] = (curve.RescuedBest / atrisk).round(5)
    summary = {"slots": int(len(plan)), "slots_in_plan": int(plan.InPlan.sum()),
               "structural_slots": int(((plan.InPlan == 0) & (plan.LongWaitRate >= 0.2)).sum()),
               "max_hours": round(total_h), "at_risk_in_plan": round(atrisk),
               "at_risk_all": round(float(plan.TripsAtRisk7d.sum())), "floor_trips7d": PLAN_MIN_TRIPS7D,
               "floor_atrisk": PLAN_MIN_ATRISK}
    return plan, st, curve, summary


# ----------------------------------------------------------------------------- main
def main():
    zone = build_zones()
    cache = RAW / "_agg_cache_v2"
    if (cache / "zh.parquet").exists():
        zh = pd.read_parquet(cache / "zh.parquet"); od = pd.read_parquet(cache / "od.parquet")
        stats = json.loads((cache / "stats.json").read_text())
    else:
        zhs, ods, stats = [], [], {}
        for m in MONTHS:
            zh, od, st = aggregate_month(RAW / f"fhvhv_tripdata_{m}.parquet", m)
            zhs.append(zh); ods.append(od); stats[m] = st
        zh = pd.concat(zhs).reset_index().rename(columns={"PULocationID": "ZoneID"})
        od = pd.concat(ods).groupby(level=[0, 1]).sum().reset_index().rename(
            columns={"PULocationID": "PickupZoneID", "DOLocationID": "DropZoneID"})
        cache.mkdir(exist_ok=True)
        zh.to_parquet(cache / "zh.parquet"); od.to_parquet(cache / "od.parquet")
        (cache / "stats.json").write_text(json.dumps(stats))
    end = zh.Date.max()
    zb = zh.merge(zone[["ZoneID", "Borough"]], on="ZoneID")
    print("forecasting...", flush=True)
    chart, zone_fc, card = forecast(zb, end)
    print("supply elasticity...", flush=True)
    arr = build_arrivals(cache)
    elas, tier_of = supply_elasticity(zb, arr)
    print(json.dumps(elas), flush=True)
    print("plan...", flush=True)
    plan, steps, curve, plan_summary = build_plan(zb, zone_fc, end, arr, elas, tier_of)
    print("weather...", flush=True)
    wfx, wx = weather_effects(zb)
    tot = {k: sum(v[k] for v in stats.values()) for k in ("raw", "kept", "airport", "scheduled")}
    card.update({"data": stats, "totals": tot,
                 "service_rules": f"Clean trips exclude airport pickups (EWR, JFK, LGA) and request-to-pickup gaps of "
                                  f"{SCHEDULED_MIN}+ min (likely scheduled). Long wait = {LONG_WAIT_MIN}+ min.",
                 "plan_rule": "Extra driver-hours added in steps of 10% of a slot's weekly driver arrivals; rescues = forecast trips x drop in "
                              "10+ min share when waits scale by (1 + extra/arrivals)^elasticity; steps filled best-first",
                 "elasticity": elas, "plan": plan_summary,
                 "weather_method": "OLS on log outcome with wet-hour dummy + hour-of-week + date fixed effects, per borough; 90% CI from 120 day-clustered bootstrap draws"})
    # ---- write (Parquet for facts, small CSV-free)
    zh["DateHourKey"] = zh.Date.dt.strftime("%Y%m%d").astype("int64") * 100 + zh.Hour.astype("int64")
    for c in ["WaitMinClean", "Miles", "BaseFare", "RiderFare", "DriverPay", "Tips", "BaseFarePI", "ExpectedFarePI", "DriverMin"]:
        zh[c] = zh[c].astype("float64").round(2)
    zh["Hour"] = zh.Hour.astype("int64")
    for c in ["Trips", "CleanTrips", "AirportTrips", "ScheduledTrips", "PriceTrips", "PremiumTrips", "Shared"] + WM:
        zh[c] = zh[c].astype("int64")
    zh["TripSec"] = zh.TripSec.astype("int64")
    zh.to_parquet(OUT / "fact_zone_hour.parquet", index=False)
    od.astype({"PickupZoneID": "int64", "DropZoneID": "int64", "Trips": "int64"}).to_parquet(OUT / "fact_od.parquet", index=False)
    zone.to_parquet(OUT / "dim_zone.parquet", index=False)
    chart.round(1).to_parquet(OUT / "fact_forecast.parquet", index=False)
    plan.to_parquet(OUT / "fact_plan.parquet", index=False)
    steps.to_parquet(OUT / "fact_plan_step.parquet", index=False)
    curve.to_parquet(OUT / "fact_plan_curve.parquet", index=False)
    wfx.round(4).to_parquet(OUT / "fact_weather_effect.parquet", index=False)
    (OUT / "model_card.json").write_text(json.dumps(card, indent=2, default=str))
    for old in OUT.glob("*.csv"):
        old.unlink()
    long_share = zh[[f"WM{k}" for k in range(LONG_WAIT_MIN, SCHEDULED_MIN)]].sum().sum() / zh.CleanTrips.sum()
    print(json.dumps({k: card[k] for k in ("selected", "validation_wape", "test_wape", "diff_vs_naive_ci90",
                                            "diff_vs_ml_ci90", "borough_day_ape_p50", "borough_day_ape_p90")}, indent=1))
    print("totals:", tot, " clean long-wait share:", round(long_share, 4))
    print("plan:", plan_summary)
    print(curve[curve.BudgetHours.isin(BUDGETS)].to_string())
    print(wfx.to_string())


if __name__ == "__main__":
    main()
