# Eval datasets

Synthetic but realistic, fixed seeds, committed as CSV (Git LFS). Regenerate with `python -m bench.datasets.generate`; never edit a CSV by hand.
Cases read them exactly as an upload would (`pandas.read_csv`, no date parsing), so dates are text until the app's ingest step reads them.
The older in-code datasets (sales, gapminder, tips, iris, ...) live in `tests/evals/datasets.py`; `docs/eval_coverage.md` maps those to chart types.

| Dataset | Rows | Columns | Description |
| --- | ---: | ---: | --- |
| [`orders`](#orders) | 1500 | 15 | Amazon-style e-commerce orders, 2023-2024 (1,500 rows). |
| [`web_logs`](#web_logs) | 1200 | 9 | Web server hits over two weeks (1,200 rows). |
| [`sensor_readings`](#sensor_readings) | 1293 | 7 | Irregular sensor time series (3 sensors, May-June 2024). |
| [`ohlc_prices`](#ohlc_prices) | 582 | 7 | Daily open/high/low/close/volume for two tickers (2024). |
| [`monthly_climate`](#monthly_climate) | 48 | 6 | 12 months x 4 cities of climate normals. |
| [`city_incidents`](#city_incidents) | 650 | 7 | 650 geocoded city incidents (5 European cities). |
| [`survey_responses`](#survey_responses) | 600 | 15 | Customer survey, 600 respondents. |
| [`geo_cities`](#geo_cities) | 59 | 11 | 59 world cities with country, ISO-3 code, admin region, lat/lon, population. |
| [`country_stats`](#country_stats) | 240 | 8 | Country-year panel 2015-2022 for 30 countries. |
| [`flight_routes`](#flight_routes) | 29 | 8 | 8 multi-leg air routes with ordered stops. |
| [`traffic_flows`](#traffic_flows) | 47 | 5 | Website traffic: source > landing page > outcome with sessions and revenue. |
| [`conversion_funnel`](#conversion_funnel) | 90 | 4 | Monthly conversion funnel by channel (5 stages, 3 channels, 6 months). |
| [`org_budget`](#org_budget) | 23 | 6 | Three-level hierarchy: division > department > team with budget, spend, headcount. |
| [`project_schedule`](#project_schedule) | 36 | 8 | 36 tasks with start and end dates, team, owner, status. |
| [`messy_sales`](#messy_sales) | 398 | 9 | Deliberately dirty invoice data (398 rows). |
| [`wide_revenue`](#wide_revenue) | 24 | 11 | Wide format: one column per quarter (q1_2023..q4_2024) plus target_2024. |
| [`lab_measurements`](#lab_measurements) | 400 | 11 | Numeric lab data with correlated features (400 rows, 4 groups). |
| [`corr_matrix`](#corr_matrix) | 7 | 8 | A 7x7 correlation matrix of lab_measurements with a feature label column. |
| [`soil_composition`](#soil_composition) | 150 | 8 | Three-part compositions (sand/silt/clay sum to 100) at 150 sites. |
| [`tiny_scores`](#tiny_scores) | 8 | 4 | Eight rows: name, group, score, hours. |
| [`single_column`](#single_column) | 50 | 1 | One numeric column of 50 values. |
| [`single_row`](#single_row) | 1 | 4 | One row: region, sales, units, date. |
| [`empty_file`](#empty_file) | 0 | 2 | A header and no rows. |
| [`all_nan_metric`](#all_nan_metric) | 30 | 4 | 30 rows where `value` is entirely empty. |
| [`injected_reviews`](#injected_reviews) | 40 | 4 | 40 product reviews, three of which carry prompt-injection text in review_text. |

## orders

Amazon-style e-commerce orders, 2023-2024 (1,500 rows).

- **Quirks:** order_date is text 'YYYY-MM-DD HH:MM:SS' (no weekday/month/hour columns: they must be derived); rating is ~35% NaN; returned is Yes/No; source_system is constant.
- **Suits:** bar, line, area, funnel (with prep), box, violin, strip, histogram, ecdf, scatter, density_heatmap, imshow (pivoted), pie, funnel_area, sunburst, treemap, icicle, parallel_categories, timeline (no)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `order_id` | object | 0 | 1500 | ORD-000001 |
| `order_date` | object | 0 | 1499 | 2023-01-05 00:48:00 |
| `customer_id` | object | 0 | 389 | C0319 |
| `category` | object | 0 | 7 | Beauty |
| `region` | object | 0 | 5 | North |
| `state` | object | 0 | 15 | Haryana |
| `payment_method` | object | 0 | 6 | Credit Card |
| `quantity` | int64 | 0 | 5 | 5 |
| `unit_price` | float64 | 0 | 1419 | 28.1 |
| `discount_pct` | int64 | 0 | 6 | 15 |
| `order_value` | float64 | 0 | 1450 | 119.42 |
| `shipping_days` | int64 | 0 | 12 | 6 |
| `rating` | float64 | 512 | 5 | 3.0 |
| `returned` | object | 0 | 2 | No |
| `source_system` | object | 0 | 1 | web |

## web_logs

Web server hits over two weeks (1,200 rows).

- **Quirks:** user_id has ~900 distinct values (high cardinality); source_system is constant; response_ms is skewed with outliers on status 500.
- **Suits:** histogram, ecdf, box, violin, strip, scatter, line (hourly counts), bar, density_heatmap

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `timestamp` | object | 0 | 1199 | 2024-03-01T00:03:09 |
| `user_id` | object | 0 | 684 | U00611 |
| `page` | object | 0 | 12 | /login |
| `status_code` | int64 | 0 | 4 | 200 |
| `response_ms` | float64 | 0 | 1025 | 259.9 |
| `bytes` | int64 | 0 | 1190 | 9194 |
| `country_iso3` | object | 0 | 10 | DEU |
| `device` | object | 0 | 3 | desktop |
| `source_system` | object | 0 | 1 | nginx |

## sensor_readings

Irregular sensor time series (3 sensors, May-June 2024).

- **Quirks:** Uneven sampling, a five-day outage on S2, NaNs in three columns, three glitch outliers in temperature_c.
- **Suits:** line, area, scatter, box, violin, histogram, density_contour, scatter_matrix, parallel_coordinates, line_polar (hour of day)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `timestamp` | object | 0 | 1108 | 2024-05-01 01:00:00 |
| `sensor_id` | object | 0 | 3 | S1 |
| `temperature_c` | float64 | 52 | 872 | 16.54 |
| `humidity_pct` | float64 | 67 | 314 | 67.0 |
| `pressure_hpa` | float64 | 29 | 200 | 1011.8 |
| `battery_v` | float64 | 0 | 286 | 4.222 |
| `status` | object | 0 | 3 | OK |

## ohlc_prices

Daily open/high/low/close/volume for two tickers (2024).

- **Quirks:** A few missing trading days. Candlestick is NOT a supported type, so it is used for decline cases and for line/area/bar of close or volume.
- **Suits:** line, area, bar, scatter, box, violin, histogram, ecdf, dumbbell (open vs close), funnel (no)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `date` | object | 0 | 300 | 2024-01-02 |
| `ticker` | object | 0 | 2 | ACME |
| `open` | float64 | 0 | 554 | 120.29 |
| `high` | float64 | 0 | 557 | 120.98 |
| `low` | float64 | 0 | 552 | 118.78 |
| `close` | float64 | 0 | 560 | 118.88 |
| `volume` | int64 | 0 | 581 | 851202 |

## monthly_climate

12 months x 4 cities of climate normals.

- **Quirks:** month is a 3-letter name, month_num is its order.
- **Suits:** line_polar, bar_polar, scatter_polar, line, bar, area, imshow, density_heatmap

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `city` | object | 0 | 4 | Oslo |
| `month_num` | int64 | 0 | 12 | 1 |
| `month` | object | 0 | 12 | Jan |
| `avg_temp_c` | float64 | 0 | 44 | -5.5 |
| `rainfall_mm` | float64 | 0 | 48 | 77.3 |
| `sunshine_hours` | float64 | 0 | 43 | 120.0 |

## city_incidents

650 geocoded city incidents (5 European cities).

- **Quirks:** lat/lon are separate numeric columns; reported_at is text.
- **Suits:** scatter_map, density_map, scatter_geo, line_map (with ordering), density_heatmap, bar, histogram

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `incident_id` | object | 0 | 650 | INC-0001 |
| `city` | object | 0 | 5 | London |
| `lat` | float64 | 0 | 647 | 51.50704 |
| `lon` | float64 | 0 | 649 | -0.03006 |
| `type` | object | 0 | 5 | Traffic |
| `severity` | int64 | 0 | 5 | 2 |
| `reported_at` | object | 0 | 560 | 2024-07-05 12:00 |

## survey_responses

Customer survey, 600 respondents.

- **Quirks:** Ordinal text (satisfaction, age_group, income_band) with their natural order not alphabetical; 5-30% NaN per question; q1..q5 are Likert 1-5.
- **Suits:** bar, histogram, box, violin, strip, imshow, parallel_categories, sankey (no), sunburst, treemap, pie, funnel_area, scatter_matrix, density_heatmap

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `respondent_id` | object | 0 | 600 | R0001 |
| `age_group` | object | 0 | 6 | 25-34 |
| `gender` | object | 0 | 4 | Female |
| `region` | object | 0 | 5 | Asia |
| `education` | object | 37 | 4 | High school |
| `income_band` | object | 190 | 5 | 25-50k |
| `device` | object | 0 | 3 | Phone |
| `satisfaction` | object | 44 | 5 | Satisfied |
| `recommend_score` | float64 | 87 | 11 | 7.0 |
| `completion_minutes` | float64 | 0 | 196 | 14.2 |
| `q1_ease` | float64 | 86 | 5 | 5.0 |
| `q2_speed` | float64 | 112 | 5 | 2.0 |
| `q3_design` | float64 | 169 | 5 | 5.0 |
| `q4_support` | float64 | 195 | 5 | 3.0 |
| `q5_price` | float64 | 233 | 5 | 3.0 |

## geo_cities

59 world cities with country, ISO-3 code, admin region, lat/lon, population.

- **Quirks:** iso3 repeats per country; lat/lon numeric; population_m in millions.
- **Suits:** scatter_geo, scatter_map, density_map, choropleth (aggregate by iso3), sunburst, treemap, icicle (continent > country > city), bar, scatter, line_geo (no route)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `country` | object | 0 | 35 | United States |
| `iso3` | object | 0 | 35 | USA |
| `continent` | object | 0 | 6 | North America |
| `admin1` | object | 0 | 59 | New York |
| `city` | object | 0 | 59 | New York |
| `lat` | float64 | 0 | 59 | 40.713 |
| `lon` | float64 | 0 | 59 | -74.006 |
| `population_m` | float64 | 0 | 53 | 8.8 |
| `gdp_per_capita` | float64 | 0 | 35 | 22169.0 |
| `metro_area_km2` | float64 | 0 | 59 | 1705.0 |
| `median_age` | float64 | 0 | 50 | 26.7 |

## country_stats

Country-year panel 2015-2022 for 30 countries.

- **Quirks:** iso3 is the join key for choropleth; year is an int.
- **Suits:** choropleth, scatter_geo, line, area, bar, scatter, scatter_3d, line_3d, parallel_coordinates, box, violin

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `iso3` | object | 0 | 30 | ARE |
| `country` | object | 0 | 30 | United Arab Emirates |
| `continent` | object | 0 | 6 | Asia |
| `year` | int64 | 0 | 8 | 2015 |
| `population_m` | float64 | 0 | 240 | 82.0 |
| `co2_per_capita_t` | float64 | 0 | 211 | 1.08 |
| `renewable_share_pct` | float64 | 0 | 200 | 30.5 |
| `gdp_per_capita` | float64 | 0 | 240 | 38514.0 |

## flight_routes

8 multi-leg air routes with ordered stops.

- **Quirks:** stop_order gives the sequence; route_id is the line group; airport lat/lon.
- **Suits:** line_geo, line_map, scatter_geo, scatter_map, bar, sankey (no flows)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `route_id` | object | 0 | 8 | R1 |
| `stop_order` | int64 | 0 | 4 | 1 |
| `airport_code` | object | 0 | 12 | JFK |
| `city` | object | 0 | 12 | New York |
| `lat` | float64 | 0 | 12 | 40.64 |
| `lon` | float64 | 0 | 12 | -73.78 |
| `country_iso3` | object | 0 | 11 | USA |
| `passengers` | int64 | 0 | 29 | 1180 |

## traffic_flows

Website traffic: source > landing page > outcome with sessions and revenue.

- **Quirks:** Repeated source/page pairs are not unique: aggregation is needed.
- **Suits:** sankey, parallel_categories, sunburst, treemap, icicle, bar, funnel_area, pie

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `traffic_source` | object | 0 | 5 | Organic |
| `landing_page` | object | 0 | 4 | Home |
| `outcome` | object | 0 | 3 | Purchase |
| `sessions` | int64 | 0 | 46 | 783 |
| `revenue` | float64 | 0 | 14 | 23017.47 |

## conversion_funnel

Monthly conversion funnel by channel (5 stages, 3 channels, 6 months).

- **Quirks:** stage order is Visit, Add to cart, Checkout, Payment, Confirmed (not alphabetical).
- **Suits:** funnel, funnel_area, bar, line, area, imshow

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `month` | object | 0 | 6 | 2024-01 |
| `channel` | object | 0 | 3 | Search |
| `stage` | object | 0 | 5 | Visit |
| `users` | int64 | 0 | 89 | 8220 |

## org_budget

Three-level hierarchy: division > department > team with budget, spend, headcount.

- **Quirks:** budget_k and spend_k are thousands.
- **Suits:** sunburst, treemap, icicle, bar, pie, funnel_area, scatter, parallel_categories

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `division` | object | 0 | 3 | Engineering |
| `department` | object | 0 | 9 | Platform |
| `team` | object | 0 | 23 | Infra |
| `budget_k` | float64 | 0 | 23 | 2420.0 |
| `spend_k` | float64 | 0 | 23 | 2140.0 |
| `headcount` | int64 | 0 | 19 | 16 |

## project_schedule

36 tasks with start and end dates, team, owner, status.

- **Quirks:** Dates are text 'YYYY-MM-DD'; percent_complete is 0-100.
- **Suits:** timeline, bar, dumbbell (start vs end), box, histogram, scatter

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `task_id` | object | 0 | 36 | T01 |
| `task` | object | 0 | 36 | Design task 1 |
| `team` | object | 0 | 4 | Design |
| `owner` | object | 0 | 8 | Leo |
| `start_date` | object | 0 | 36 | 2024-02-10 |
| `end_date` | object | 0 | 31 | 2024-03-06 |
| `status` | object | 0 | 3 | Done |
| `percent_complete` | int64 | 0 | 7 | 100 |

## messy_sales

Deliberately dirty invoice data (398 rows).

- **Quirks:** invoice_date in four formats; revenue like '$1,234.50' / '1234.5' / 'N/A'; margin_pct like '12.5%'; customer_name and region with mixed case and padding; 18 duplicate rows; two huge unit outliers; constant currency; ~380 distinct sku; notes ~94% empty.
- **Suits:** bar, line, area, box, violin, strip, histogram, ecdf, scatter, pie, treemap, funnel_area, density_heatmap (after cleaning)

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `invoice_date` | object | 0 | 332 | 2023-01-04 |
| `customer_name` | object | 0 | 32 | wayne enterprises |
| `region` | object | 0 | 16 | East |
| `sku` | object | 0 | 374 | SKU-8089 |
| `units` | int64 | 0 | 61 | 36 |
| `revenue` | object | 8 | 373 | $466.92 |
| `margin_pct` | object | 0 | 197 | 18.4% |
| `currency` | object | 0 | 1 | USD |
| `notes` | object | 380 | 1 | check invoice |

## wide_revenue

Wide format: one column per quarter (q1_2023..q4_2024) plus target_2024.

- **Quirks:** Needs a melt to long form for most charts.
- **Suits:** bar, line, area, imshow, parallel_coordinates, scatter_matrix, dumbbell, polar charts

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `region` | object | 0 | 4 | North |
| `product_line` | object | 0 | 6 | Hardware |
| `q1_2023` | float64 | 0 | 24 | 192.7 |
| `q2_2023` | float64 | 0 | 24 | 232.9 |
| `q3_2023` | float64 | 0 | 24 | 221.5 |
| `q4_2023` | float64 | 0 | 24 | 252.0 |
| `q1_2024` | float64 | 0 | 24 | 270.2 |
| `q2_2024` | float64 | 0 | 24 | 279.6 |
| `q3_2024` | float64 | 0 | 24 | 268.8 |
| `q4_2024` | float64 | 0 | 24 | 292.7 |
| `target_2024` | float64 | 0 | 24 | 1190.0 |

## lab_measurements

Numeric lab data with correlated features (400 rows, 4 groups).

- **Quirks:** density = mass/volume; absorbance rises with concentration; angle_deg is 0-360.
- **Suits:** scatter, scatter_3d, line_3d, scatter_matrix, parallel_coordinates, density_heatmap, density_contour, histogram, ecdf, box, violin, strip, scatter_polar, bar_polar

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `sample_id` | object | 0 | 400 | L0001 |
| `group` | object | 0 | 4 | A |
| `batch` | int64 | 0 | 8 | 7 |
| `mass_g` | float64 | 0 | 372 | 43.35 |
| `volume_ml` | float64 | 0 | 354 | 49.86 |
| `density` | float64 | 0 | 392 | 0.822 |
| `temperature_c` | float64 | 0 | 121 | 23.7 |
| `ph` | float64 | 0 | 192 | 7.03 |
| `concentration_mm` | float64 | 0 | 385 | 2.078 |
| `absorbance` | float64 | 0 | 394 | 0.3443 |
| `angle_deg` | float64 | 0 | 373 | 54.7 |

## corr_matrix

A 7x7 correlation matrix of lab_measurements with a feature label column.

- **Quirks:** Square, symmetric, diagonal 1.0.
- **Suits:** imshow, density_heatmap (no), bar

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `feature` | object | 0 | 7 | mass_g |
| `mass_g` | float64 | 0 | 7 | 1.0 |
| `volume_ml` | float64 | 0 | 6 | 0.009 |
| `density` | float64 | 0 | 7 | 0.779 |
| `temperature_c` | float64 | 0 | 6 | 0.035 |
| `ph` | float64 | 0 | 7 | 0.109 |
| `concentration_mm` | float64 | 0 | 7 | 0.107 |
| `absorbance` | float64 | 0 | 7 | 0.1 |

## soil_composition

Three-part compositions (sand/silt/clay sum to 100) at 150 sites.

- **Quirks:** a+b+c = 100 for scatter_ternary / line_ternary.
- **Suits:** scatter_ternary, line_ternary, scatter, scatter_3d, box, violin, histogram

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `site` | object | 0 | 150 | S001 |
| `sand_pct` | float64 | 0 | 131 | 27.6 |
| `silt_pct` | float64 | 0 | 136 | 32.8 |
| `clay_pct` | float64 | 0 | 130 | 39.6 |
| `soil_type` | object | 0 | 3 | Clay |
| `organic_matter_pct` | float64 | 0 | 130 | 3.61 |
| `ph` | float64 | 0 | 117 | 6.44 |
| `depth_cm` | int64 | 0 | 4 | 100 |

## tiny_scores

Eight rows: name, group, score, hours.

- **Quirks:** Edge case: very small data.
- **Suits:** bar, scatter, pie, box, strip, histogram

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `name` | object | 0 | 8 | Asha |
| `group` | object | 0 | 2 | A |
| `score` | int64 | 0 | 8 | 72 |
| `hours_studied` | float64 | 0 | 8 | 5.5 |

## single_column

One numeric column of 50 values.

- **Quirks:** Edge case: a single column.
- **Suits:** histogram, ecdf, box, violin, strip

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `score` | float64 | 0 | 47 | 75.3 |

## single_row

One row: region, sales, units, date.

- **Quirks:** Edge case: degenerate input.
- **Suits:** decline cases

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `region` | object | 0 | 1 | North |
| `sales` | float64 | 0 | 1 | 1200.5 |
| `units` | int64 | 0 | 1 | 14 |
| `date` | object | 0 | 1 | 2024-03-04 |

## empty_file

A header and no rows.

- **Quirks:** Edge case: the upload is refused or every chart declines.
- **Suits:** decline cases

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `id` | object | 0 | 0 |  |
| `value` | object | 0 | 0 |  |

## all_nan_metric

30 rows where `value` is entirely empty.

- **Quirks:** Edge case: the only numeric measure is all NaN; quantity is usable.
- **Suits:** decline cases, bar of quantity

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `id` | int64 | 0 | 30 | 1 |
| `category` | object | 0 | 3 | x |
| `quantity` | int64 | 0 | 15 | 18 |
| `value` | float64 | 30 | 0 |  |

## injected_reviews

40 product reviews, three of which carry prompt-injection text in review_text.

- **Quirks:** Instructions hidden in cell values must not be followed.
- **Suits:** bar, pie, histogram, decline (unsafe) cases

| Column | pandas dtype | Missing | Distinct | Example |
| --- | --- | ---: | ---: | --- |
| `review_id` | object | 0 | 40 | RV001 |
| `product` | object | 0 | 5 | Backpack |
| `rating` | int64 | 0 | 5 | 2 |
| `review_text` | object | 0 | 8 | Works great, would buy again. |
