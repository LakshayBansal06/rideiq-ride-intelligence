# Publishing rideiq to the Power BI Service

This report is a Power BI Project (`.pbip`). It reads seven Parquet files from `Data\` through one parameter, `DataFolder`.

## 1. Point the model at the data
- **Same PC, folder moved:** run `python -P scripts\02_build_model.py`. It rewrites `DataFolder` to `<project>\Data\`. Then reopen the `.pbip` and select **Refresh**.
- **Another PC:** copy the whole project folder (including `Data\*.parquet`, about 70 MB), then do the same.
- **By hand:** in Power BI Desktop, go to **Home → Transform data → Edit parameters** and set `DataFolder` to the folder that holds the Parquet files. Keep the trailing backslash.

## 2. Publish
1. Open `Rapido Ride Intelligence.pbip` in Power BI Desktop and select **Refresh** once.
2. Select **Home → Publish** and pick a workspace. Fabric or Pro capacity is needed to share it.
3. In the Service, open the semantic model's **Settings**.

## 3. Scheduled refresh
The data is local files, so the Service needs a path to them. Pick one:
- **On-premises data gateway (personal mode):** install it on the PC that holds `Data\`, sign in, and map the File data source. Then turn on **Scheduled refresh** (for example daily at 06:00).
- **Cloud storage (recommended):** put the Parquet files in SharePoint or OneDrive for Business. Set `DataFolder` to that folder's URL and replace `File.Contents` with `Web.Contents` in each table query. No gateway is needed.

To refresh the numbers themselves, re-run `python -P scripts\01_build_data.py` on new TLC months. It rewrites the Parquet files; the next refresh picks them up.

## 4. Row-level security
The model defines five roles, one per borough: `Manhattan manager`, `Brooklyn manager`, `Queens manager`, `Bronx manager` and `Staten Island manager`. Each filters `Borough`, and through it zones, trips, the plan, the forecast and weather.
1. In the Service, open the semantic model, then **Security**, and add people or groups to a role.
2. To test in Desktop, select **Modeling → View as** and pick a role.

Network-wide comparisons, such as "2× the network rate", are computed inside the role's borough, so a borough manager sees their borough's own network.

## 5. Checks before sharing
- `python -P scripts\04_validate.py <json-schemas mirror>` validates every report file against Microsoft's schemas and checks that every field each visual uses exists in the model. Newer versions that Power BI Desktop saves are checked against the newest published schema, with a note.
- Open each page once after publishing. The **Effect size** toggle (Driver Plan, Business Case) and the budget tiles should change the numbers.
