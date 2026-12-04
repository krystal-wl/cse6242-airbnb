STR Fair: is this Airbnb fairly priced for what it is?
======================================================


DESCRIPTION
-----------
STR Fair is an interactive map that tells a traveller whether an Airbnb
listing is underpriced, fairly priced or overpriced compared with similar
listings in the same city. It covers six cities from Inside Airbnb: New York
City, Los Angeles, Toronto, San Diego, Clark County NV (Las Vegas) and Jersey
City. The map shows the September 2026 release and compares it with June 2026.

For every listing, two models estimate a benchmark price from the listing's
own features (location, size, amenities, reviews, review sentiment, distance
to tourist attractions, and the timing of the price quote): an interpretable
Elastic net and a random forest. Each listing's benchmark comes from a model
that did not see it or any other listing of the same host. The ratio of the
quoted price to the benchmark gives the label; the reader sets how wide the
"fair" band is (default +/-20%). Clicking a listing shows its price, the
benchmark, a breakdown of the benchmark by feature group, comparable listings,
and whether its label changed since June.

The package is code only. The data is downloaded from Inside Airbnb by a
script, and everything derived from it (model scores, the map's data files)
is rebuilt by the steps under EXECUTION. Run every command from this folder.

    strfair/                    data pipeline and model definitions (import strfair)
    scripts/download_data.py    Inside Airbnb downloader
    scripts/score_listings.py   benchmark prices from both models
    scripts/explain_en.py       Elastic net contribution of each feature
    scripts/build_scored.py     one scored table per city, the table the map reads
    scripts/build_map_data.py   scored table -> site/data/*.json
    site/                       the interactive map (static HTML and JavaScript)
    notebooks/04_baseline.ipynb          the two median baselines and untuned
                                         reference models (Table 1 of the report)
    notebooks/05_feature_selection.ipynb the feature lists of the two models
    docs/                       design notes; docs/eda/feature_lists/decisions.csv
                                holds the feature lists and is read by strfair
    data/                       created by the steps below; not part of the package


INSTALLATION
------------
Requirements: Python 3.10 or newer, internet access (to download the data,
for a one-time geocoding of tourist attractions, and for the map's base tiles
and JavaScript libraries), and about 25 MB of disk for the one-city demo or
1.3 GB for all six cities.

    python3 -m venv .venv
    source .venv/bin/activate            # Windows: .venv\Scripts\activate
    pip install -r requirements.txt

Use a recent scikit-learn. With scikit-learn 1.3.0 everything runs, but the
benchmark prices differ from ours by about 4% per listing (median); with 1.9.1
they match ours to about 0.1% (Elastic net) and 0.6% (random forest). Tested
end to end on macOS with Python 3.11.5, scikit-learn 1.9.1, pandas 3.1.2,
numpy 2.4.6 and pyarrow 26.0.1.


EXECUTION
---------
A. Demo: one city (about 5 minutes)

Jersey City is the smallest of the six cities. The map shows September 2026
and compares it with June 2026, so both releases are needed.

    python scripts/download_data.py jersey-city@2026-09-21 jersey-city@2026-06-27 --files listings reviews neighbourhoods-geojson

    python scripts/score_listings.py jersey-city
    python scripts/explain_en.py jersey-city
    python scripts/build_scored.py jersey-city

    python scripts/score_listings.py jersey-city --release june
    python scripts/explain_en.py jersey-city --release june
    python scripts/build_scored.py jersey-city --release june

    python scripts/build_map_data.py jersey-city
    python -m http.server 8765 --directory site

Open http://localhost:8765 and click a dot to open a listing's card.

Each score_listings.py run takes about 2 minutes, most of it the review
sentiment step. The first run also prints "Geocoding tourist attractions for
the first time...": it looks up 88 attractions with OpenStreetMap's Nominatim
service, one per second (about 2 minutes), and saves them to
data/tourist_attractions_geocoded.csv for later runs.

B. All six cities (a few hours)

    python scripts/download_data.py new-york-city@2026-09-14 los-angeles@2026-09-14 toronto@2026-09-16 san-diego@2026-09-20 clark-county-nv@2026-09-20 jersey-city@2026-09-21 --files listings reviews neighbourhoods-geojson
    python scripts/download_data.py new-york-city@2026-06-14 los-angeles@2026-06-15 toronto@2026-06-15 san-diego@2026-06-27 clark-county-nv@2026-06-27 jersey-city@2026-06-27 --files listings reviews neighbourhoods-geojson

    python scripts/score_listings.py --all
    python scripts/explain_en.py --all
    python scripts/build_scored.py --all

    python scripts/score_listings.py --all --release june
    python scripts/explain_en.py --all --release june
    python scripts/build_scored.py --all --release june

    python scripts/build_map_data.py --all
    python -m http.server 8765 --directory site

We did not time a full run on one machine. As a guide, preparing one release
took about 12 minutes for Toronto and 25 minutes for New York City on an
8-core laptop with three cities running at once, and the random forest
scoring comes on top. Each city's prepared data is cached under
data/processed/, so reruns skip that step.

C. Optional

Tourist attraction overlay on the map (88 more Nominatim lookups, about 2
minutes; without it only that layer is empty):

    python scripts/build_attractions.py

Views used in the user study:

    http://localhost:8765/?v=b         control view: the same map without any model output
    http://localhost:8765/?survey=1    survey view: the listings in site/survey.json get lettered pins

Baselines and feature lists (need the September 2026 data of all six cities
from B; after B they reuse its cache and run in minutes):

    jupyter lab        then open notebooks/04_baseline.ipynb or notebooks/05_feature_selection.ipynb

Notebook 05 rewrites the tables in docs/eda/feature_lists/, including
decisions.csv, which the models read.

Hyperparameter tuning (the chosen values are already in strfair/models.py):

    python scripts/tune_elastic_net.py
    python scripts/tune_random_forest.py

D. What to expect

- The listings, the neighbourhood boundaries and every feature except the
  distance-to-attraction ones come out identical to ours. The benchmark prices
  differ slightly between machines: typically $1-2 per listing for Jersey
  City, with the summary metrics equal to within a few cents (Elastic net MAE
  $67.60 against our $67.54).
- One cause is the attraction geocoding: Nominatim can return a slightly
  different point for a few attractions on a different day, which changes the
  distance-to-attraction feature for nearby listings.
- "... is not a team snapshot" warnings for the September dates are expected:
  only the June files are checked against recorded checksums.
- Inside Airbnb keeps roughly the last 12 months of snapshots online. To see
  what is available:

    python scripts/download_data.py --list jersey-city
