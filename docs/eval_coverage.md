# Eval chart-type coverage

Generated from `tests/evals/coverage.py` (`python -m tests.evals.coverage`); do not edit by hand. Every row is a hand-written spec that `tests/evals/test_fixtures.py` runs through prep, validate and render with no model call, so a live eval failure on one of these dataset and chart pairs is the model's, not the fixture's.

| Family | Chart type | Dataset | Column roles | Prep before drawing |
| --- | --- | --- | --- | --- |
| cartesian | `scatter` | `gapminder_2007` | x=gdpPercap, y=lifeExp, color=continent, size=pop, log_x=True | none |
| cartesian | `scatter` | `iris` | x=sepal_length, y=sepal_width, color=species, trendline=ols, marginal_x=box, marginal_y=violin | none |
| cartesian | `scatter` | `tips` | x=total_bill, y=tip, color=smoker | none |
| cartesian | `scatter` | `sales` | x=sales, y=profit, color=region | none |
| cartesian | `line` | `stocks_long` | x=date, y=price, color=ticker | none |
| cartesian | `line` | `stocks` | x=date, y=GOOG | none |
| cartesian | `line` | `gapminder` | x=year, y=lifeExp, color=country | filter(column=continent, operator===, value=Oceania) |
| cartesian | `area` | `gapminder` | x=year, y=pop, color=continent | group_by(by=['continent', 'year'], agg=[{'column': 'pop', 'func': 'sum'}]) |
| cartesian | `area` | `stocks_long` | x=date, y=price, color=ticker | none |
| cartesian | `bar` | `tips` | x=day, y=tip | group_by(by=['day'], agg=[{'column': 'tip', 'func': 'sum'}]) |
| cartesian | `bar` | `medals_long` | x=nation, y=count, color=medal, barmode=group | none |
| cartesian | `bar` | `gapminder_2007` | x=continent, y=pop | group_by(by=['continent'], agg=[{'column': 'pop', 'func': 'sum'}]) |
| cartesian | `bar` | `election` | x=winner, y=total | group_by(by=['winner'], agg=[{'column': 'total', 'func': 'sum'}]) |
| cartesian | `funnel` | `funnel` | x=users, y=stage | filter(column=channel, operator===, value=Search) |
| cartesian | `funnel` | `funnel` | x=users, y=stage, color=channel | none |
| cartesian | `strip` | `tips` | x=day, y=total_bill, color=sex | none |
| cartesian | `strip` | `iris` | x=species, y=petal_length | none |
| cartesian | `box` | `tips` | x=day, y=total_bill, color=smoker | none |
| cartesian | `box` | `gapminder_2007` | x=continent, y=lifeExp | none |
| cartesian | `box` | `experiment` | x=group, y=experiment_1, color=gender | none |
| cartesian | `violin` | `iris` | x=species, y=sepal_length | none |
| cartesian | `violin` | `tips` | x=day, y=tip, color=sex | none |
| cartesian | `histogram` | `tips` | x=total_bill, color=sex, barmode=overlay | none |
| cartesian | `histogram` | `gapminder_2007` | x=lifeExp, nbins=20 | none |
| cartesian | `histogram` | `experiment` | x=experiment_1 | none |
| cartesian | `ecdf` | `gapminder_2007` | x=lifeExp, color=continent | none |
| cartesian | `ecdf` | `tips` | x=tip | none |
| cartesian | `density_heatmap` | `tips` | x=total_bill, y=tip | none |
| cartesian | `density_heatmap` | `iris` | x=sepal_length, y=sepal_width | none |
| cartesian | `density_contour` | `iris` | x=sepal_length, y=sepal_width, color=species | none |
| cartesian | `density_contour` | `gapminder_2007` | x=gdpPercap, y=lifeExp, log_x=True | none |
| timeline | `timeline` | `projects` | y=task, color=team, x_start=start_date, x_end=end_date | none |
| part_of_whole | `pie` | `tips` | names=day, values=tip | group_by(by=['day'], agg=[{'column': 'tip', 'func': 'sum'}]) |
| part_of_whole | `pie` | `medals_long` | names=medal, values=count | filter(column=nation, operator===, value=China) |
| part_of_whole | `pie` | `gapminder_2007` | names=continent, values=pop | group_by(by=['continent'], agg=[{'column': 'pop', 'func': 'sum'}]) |
| part_of_whole | `funnel_area` | `funnel` | names=stage, values=users | filter(column=channel, operator===, value=Search) |
| hierarchical | `sunburst` | `gapminder_2007` | values=pop, path=[continent, country] | none |
| hierarchical | `sunburst` | `tips` | values=total_bill, path=[day, time] | none |
| hierarchical | `treemap` | `gapminder_2007` | color=lifeExp, values=pop, path=[continent, country] | none |
| hierarchical | `treemap` | `tips` | values=total_bill, path=[day, sex, smoker] | none |
| hierarchical | `icicle` | `gapminder_2007` | values=pop, path=[continent, country] | none |
| hierarchical | `icicle` | `tips` | values=total_bill, path=[day, time] | none |
| matrix | `imshow` | `iris_corr` (a ready-made matrix; any other table needs a pivot (needs_transform) first) | (whole table) | none |
| matrix | `imshow` | `gapminder_corr` | (whole table) | none |
| matrix | `imshow` | `medals_wide` | (whole table) | none |
| 3d | `scatter_3d` | `iris` | x=sepal_length, y=sepal_width, z=petal_width, color=species | none |
| 3d | `scatter_3d` | `gapminder_2007` | x=gdpPercap, y=lifeExp, z=pop, color=continent, log_x=True | none |
| 3d | `line_3d` | `gapminder` | x=year, y=lifeExp, z=gdpPercap, color=country | filter(column=country, operator=in, values=['Japan', 'India', 'Brazil']) |
| multidimensional | `scatter_matrix` | `iris` | color=species, dimensions=[sepal_length, sepal_width, petal_length, petal_width] | none |
| multidimensional | `scatter_matrix` | `tips` | color=sex, dimensions=[total_bill, tip, size] | none |
| multidimensional | `scatter_matrix` | `gapminder_2007` | color=continent, dimensions=[lifeExp, gdpPercap, pop] | none |
| multidimensional | `parallel_coordinates` | `iris` | color=species_id, dimensions=[sepal_length, sepal_width, petal_length, petal_width] | none |
| multidimensional | `parallel_coordinates` | `gapminder_2007` | color=lifeExp, dimensions=[lifeExp, gdpPercap, pop] | none |
| multidimensional | `parallel_categories` | `tips` | dimensions=[sex, smoker, day, time] | none |
| multidimensional | `parallel_categories` | `medals_long` | dimensions=[nation, medal] | none |
| tile_maps | `scatter_map` | `carshare` | color=peak_hour, size=car_hours, lat=centroid_lat, lon=centroid_lon | none |
| tile_maps | `scatter_map` | `trip` | text=city, lat=lat, lon=lon | none |
| tile_maps | `line_map` | `trip` | text=city, lat=lat, lon=lon | none |
| tile_maps | `density_map` | `carshare` | z=car_hours, lat=centroid_lat, lon=centroid_lon | none |
| outline_maps | `scatter_geo` | `trip` | text=city, lat=lat, lon=lon, scope=north america | none |
| outline_maps | `scatter_geo` | `carshare` | size=car_hours, lat=centroid_lat, lon=centroid_lon | none |
| outline_maps | `line_geo` | `trip` | lat=lat, lon=lon, scope=north america | none |
| outline_maps | `choropleth` | `gapminder_2007` | color=lifeExp, locations=iso_alpha, locationmode=ISO-3 | none |
| outline_maps | `choropleth` | `gapminder_2007` | color=pop, locations=country, locationmode=country names | none |
| outline_maps | `choropleth` | `sales` (US-state table: the synthetic sales fixture) | color=sales, locations=state, locationmode=USA-states, scope=usa | group_by(by=['state'], agg=[{'column': 'sales', 'func': 'sum'}]) |
| polar | `scatter_polar` | `wind` | color=strength, r=frequency, theta=direction | none |
| polar | `line_polar` | `wind` | color=strength, r=frequency, theta=direction | none |
| polar | `bar_polar` | `wind` | color=strength, r=frequency, theta=direction | none |
| ternary | `scatter_ternary` | `election` | color=winner, a=Coderre, b=Bergeron, c=Joly | none |
| ternary | `line_ternary` | `election` | a=Coderre, b=Bergeron, c=Joly | none |
| hand_written | `sankey` | `medals_long` | source=nation, target=medal, value=count | none |
| hand_written | `sankey` | `tips` | source=sex, target=day, value=total_bill | group_by(by=['sex', 'day'], agg=[{'column': 'total_bill', 'func': 'sum'}]) |
| hand_written | `dumbbell` | `gapminder_wide` | category=country, start=lifeExp_1952, end=lifeExp_2007, start_label=1952, end_label=2007 | filter(column=continent, operator===, value=Asia) |
| hand_written | `dumbbell` | `election` | category=district, start=Coderre, end=Bergeron | top_n(column=district, rank_by=total, n=15, other_label=Other) |
| hand_written | `dumbbell` | `medals_wide` | category=nation, start=silver, end=gold | none |

37 chart types, 75 fixtures.
