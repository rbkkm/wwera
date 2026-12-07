"""

Python script world era land, average / day

261206 : ver. 1.0

- 24 hours  =->  avg per day
- globe grid 1e3.parquet, 1e3 points on the equator.
- 2 tau points converted to 1 point hilbertcurve z value, p=128 n=2
- nominatim nom1e3.parquet, source : https://photon.komoot.io/
- ele1e3.parquet : ele is the average from 30 metres grid in DECIMETRES
- 20261104_1e4_c.tif, elevation in metres, the mean to 1e4 points width , source : https://portal.opentopography.org/raster?opentopoID=OTSDEM.082025.4326.1
- GEDTM30 : https://s3.opengeohub.org/global/dtm/v1.2/gedtm_rf_m_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif


************************************************************
* NOT FOR PROFESSIONAL USE. ONLY FOR LEISURE AND LEARNING. *
************************************************************


"""

import os, sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import c.cls as c

from datetime import datetime
from pathlib import Path
import cdsapi  # <-=  needs api-key
import zipfile
import duckdb

ob = sys.argv[1]

t = 0
drv = "/"
if sys.platform.strip() == "win32":
    drv = "c:/"

fld = drv + "data/g/1/"  #  target folder
fld = drv + "/data/wwera/"  #  target folder

dataset = "reanalysis-era5-land-timeseries"

request = {
    "variable": [
        "2m_temperature",
        "total_precipitation",
        "surface_pressure",
        "10m_u_component_of_wind",
        "10m_v_component_of_wind",
    ],
    "location": {"latitude": 1, "longitude": 1},
    "date": ["1950-01-01/2030-12-31"],
    "data_format": "csv",
}
client = cdsapi.Client(progress=False, quiet=True, delete=True)

pt = Path(drv + "data/wwera/1")  #  work folder
pt.mkdir(parents=True, exist_ok=True)

# pick the cc / ccs with the WHERE clause <-========
# ele = elevation in decimetres
sql = f"""
SELECT DISTINCT 
    e.id id, cc 
FROM
    'hf://datasets/rsvb/1/ele1e3.parquet' e
JOIN
    'hf://datasets/rsvb/1/nom1e3.parquet' n
ON
    e.id = n.id
WHERE    
    ele IS NOT NULL
ORDER BY
    cc {ob}, id
"""
no = len(duckdb.execute(sql).fetchall())

for row in duckdb.execute(sql).fetchall():

    id = row[0]
    lnd = row[1]

    l = ["/t2m", "/tp", "/w"]
    for z in l:
        Path(fld + lnd + z).mkdir(parents=True, exist_ok=True)

    target = f"{pt}/{id}.zip"

    lc = c.Location(id)
    lc = c.Location(lc.get_tt()[0], lc.get_tt()[1])

    request["location"]["latitude"] = round(lc.get_lat(), 2)
    request["location"]["longitude"] = round(lc.get_lon(), 2)

    try:
        client.retrieve(dataset, request, target)
    except Exception as e:
        print("❌ retrieve", e)
        continue

    t = t + 1
    print(datetime.now().strftime("%H:%M:%S"), " done :", t, " of", no, " cc :", lnd)

    with zipfile.ZipFile(target, "r") as zr:
        for fi in zr.infolist():

            fn = os.path.basename(fi.filename)

            zr.extract(fi, path=pt)

            srt = ", ((min(t2m)*10)-2731.5)::int16 tn, ((avg(t2m)*10)-2731.5)::int16 tg, ((max(t2m)*10)-2731.5)::int16 tx"
            tp = "t2m"

            if fn.find("precipitation") > 0:
                srt = ", avg((sp/10))::uint16 sp, abs(sum(tp*10000))::uint16 tp"
                tp = "tp"

            if fn.find("sfc-wind") > 0:
                srt = ", min(u10*10)::int16 un, min(v10*10)::int16 vn,avg(u10*10)::int16 ug, avg(v10*10)::int16 vg, max(u10*10)::int16 ux, max(v10*10)::int16 vx"
                tp = "w"

            nn = f"{lnd}/{tp}/{id}"

            if tp == "w":
                tp = "u10"

            ds = f"""
                COPY 
                (
                select 
                cast(strftime(valid_time, '%Y%m%d') AS UINT32)  d
                {srt} ,
                {id}::int64 id 
                from '{pt}/{fn}' 
                where {tp} is not null
                group by d order by d
                ) 
                TO '{fld}/{nn}.parquet' (COMPRESSION 'zstd')
                """

            try:
                duckdb.execute(ds)
            except Exception as e:
                print(f"❌ {id} no data from era {tp}")

            Path(f"{pt}/{fn}").unlink(missing_ok=True)

    Path(target).unlink(missing_ok=True)

print("All done.")
