"""
Rapido Ride Intelligence - synthetic data generator.

Builds a realistic, internally consistent dataset for 8 Indian cities:
  dim_zone.csv            48 zones (real neighbourhood names, approx lat/long)
  dim_driver.csv          driver master
  dim_weather.csv         city x day weather
  fact_trips.csv          one row per ride request (completed / cancelled / no driver)
  fact_supply.csv         zone x day x hour driver supply (online vs busy minutes)
  fact_forecast.csv       ML daily demand forecast per city (backtest + next 14 days)
  fact_allocation.csv     driver re-allocation recommendations per zone x time band

Run:  python scripts/01_generate_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261126)
OUT = Path(__file__).resolve().parents[1] / "Data"
OUT.mkdir(exist_ok=True)

START = pd.Timestamp("2025-12-01")
END = pd.Timestamp("2026-11-25")          # last actual day (today = 2026-11-26)
DAYS = pd.date_range(START, END, freq="D")
SCALE = 1.30                               # global volume knob (~620k requests)

# ---------------------------------------------------------------- zones
CITIES = {
    # city: (weight, base lat, base lon, rain-prone months)
    "Bengaluru": (1.00, 12.97, 77.59, [6, 7, 8, 9, 10]),
    "Hyderabad": (0.78, 17.39, 78.48, [7, 8, 9]),
    "Delhi NCR": (0.85, 28.61, 77.21, [7, 8]),
    "Mumbai":    (0.70, 19.08, 72.88, [6, 7, 8, 9]),
    "Chennai":   (0.62, 13.08, 80.27, [10, 11, 12]),
    "Pune":      (0.55, 18.52, 73.86, [6, 7, 8, 9]),
    "Kolkata":   (0.48, 22.57, 88.36, [6, 7, 8, 9]),
    "Jaipur":    (0.36, 26.91, 75.79, [7, 8]),
}
ZONES = [
    ("Bengaluru", "Koramangala", "Business District", 12.935, 77.624, 1.25),
    ("Bengaluru", "Whitefield", "Tech Park", 12.970, 77.750, 1.35),
    ("Bengaluru", "Electronic City", "Tech Park", 12.845, 77.660, 1.10),
    ("Bengaluru", "Indiranagar", "Nightlife & Dining", 12.978, 77.640, 1.05),
    ("Bengaluru", "Majestic", "Transit Hub", 12.977, 77.572, 1.20),
    ("Bengaluru", "Jayanagar", "Residential", 12.925, 77.583, 0.80),
    ("Hyderabad", "HITEC City", "Tech Park", 17.445, 78.377, 1.40),
    ("Hyderabad", "Gachibowli", "Tech Park", 17.440, 78.348, 1.15),
    ("Hyderabad", "Secunderabad", "Transit Hub", 17.439, 78.498, 1.05),
    ("Hyderabad", "Banjara Hills", "Nightlife & Dining", 17.415, 78.435, 0.95),
    ("Hyderabad", "Kukatpally", "Residential", 17.494, 78.399, 0.85),
    ("Hyderabad", "Charminar", "Market", 17.361, 78.474, 0.90),
    ("Delhi NCR", "Connaught Place", "Business District", 28.631, 77.217, 1.25),
    ("Delhi NCR", "Cyber City Gurugram", "Tech Park", 28.495, 77.089, 1.35),
    ("Delhi NCR", "Noida Sector 62", "Tech Park", 28.627, 77.365, 1.05),
    ("Delhi NCR", "Lajpat Nagar", "Market", 28.568, 77.243, 0.95),
    ("Delhi NCR", "Hauz Khas", "Nightlife & Dining", 28.549, 77.200, 0.90),
    ("Delhi NCR", "New Delhi Rly Stn", "Transit Hub", 28.643, 77.219, 1.15),
    ("Mumbai", "Andheri East", "Business District", 19.115, 72.870, 1.30),
    ("Mumbai", "Bandra Kurla Complex", "Business District", 19.066, 72.865, 1.20),
    ("Mumbai", "Powai", "Tech Park", 19.118, 72.906, 1.00),
    ("Mumbai", "Dadar", "Transit Hub", 19.018, 72.843, 1.15),
    ("Mumbai", "Lower Parel", "Nightlife & Dining", 18.996, 72.830, 0.95),
    ("Mumbai", "Borivali", "Residential", 19.231, 72.857, 0.80),
    ("Chennai", "T. Nagar", "Market", 13.042, 80.234, 1.15),
    ("Chennai", "OMR Sholinganallur", "Tech Park", 12.901, 80.228, 1.30),
    ("Chennai", "Guindy", "Business District", 13.007, 80.213, 1.00),
    ("Chennai", "Chennai Central", "Transit Hub", 13.083, 80.275, 1.10),
    ("Chennai", "Anna Nagar", "Residential", 13.085, 80.210, 0.85),
    ("Chennai", "Velachery", "Residential", 12.976, 80.221, 0.80),
    ("Pune", "Hinjewadi", "Tech Park", 18.591, 73.738, 1.35),
    ("Pune", "Kharadi", "Tech Park", 18.551, 73.935, 1.10),
    ("Pune", "Koregaon Park", "Nightlife & Dining", 18.536, 73.893, 0.95),
    ("Pune", "Shivajinagar", "Transit Hub", 18.530, 73.847, 1.05),
    ("Pune", "Kothrud", "Residential", 18.507, 73.807, 0.80),
    ("Pune", "Camp", "Market", 18.514, 73.878, 0.85),
    ("Kolkata", "Salt Lake Sector V", "Tech Park", 22.577, 88.433, 1.25),
    ("Kolkata", "Park Street", "Nightlife & Dining", 22.553, 88.352, 1.00),
    ("Kolkata", "Howrah", "Transit Hub", 22.585, 88.342, 1.20),
    ("Kolkata", "New Market", "Market", 22.560, 88.351, 0.95),
    ("Kolkata", "Gariahat", "Residential", 22.518, 88.366, 0.80),
    ("Kolkata", "New Town", "Residential", 22.592, 88.484, 0.85),
    ("Jaipur", "MI Road", "Market", 26.916, 75.807, 1.10),
    ("Jaipur", "Malviya Nagar", "Residential", 26.854, 75.814, 0.90),
    ("Jaipur", "Jaipur Junction", "Transit Hub", 26.920, 75.788, 1.15),
    ("Jaipur", "Sitapura", "Tech Park", 26.778, 75.845, 0.95),
    ("Jaipur", "Vaishali Nagar", "Residential", 26.911, 75.743, 0.85),
    ("Jaipur", "C-Scheme", "Business District", 26.904, 75.800, 1.00),
]
zone = pd.DataFrame(ZONES, columns=["City", "Zone", "ZoneType", "Latitude", "Longitude", "Popularity"])
zone.insert(0, "ZoneID", np.arange(101, 101 + len(zone)))
zone["Region"] = zone["City"].map({
    "Bengaluru": "South", "Hyderabad": "South", "Chennai": "South", "Delhi NCR": "North",
    "Jaipur": "North", "Mumbai": "West", "Pune": "West", "Kolkata": "East"})
# Structural under-supply: some zones get fewer drivers than demand needs (the "supply gaps" story)
supply_bias = {"Whitefield": 0.72, "Cyber City Gurugram": 0.70, "HITEC City": 0.76, "Hinjewadi": 0.74,
               "OMR Sholinganallur": 0.78, "Howrah": 0.80, "New Delhi Rly Stn": 0.82, "Andheri East": 0.85,
               "Jayanagar": 1.25, "Kothrud": 1.30, "Anna Nagar": 1.22, "Gariahat": 1.28, "Borivali": 1.20,
               "Malviya Nagar": 1.18, "Kukatpally": 1.15, "Velachery": 1.18}
zone["SupplyBias"] = zone["Zone"].map(supply_bias).fillna(1.0)
zone["CityWeight"] = zone["City"].map({c: v[0] for c, v in CITIES.items()})

# ---------------------------------------------------------------- hourly profiles by zone type
H = np.arange(24)
def bump(c, w, h=1.0):
    d = np.minimum(np.abs(H - c), 24 - np.abs(H - c))
    return h * np.exp(-(d ** 2) / (2 * w ** 2))
base_night = 0.08
PROFILE = {
    "Tech Park":          base_night + bump(9, 1.3, 1.0) + bump(18.8, 1.6, 1.15) + bump(13.5, 1.5, 0.25),
    "Business District":  base_night + bump(9.2, 1.4, 0.95) + bump(18.5, 1.8, 1.0) + bump(13.5, 2, 0.35),
    "Transit Hub":        base_night + 0.12 + bump(7, 2, 0.8) + bump(19.5, 2.5, 0.9) + bump(23, 1.5, 0.35),
    "Residential":        base_night + bump(8.3, 1.4, 1.0) + bump(19.8, 2.0, 0.75) + bump(12, 2, 0.2),
    "Market":             base_night + bump(12.5, 3.0, 0.75) + bump(18.5, 2.2, 0.95),
    "Nightlife & Dining": base_night + 0.05 + bump(13.5, 1.5, 0.35) + bump(21.5, 2.2, 1.1) + bump(1, 1.3, 0.45),
}
WEEKEND_PROFILE = {  # weekends: flatter mornings, busier evenings for leisure zones
    "Tech Park": 0.35, "Business District": 0.45, "Transit Hub": 1.05,
    "Residential": 0.95, "Market": 1.30, "Nightlife & Dining": 1.40,
}
for k in PROFILE:
    PROFILE[k] = PROFILE[k] / PROFILE[k].sum()
WEEKEND_SHAPE = base_night + bump(11.5, 3, 0.7) + bump(19.5, 2.6, 1.0) + bump(23.5, 1.6, 0.3)
WEEKEND_SHAPE = WEEKEND_SHAPE / WEEKEND_SHAPE.sum()

# ---------------------------------------------------------------- weather (city x day)
COND_ORDER = ["Clear", "Partly Cloudy", "Overcast", "Light Rain", "Heavy Rain", "Fog", "Heatwave"]
wrows = []
for city, (_, lat, _, rain_months) in CITIES.items():
    north = lat > 24
    for d in DAYS:
        m = d.month
        p = np.array([0.50, 0.25, 0.10, 0.06, 0.02, 0.0, 0.0])
        if m in rain_months:
            p = np.array([0.12, 0.20, 0.18, 0.30, 0.20, 0.0, 0.0])
        if north and m in (12, 1):
            p = np.array([0.30, 0.15, 0.15, 0.03, 0.0, 0.37, 0.0])
        if m in (4, 5) and city not in ("Bengaluru",):
            p = np.array([0.45, 0.15, 0.05, 0.02, 0.01, 0.0, 0.32])
        p = p / p.sum()
        cond = RNG.choice(COND_ORDER, p=p)
        seasonal = {12: 21, 1: 19, 2: 23, 3: 28, 4: 32, 5: 34, 6: 31, 7: 29, 8: 28, 9: 28, 10: 27, 11: 24}[m]
        temp = seasonal + (6 if not north and m in (12, 1) else 0) - (5 if north and m in (12, 1) else 0)
        temp += {"Heatwave": 7, "Heavy Rain": -4, "Light Rain": -2, "Fog": -3}.get(cond, 0) + RNG.normal(0, 1.5)
        rain = {"Light Rain": RNG.gamma(2, 3), "Heavy Rain": RNG.gamma(4, 9)}.get(cond, 0.0)
        wrows.append((f"{city}|{d:%Y%m%d}", city, d.date(), cond, round(temp, 1), round(rain, 1)))
weather = pd.DataFrame(wrows, columns=["CityDateKey", "City", "Date", "WeatherCondition", "AvgTempC", "RainfallMM"])
weather["WeatherSort"] = weather["WeatherCondition"].map({c: i for i, c in enumerate(COND_ORDER)})
weather["IsRainy"] = weather["WeatherCondition"].isin(["Light Rain", "Heavy Rain"]).map({True: "Rainy", False: "Dry"})
W_DEMAND = {"Clear": 1.0, "Partly Cloudy": 1.0, "Overcast": 1.03, "Light Rain": 1.18, "Heavy Rain": 1.32,
            "Fog": 0.95, "Heatwave": 1.10}
W_SUPPLY = {"Clear": 1.0, "Partly Cloudy": 1.0, "Overcast": 0.98, "Light Rain": 0.86, "Heavy Rain": 0.68,
            "Fog": 0.85, "Heatwave": 0.88}
wkey = weather.set_index("CityDateKey")["WeatherCondition"].to_dict()

# ---------------------------------------------------------------- day-level demand multipliers
FESTIVE = {  # date: multiplier (city-agnostic)
    "2025-12-24": 1.15, "2025-12-25": 1.2, "2025-12-31": 1.45, "2026-01-01": 0.8, "2026-01-26": 0.8,
    "2026-03-04": 0.75, "2026-03-20": 1.1, "2026-08-15": 0.8, "2026-08-28": 1.1, "2026-09-14": 1.2,
    "2026-10-02": 0.85, "2026-10-19": 1.25, "2026-10-20": 1.3, "2026-11-06": 1.25, "2026-11-07": 1.35,
    "2026-11-08": 0.85, "2026-11-09": 1.2,
}
FESTIVE = {pd.Timestamp(k): v for k, v in FESTIVE.items()}
t = np.arange(len(DAYS))
growth = 1 + 0.42 * t / len(DAYS)                      # business growing ~42% YoY run-rate
month_season = {12: 1.02, 1: 0.95, 2: 0.97, 3: 1.0, 4: 0.98, 5: 0.94, 6: 1.0, 7: 1.04, 8: 1.05,
                9: 1.03, 10: 1.08, 11: 1.10}
DOW = {0: 1.02, 1: 1.04, 2: 1.05, 3: 1.05, 4: 1.12, 5: 0.92, 6: 0.80}

# ---------------------------------------------------------------- expected requests zone x day x hour
BASE_PER_ZONE_DAY = 33.0 * SCALE
zdh = []
for zi, z in zone.iterrows():
    for di, d in enumerate(DAYS):
        cond = wkey[f"{z.City}|{d:%Y%m%d}"]
        is_we = d.day_of_week >= 5
        lvl = (BASE_PER_ZONE_DAY * z.CityWeight * z.Popularity * growth[di] * month_season[d.month]
               * DOW[d.day_of_week] * FESTIVE.get(d, 1.0) * W_DEMAND[cond])
        if is_we:
            lvl *= WEEKEND_PROFILE[z.ZoneType]
            shape = 0.55 * WEEKEND_SHAPE + 0.45 * PROFILE[z.ZoneType]
        else:
            shape = PROFILE[z.ZoneType]
        lam = lvl * shape * RNG.lognormal(0, 0.08, 24)
        zdh.append((zi, di, lam))
lam_arr = np.zeros((len(zone), len(DAYS), 24))
for zi, di, lam in zdh:
    lam_arr[zi, di] = lam
req_counts = RNG.poisson(lam_arr)
print("total requests:", req_counts.sum())

# ---------------------------------------------------------------- supply (driver minutes online) zone x day x hour
# Supply follows a *smoothed, lagging* version of demand (drivers log in by habit, not by need)
SUPPLY_HOUR = base_night + bump(10, 3.5, 0.9) + bump(17.5, 3.5, 0.85) + 0.25
SUPPLY_HOUR = SUPPLY_HOUR / SUPPLY_HOUR.sum()
mins_needed_per_req = 34.0                    # avg pickup + ride minutes
target_util = 0.80
online_min = np.zeros_like(lam_arr)
for zi, z in zone.iterrows():
    for di, d in enumerate(DAYS):
        cond = wkey[f"{z.City}|{d:%Y%m%d}"]
        day_need = lam_arr[zi, di].sum() * mins_needed_per_req / target_util
        # drivers grow slower than demand -> utilisation creeps up over the year
        lag = 1 - 0.10 * di / len(DAYS)
        blend = 0.62 * lam_arr[zi, di] / lam_arr[zi, di].sum() + 0.38 * SUPPLY_HOUR
        online_min[zi, di] = (day_need * blend * z.SupplyBias * lag * W_SUPPLY[cond]
                              * RNG.lognormal(0, 0.10, 24))
supply_ratio = online_min / np.maximum(lam_arr * mins_needed_per_req, 0.5)   # ~1.25 means comfortable

# ---------------------------------------------------------------- drivers
VEHICLES = ["Bike Taxi", "Auto", "Cab Economy", "Cab Premium", "Bike Parcel"]
VEH_MIX = np.array([0.52, 0.24, 0.13, 0.04, 0.07])
VEH_FARE = {  # base, per km, per min
    "Bike Taxi": (20, 6.0, 0.6), "Auto": (30, 12.0, 1.0), "Cab Economy": (55, 15.0, 1.6),
    "Cab Premium": (90, 21.0, 2.2), "Bike Parcel": (30, 7.5, 0.5)}
FIRST = ["Aarav", "Vihaan", "Arjun", "Rohit", "Imran", "Suresh", "Ravi", "Manoj", "Karthik", "Deepak", "Faisal",
         "Gurpreet", "Harish", "Jitendra", "Kiran", "Lokesh", "Mohit", "Naveen", "Prakash", "Rahul", "Sandeep",
         "Tarun", "Umesh", "Vikram", "Yusuf", "Zubair", "Anil", "Bharat", "Chetan", "Dinesh", "Ganesh", "Hemant",
         "Irfan", "Jagdish", "Kamal", "Lalit", "Mahesh", "Nitin", "Pawan", "Rajesh", "Sachin", "Sunil", "Ajay",
         "Priya", "Lakshmi", "Meena", "Sana", "Kavya", "Asha", "Rekha"]
LAST = ["Kumar", "Sharma", "Reddy", "Singh", "Khan", "Patel", "Nair", "Das", "Yadav", "Gowda", "Iyer", "Verma",
        "Rao", "Shaikh", "Mehta", "Ghosh", "Pillai", "Chauhan", "Mishra", "Naidu", "Banerjee", "Jain", "Gupta"]
drv_rows = []
did = 500001
city_drivers = {}
for city, (w, *_r) in CITIES.items():
    n = int(900 * w)
    vt = RNG.choice(VEHICLES, n, p=VEH_MIX)
    join = START - pd.to_timedelta(RNG.integers(0, 1100, n), "D")
    # some drivers onboard during the year
    late = RNG.random(n) < 0.28
    join = np.where(late, (START + pd.to_timedelta(RNG.integers(0, 330, n), "D")).values, join.values)
    rating = np.clip(RNG.normal(4.55, 0.22, n), 3.2, 5.0).round(2)
    ids = np.arange(did, did + n)
    did += n
    city_drivers[city] = {v: ids[vt == v] for v in VEHICLES}
    for i in range(n):
        drv_rows.append((int(ids[i]), f"{RNG.choice(FIRST)} {RNG.choice(LAST)}", city, vt[i],
                         pd.Timestamp(join[i]).date(), float(rating[i])))
driver = pd.DataFrame(drv_rows, columns=["DriverID", "DriverName", "City", "VehicleType", "JoinDate", "ProfileRating"])
driver["TenureDays"] = (END - pd.to_datetime(driver["JoinDate"])).dt.days
driver["TenureBand"] = pd.cut(driver["TenureDays"], [-1, 90, 180, 365, 730, 5000],
                              labels=["0-3 months", "3-6 months", "6-12 months", "1-2 years", "2+ years"]).astype(str)
driver["TenureBandSort"] = driver["TenureBand"].map(
    {"0-3 months": 1, "3-6 months": 2, "6-12 months": 3, "1-2 years": 4, "2+ years": 5})
driver["DriverTier"] = pd.cut(driver["ProfileRating"], [0, 4.2, 4.5, 4.75, 5.01],
                              labels=["Bronze", "Silver", "Gold", "Platinum"]).astype(str)
# driver "quality" skews per-driver trip share (power-law)
driver["Activity"] = RNG.pareto(2.2, len(driver)) + 0.3

# ---------------------------------------------------------------- explode requests to trip rows
zi_idx, di_idx, h_idx = np.nonzero(req_counts)
cnt = req_counts[zi_idx, di_idx, h_idx]
zi_r = np.repeat(zi_idx, cnt); di_r = np.repeat(di_idx, cnt); h_r = np.repeat(h_idx, cnt)
N = len(zi_r)
print("trip rows:", N)
z_city = zone["City"].values[zi_r]
z_type = zone["ZoneType"].values[zi_r]
ratio = supply_ratio[zi_r, di_r, h_r]
cond_r = np.array([wkey[f"{c}|{DAYS[d]:%Y%m%d}"] for c, d in zip(z_city, di_r)])
is_rain = np.isin(cond_r, ["Light Rain", "Heavy Rain"])
is_heavy = cond_r == "Heavy Rain"

# vehicle requested (rain shifts people from bikes to autos/cabs)
p_veh = np.tile(VEH_MIX, (N, 1))
p_veh[is_rain] = np.array([0.36, 0.32, 0.20, 0.06, 0.06])
p_veh[z_type == "Transit Hub"] = np.array([0.40, 0.33, 0.18, 0.05, 0.04])
cum = p_veh.cumsum(1)
u = RNG.random(N)[:, None]
veh_i = (u > cum).sum(1)
veh = np.array(VEHICLES)[veh_i]

# minute within hour + timestamp
minute = RNG.integers(0, 60, N)
req_ts = (DAYS.values[di_r] + pd.to_timedelta(h_r, "h").values + pd.to_timedelta(minute, "m").values)

# outcome: no-driver probability rises sharply when supply ratio is low
tight = np.clip(1.2 - ratio, 0, None)
p_nodriver = np.clip(0.012 + 0.42 * np.clip(1.05 - ratio, 0, None) ** 1.3 + 0.035 * is_heavy, 0, 0.55)
p_cxl_driver = 0.035 + 0.03 * is_rain + 0.02 * (veh == "Auto")
p_cxl_rider = 0.045 + 0.08 * np.clip(1.1 - ratio, 0, None)        # long ETA -> rider cancels
r = RNG.random(N)
status = np.where(r < p_nodriver, "No Driver Found",
          np.where(r < p_nodriver + p_cxl_rider, "Cancelled by Rider",
          np.where(r < p_nodriver + p_cxl_rider + p_cxl_driver, "Cancelled by Driver", "Completed")))
RIDER_REASONS = ["Driver too far / long ETA", "Changed plans", "Found another ride", "Booked by mistake",
                 "Fare higher than expected"]
DRIVER_REASONS = ["Pickup location unreachable", "Rider not responding", "Vehicle issue", "Rider asked to cancel",
                  "Destination too far"]
reason = np.full(N, "", dtype=object)
m_r = status == "Cancelled by Rider"
reason[m_r] = RNG.choice(RIDER_REASONS, m_r.sum(), p=[0.38, 0.22, 0.18, 0.10, 0.12])
m_d = status == "Cancelled by Driver"
reason[m_d] = RNG.choice(DRIVER_REASONS, m_d.sum(), p=[0.30, 0.28, 0.12, 0.18, 0.12])
reason[status == "No Driver Found"] = "No driver available"
reason[status == "Completed"] = "N/A"

# ETA to pickup (minutes) – worse when supply is tight / raining
eta = np.clip(RNG.gamma(3.0, 1.35, N) * (1 + 0.9 * tight) * (1 + 0.25 * is_rain), 1, 40).round(1)
eta[status == "No Driver Found"] = np.nan

# distance / duration
mean_km = {"Bike Taxi": 5.8, "Auto": 6.5, "Cab Economy": 11.5, "Cab Premium": 15.0, "Bike Parcel": 7.2}
km = np.clip(RNG.gamma(2.2, 1, N) * np.vectorize(mean_km.get)(veh) / 2.2, 0.8, 48).round(2)
night = (h_r >= 23) | (h_r <= 5)
peak = ((h_r >= 8) & (h_r <= 10)) | ((h_r >= 17) & (h_r <= 20))
speed = np.where(night, 27, np.where(peak, 15, 20)) * np.where(is_rain, 0.8, 1.0) * \
        np.where(z_city == "Bengaluru", 0.85, 1.0) * RNG.lognormal(0, 0.15, N)
dur = np.clip(km / speed * 60, 3, 180).round(1)

# surge: driven by supply tightness
surge = np.clip(1 + np.round(np.clip(1.15 - ratio, 0, None) * 1.3 + 0.15 * is_heavy + RNG.normal(0, 0.05, N), 1), 1, 2.5)
surge = np.round(surge * 4) / 4   # 0.25 steps

base = np.vectorize(lambda v: VEH_FARE[v][0])(veh)
pkm = np.vectorize(lambda v: VEH_FARE[v][1])(veh)
pmin = np.vectorize(lambda v: VEH_FARE[v][2])(veh)
gross = ((base + pkm * km + pmin * dur) * surge).round(0)
promo = RNG.random(N) < 0.22
discount = np.where(promo, np.minimum(gross * RNG.choice([0.1, 0.2, 0.3, 0.5], N, p=[0.35, 0.35, 0.2, 0.1]), 75), 0).round(0)
completed = status == "Completed"
gross = np.where(completed, gross, 0)
discount = np.where(completed, discount, 0)
net = gross - discount
commission = np.where(completed, (net * np.where(np.isin(veh, ["Cab Economy", "Cab Premium"]), 0.18, 0.12)).round(0), 0)
# Rapido-style subscription model: platform keeps a flat fee instead of % on 40% of trips
km = np.where(completed, km, 0)
dur = np.where(completed, dur, 0)
pay = RNG.choice(["UPI", "Cash", "Rapido Wallet", "Card"], N, p=[0.58, 0.27, 0.10, 0.05])
pay = np.where(completed, pay, "N/A")
rider_rating = np.where(completed & (RNG.random(N) < 0.62),
                        np.clip(np.round(RNG.normal(4.55, 0.55, N) - 0.03 * np.nan_to_num(eta), 0), 1, 5), np.nan)

# assign drivers (completed + driver-cancelled) – same city & vehicle, weighted by activity
driver_id = np.full(N, np.nan)
drv_act = driver.set_index("DriverID")["Activity"]
needs = completed | (status == "Cancelled by Driver") | (status == "Cancelled by Rider")
for city in CITIES:
    for v in VEHICLES:
        m = needs & (z_city == city) & (veh == v)
        pool = city_drivers[city][v]
        if m.sum() == 0 or len(pool) == 0:
            continue
        w = drv_act.loc[pool].values
        driver_id[m] = RNG.choice(pool, m.sum(), p=w / w.sum())

# riders: power-law repeat behaviour
n_riders = 210000
rider_w = RNG.pareto(1.6, n_riders) + 0.2
rider_id = RNG.choice(np.arange(1, n_riders + 1), N, p=rider_w / rider_w.sum()) + 9000000

# drop zone: mostly same city, random zone in city
city_zones = zone.groupby("City")["ZoneID"].apply(np.array).to_dict()
drop = np.empty(N, dtype=int)
for city, zs in city_zones.items():
    m = z_city == city
    drop[m] = RNG.choice(zs, m.sum())

trips = pd.DataFrame({
    "TripID": np.arange(1, N + 1) + 70000000,
    "RequestDateTime": pd.to_datetime(req_ts),
    "RequestDate": pd.to_datetime(DAYS.values[di_r]).date,
    "RequestHour": h_r,
    "PickupZoneID": zone["ZoneID"].values[zi_r],
    "DropZoneID": drop,
    "City": z_city,
    "CityDateKey": [f"{c}|{DAYS[d]:%Y%m%d}" for c, d in zip(z_city, di_r)],
    "VehicleType": veh,
    "TripStatus": status,
    "CancellationReason": reason,
    "DriverID": pd.array(driver_id, dtype="Int64"),
    "RiderID": rider_id,
    "PickupETAMin": eta,
    "DistanceKm": km,
    "DurationMin": dur,
    "SurgeMultiplier": surge,
    "GrossFare": gross,
    "Discount": discount,
    "NetFare": net,
    "PlatformCommission": commission,
    "PaymentMethod": pay,
    "RiderRating": rider_rating,
})
trips = trips.sort_values("RequestDateTime").reset_index(drop=True)
trips["TripID"] = np.arange(1, len(trips) + 1) + 70000000

# ---------------------------------------------------------------- supply fact (busy minutes from actual completed trips)
trips_c = trips[trips.TripStatus == "Completed"]
zid_to_i = {z: i for i, z in enumerate(zone.ZoneID)}
day_to_i = {d.date(): i for i, d in enumerate(DAYS)}
busy = np.zeros_like(online_min)
np.add.at(busy, (trips_c.PickupZoneID.map(zid_to_i).values, trips_c.RequestDate.map(day_to_i).values,
                 trips_c.RequestHour.values), (trips_c.DurationMin + trips_c.PickupETAMin.fillna(0)).values)
online_final = np.maximum(online_min, busy / 0.93)  # utilisation can't exceed ~93%
zz, dd, hh = np.meshgrid(np.arange(len(zone)), np.arange(len(DAYS)), H, indexing="ij")
supply = pd.DataFrame({
    "SupplyDate": pd.to_datetime(DAYS.values[dd.ravel()]).date,
    "SupplyHour": hh.ravel(),
    "ZoneID": zone["ZoneID"].values[zz.ravel()],
    "OnlineMinutes": online_final.ravel().round(1),
    "BusyMinutes": busy.ravel().round(1),
    "RequestsExpected": lam_arr.ravel().round(3),
})
supply["IdleMinutes"] = (supply["OnlineMinutes"] - supply["BusyMinutes"]).round(1)
supply["CityDateKey"] = zone.set_index("ZoneID").loc[supply.ZoneID, "City"].values + "|" + \
                        pd.to_datetime(supply.SupplyDate).dt.strftime("%Y%m%d").values

# ---------------------------------------------------------------- forecasting (city x day) with sklearn GBM
from sklearn.ensemble import HistGradientBoostingRegressor

daily = trips.groupby(["City", "RequestDate"]).size().rename("Requests").reset_index()
daily["RequestDate"] = pd.to_datetime(daily["RequestDate"])
wd = weather.copy(); wd["Date"] = pd.to_datetime(wd["Date"])
daily = daily.merge(wd[["City", "Date", "WeatherCondition"]], left_on=["City", "RequestDate"],
                    right_on=["City", "Date"]).drop(columns="Date")

FUTURE_DAYS = pd.date_range(END + pd.Timedelta(days=1), periods=14)
# next-14-day weather "forecast" for features
fw = []
for city, (_, lat, _, rain_months) in CITIES.items():
    for d in FUTURE_DAYS:
        p = np.array([0.45, 0.25, 0.12, 0.10, 0.03, 0.05 if lat > 24 else 0, 0])
        if city == "Chennai":
            p = np.array([0.15, 0.20, 0.20, 0.30, 0.15, 0, 0])
        p = p / p.sum()
        fw.append((city, d, RNG.choice(COND_ORDER, p=p)))
fw = pd.DataFrame(fw, columns=["City", "RequestDate", "WeatherCondition"])
fw["Requests"] = np.nan
allday = pd.concat([daily, fw], ignore_index=True).sort_values(["City", "RequestDate"]).reset_index(drop=True)

def feats(df):
    X = pd.DataFrame(index=df.index)
    X["dow"] = df.RequestDate.dt.day_of_week
    X["month"] = df.RequestDate.dt.month
    X["t"] = (df.RequestDate - START).dt.days
    X["city"] = df.City.astype("category").cat.codes
    X["wx"] = df.WeatherCondition.map({c: i for i, c in enumerate(COND_ORDER)})
    X["fest"] = df.RequestDate.map(lambda d: FESTIVE.get(d, 1.0))
    g = df.groupby("City")["Requests"]
    X["lag7"] = g.shift(7)
    X["lag14"] = g.shift(14)
    X["roll28"] = g.transform(lambda s: s.shift(7).rolling(28, min_periods=7).mean())
    return X

BACKTEST_START = END - pd.Timedelta(days=55)   # 8-week holdout
X = feats(allday)
train_m = (allday.RequestDate < BACKTEST_START) & allday.Requests.notna() & X.lag14.notna()
model = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, random_state=7)
model.fit(X[train_m], np.log(allday.loc[train_m, "Requests"]))

# backtest: one-step (lags known) predictions on holdout
bt_m = (allday.RequestDate >= BACKTEST_START) & allday.Requests.notna()
allday.loc[bt_m, "Forecast"] = np.exp(model.predict(X[bt_m]))
# refit on everything, roll forward recursively over the 14 future days
full_m = allday.Requests.notna() & X.lag14.notna()
model.fit(X[full_m], np.log(allday.loc[full_m, "Requests"]))
for d in FUTURE_DAYS:
    Xd = feats(allday)
    m = allday.RequestDate == d
    pred = np.exp(model.predict(Xd[m]))
    allday.loc[m, "Forecast"] = pred
    allday.loc[m, "Requests"] = pred      # recursive: feed forecast into later lags
allday.loc[allday.RequestDate.isin(FUTURE_DAYS), "Requests"] = np.nan
fc = allday[allday.Forecast.notna()].copy()
resid = (fc.Requests - fc.Forecast) / fc.Forecast
sigma = resid.std()
fc["ForecastLower"] = fc.Forecast * (1 - 1.64 * sigma)
fc["ForecastUpper"] = fc.Forecast * (1 + 1.64 * sigma)
fc["ForecastType"] = np.where(fc.Requests.isna(), "Future", "Backtest")
fc = fc.rename(columns={"RequestDate": "ForecastDate", "Requests": "ActualRequests"})
fc["CityDateKey"] = fc.City + "|" + fc.ForecastDate.dt.strftime("%Y%m%d")
fc = fc[["CityDateKey", "City", "ForecastDate", "ForecastType", "WeatherCondition", "ActualRequests",
         "Forecast", "ForecastLower", "ForecastUpper"]]
for c in ["Forecast", "ForecastLower", "ForecastUpper", "ActualRequests"]:
    fc[c] = fc[c].round(1)
mape = (np.abs(resid[fc.ForecastType == "Backtest"])).mean()
print(f"Backtest MAPE: {mape:.2%}")

# ---------------------------------------------------------------- allocation recommendations (zone x time band)
BANDS = [("Late Night", 0, 5), ("Early Morning", 5, 8), ("Morning Peak", 8, 11), ("Midday", 11, 16),
         ("Evening Peak", 16, 21), ("Night", 21, 24)]
last28 = supply[pd.to_datetime(supply.SupplyDate) > END - pd.Timedelta(days=28)].copy()
tr28 = trips[pd.to_datetime(trips.RequestDate) > END - pd.Timedelta(days=28)]
band_of = np.zeros(24, dtype=object)
for name, a, b in BANDS:
    band_of[a:b] = name
last28["TimeBand"] = band_of[last28.SupplyHour.values]
req28 = tr28.assign(TimeBand=band_of[tr28.RequestHour.values]).groupby(["PickupZoneID", "TimeBand"]).agg(
    Requests=("TripID", "size"), Unfulfilled=("TripStatus", lambda s: (s == "No Driver Found").sum()),
    Completed=("TripStatus", lambda s: (s == "Completed").sum()),
    AvgFare=("NetFare", lambda s: s[s > 0].mean())).reset_index().rename(columns={"PickupZoneID": "ZoneID"})
sup28 = last28.groupby(["ZoneID", "TimeBand"]).agg(OnlineMinutes=("OnlineMinutes", "sum"),
                                                     BusyMinutes=("BusyMinutes", "sum")).reset_index()
alloc = req28.merge(sup28, on=["ZoneID", "TimeBand"]).merge(zone[["ZoneID", "City", "Zone", "ZoneType"]], on="ZoneID")
band_hours = {n: b - a for n, a, b in BANDS}
alloc["Hours"] = alloc.TimeBand.map(band_hours) * 28
alloc["CurrentDriversAvg"] = (alloc.OnlineMinutes / 60 / alloc.Hours).round(2)
# forecast growth factor per city: next-7-day forecast vs last-7-day actual
nxt = fc[fc.ForecastType == "Future"].groupby("City").head(7).groupby("City").Forecast.sum()
lst = daily[daily.RequestDate > END - pd.Timedelta(days=7)].groupby("City").Requests.sum()
gf = (nxt / lst).rename("GrowthFactor")
alloc = alloc.merge(gf, left_on="City", right_index=True)
alloc["ForecastRequestsPerHr"] = (alloc.Requests / alloc.Hours * alloc.GrowthFactor).round(2)
alloc["RequiredDrivers"] = (alloc.ForecastRequestsPerHr * mins_needed_per_req / 60 / target_util).round(2)
alloc["DriverGap"] = (alloc.RequiredDrivers - alloc.CurrentDriversAvg).round(2)
alloc["GapPct"] = (alloc.DriverGap / alloc.RequiredDrivers).round(3)
alloc["Action"] = np.select([alloc.GapPct > 0.15, alloc.GapPct < -0.25],
                            ["Add drivers", "Release / reposition"], "Hold")
alloc["UnfulfilledRate"] = (alloc.Unfulfilled / alloc.Requests).round(4)
# revenue at stake per week: unfulfilled requests that extra supply would recover (~70%)
alloc["WeeklyRevenueAtStake"] = (alloc.Unfulfilled / 4 * 0.7 * alloc.AvgFare).round(0)
alloc["BandSort"] = alloc.TimeBand.map({n: i for i, (n, *_r) in enumerate(BANDS)})
alloc = alloc[["ZoneID", "City", "Zone", "ZoneType", "TimeBand", "BandSort", "Requests", "Completed", "Unfulfilled",
               "UnfulfilledRate", "CurrentDriversAvg", "ForecastRequestsPerHr", "RequiredDrivers", "DriverGap",
               "GapPct", "Action", "AvgFare", "WeeklyRevenueAtStake"]]

# ---------------------------------------------------------------- write
zone.drop(columns=["CityWeight"]).to_csv(OUT / "dim_zone.csv", index=False)
driver.drop(columns=["Activity"]).to_csv(OUT / "dim_driver.csv", index=False)
weather.to_csv(OUT / "dim_weather.csv", index=False)
trips["RequestDateTime"] = trips["RequestDateTime"].dt.strftime("%Y-%m-%d %H:%M:%S")
trips.to_csv(OUT / "fact_trips.csv", index=False)
supply.to_csv(OUT / "fact_supply.csv", index=False)
fc["ForecastDate"] = fc["ForecastDate"].dt.date
fc.to_csv(OUT / "fact_forecast.csv", index=False)
alloc.to_csv(OUT / "fact_allocation.csv", index=False)

s = trips.TripStatus.value_counts(normalize=True)
print(s.round(4).to_dict())
print("utilisation:", round(supply.BusyMinutes.sum() / supply.OnlineMinutes.sum(), 3))
print("GMV (Cr):", round(trips.NetFare.sum() / 1e7, 2))
print(alloc.Action.value_counts().to_dict())
for f in sorted(OUT.glob("*.csv")):
    print(f.name, round(f.stat().st_size / 1e6, 1), "MB")
