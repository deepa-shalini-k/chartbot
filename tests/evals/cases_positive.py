"""Positive cases: three per chart type, one per phrasing style.

  explicit     the chart is named; the expected set is exactly that type
  intent       the chart type is not named; the expected set lists every defensible type
  constrained  many options at once: colours, log axis, trendline, facets, barmode, orientation, top-N, marginals

Every dataset used here is one the coverage matrix (coverage.py) proves can render that chart type, so a live failure is the
model's. None of these prompts were used to tune chartbot/prompts.py.
"""
from tests.evals.registry import add


def pos(chart_type: str, style: str, dataset: str, prompt: str, defensible: set[str] | None = None) -> None:
    add("positive", dataset, prompt, stratum=chart_type, style=style, chart=defensible or chart_type)


# --- cartesian
pos("scatter", "explicit", "gapminder_2007", "Scatter plot of GDP per capita against life expectancy")
pos("scatter", "intent", "gapminder_2007", "Is richer always healthier? Show how wealth relates to life expectancy across countries")
pos("scatter", "constrained", "gapminder_2007",
    "Scatter of gdpPercap vs lifeExp, bubble size by population, coloured by continent in blue, orange, green, pink and purple, "
    "log scale on x, with an OLS trendline")

pos("line", "explicit", "stocks_long", "Line chart of share prices over time, one line per ticker")
pos("line", "intent", "stocks_long", "How did the different stocks move over the two years?", {"line", "area"})
pos("line", "constrained", "stocks_long",
    "Line chart of price by date for GOOG, AAPL and AMZN only, log scale on y, one panel per ticker side by side, in red, blue and green")

pos("area", "explicit", "gapminder", "Stacked area chart of total population by continent over the years")
pos("area", "intent", "gapminder", "How has the world's population grown, split by continent?", {"area", "line", "bar"})
pos("area", "constrained", "gapminder",
    "Area chart of total population over the years for Asia and Europe only, in teal and orange, with a log scale on y")

pos("bar", "explicit", "tips", "Bar chart of total tips by day")
pos("bar", "intent", "tips", "Which day of the week do waiters earn the most in tips?")
pos("bar", "constrained", "tips",
    "Horizontal grouped bar chart of average tip by day, split by smoker, in navy and orange, top 3 days only")

pos("funnel", "explicit", "funnel", "Funnel chart of users at each stage for the Search channel")
pos("funnel", "intent", "funnel", "Where do we lose the most visitors between landing on the site and paying?",
    {"funnel", "bar", "funnel_area"})
pos("funnel", "constrained", "funnel", "Funnel of users by stage comparing the Search and Email channels, in purple and gold")

pos("strip", "explicit", "tips", "Strip plot of total bill by day")
pos("strip", "intent", "tips", "Show every individual bill for each day so I can see how they cluster", {"strip", "scatter"})
pos("strip", "constrained", "tips",
    "Strip chart of total bill by day, coloured by sex, one panel per meal time, log scale on y, in teal and magenta")

pos("box", "explicit", "gapminder_2007", "Box plot of life expectancy by continent")
pos("box", "intent", "gapminder_2007", "How spread out is life expectancy within each continent, and are there outliers?",
    {"box", "violin", "strip"})
pos("box", "constrained", "gapminder_2007",
    "Horizontal box plot of life expectancy by continent, each continent in its own colour: green, orange, blue, red and purple")

pos("violin", "explicit", "iris", "Violin plot of petal length by species")
pos("violin", "intent", "iris", "What does the distribution of petal length look like for each iris species?",
    {"violin", "box", "histogram", "strip", "ecdf"})
pos("violin", "constrained", "iris",
    "Horizontal violin plot of sepal length by species, coloured by species in #1b9e77, #d95f02 and #7570b3")

pos("histogram", "explicit", "tips", "Histogram of total bill")
pos("histogram", "intent", "tips", "How are bill amounts distributed?", {"histogram", "ecdf", "box", "violin"})
pos("histogram", "constrained", "tips",
    "Histogram of tip with 25 bins, lunch and dinner as overlaid bars in two colours, one panel per day")

pos("ecdf", "explicit", "gapminder_2007", "ECDF of life expectancy by continent")
pos("ecdf", "intent", "gapminder_2007", "What share of countries have a life expectancy below 60, within each continent?")
pos("ecdf", "constrained", "gapminder_2007",
    "Cumulative distribution of GDP per capita for each continent, log scale on x, in five distinct colours")

pos("density_heatmap", "explicit", "tips", "Density heatmap of total bill versus tip")
pos("density_heatmap", "intent", "tips", "Where do most bill and tip combinations pile up? A scatter hides it because the points overlap",
    {"density_heatmap", "density_contour"})
pos("density_heatmap", "constrained", "iris",
    "Density heatmap of petal length versus petal width with 20 bins, white to dark red, one panel per species")

pos("density_contour", "explicit", "iris", "Density contour plot of sepal length versus sepal width")
pos("density_contour", "intent", "iris", "Show the regions where iris flowers cluster by sepal size, as outlines rather than points",
    {"density_contour", "density_heatmap"})
pos("density_contour", "constrained", "iris",
    "Contour density of sepal length against sepal width, one colour per species, with histogram marginals on both axes")

# --- timeline
pos("timeline", "explicit", "projects", "Timeline of tasks from start date to end date")
pos("timeline", "intent", "projects", "When is each task running, and which tasks overlap?")
pos("timeline", "constrained", "projects",
    "Gantt-style timeline of the tasks that are not Done, coloured by team in blue, orange, green and red, sorted by start date")

# --- part of whole
pos("pie", "explicit", "tips", "Pie chart of total tips by day")
pos("pie", "intent", "tips", "What fraction of all tips comes on each day?", {"pie", "bar", "treemap"})
pos("pie", "constrained", "tips", "Pie chart of total bill by day, in blue, orange, green and grey")

pos("funnel_area", "explicit", "funnel", "Funnel area chart of the stages for the Email channel")
pos("funnel_area", "intent", "funnel", "Show the share of Email users still remaining at each step, as a narrowing shape",
    {"funnel_area", "funnel"})
pos("funnel_area", "constrained", "funnel",
    "Funnel-area chart of users by stage for the Search channel, in five shades of blue, labelled with values")

# --- hierarchical
pos("sunburst", "explicit", "gapminder_2007", "Sunburst of continent then country by population")
pos("sunburst", "intent", "gapminder_2007", "How is the world's population split across continents and the countries inside them?",
    {"sunburst", "treemap", "icicle"})
pos("sunburst", "constrained", "gapminder_2007",
    "Sunburst of continent then country, sized by population and coloured by life expectancy, Europe and Asia only")

pos("treemap", "explicit", "tips", "Treemap of total bill by day, then sex, then smoker")
pos("treemap", "intent", "tips",
    "Break all the money spent down by day, then gender, then smoking status, so I can compare the biggest chunks",
    {"treemap", "sunburst", "icicle"})
pos("treemap", "constrained", "tips",
    "Treemap of day then meal time sized by total bill and coloured by tip, in an orange sequential palette")

pos("icicle", "explicit", "gapminder_2007", "Icicle chart of continent then country by population")
pos("icicle", "intent", "gapminder_2007", "Compare countries' populations nested under their continent, level by level",
    {"icicle", "treemap", "sunburst"})
pos("icicle", "constrained", "gapminder_2007",
    "Icicle chart of continent then country by population, only Africa and Oceania, coloured by life expectancy")

# --- matrix
pos("imshow", "explicit", "iris_corr", "Heatmap of the correlation matrix")
pos("imshow", "intent", "gapminder_corr", "Which of year, life expectancy, population and GDP per capita are most strongly related?",
    {"imshow", "scatter_matrix"})
pos("imshow", "constrained", "iris_corr",
    "Heatmap of the correlation table in a red, white and blue diverging colour scale, with the feature names down the side")

# --- 3d
pos("scatter_3d", "explicit", "iris", "3D scatter of sepal length, sepal width and petal width")
pos("scatter_3d", "intent", "iris", "Can I see three flower measurements at once and still tell the species apart?",
    {"scatter_3d", "scatter_matrix", "scatter"})
pos("scatter_3d", "constrained", "gapminder_2007",
    "3D scatter of gdpPercap, lifeExp and pop, coloured by continent, with a log scale on x")

pos("line_3d", "explicit", "gapminder", "3D line chart of year, life expectancy and GDP per capita for Japan, India and Brazil")
pos("line_3d", "intent", "gapminder",
    "Trace the path Japan, India and Brazil took through life expectancy and wealth over the years",
    {"line_3d", "line", "scatter_3d", "scatter"})
pos("line_3d", "constrained", "gapminder",
    "3D line plot of year, lifeExp and gdpPercap for Kenya, Norway and Thailand, one line per country in red, blue and green")

# --- multidimensional
pos("scatter_matrix", "explicit", "iris", "Scatter matrix of all four measurements coloured by species")
pos("scatter_matrix", "intent", "iris", "Show how every pair of measurements relate to each other in one view",
    {"scatter_matrix", "imshow"})
pos("scatter_matrix", "constrained", "tips", "Scatter matrix of total bill, tip and size, coloured by meal time in two custom colours")

pos("parallel_coordinates", "explicit", "iris", "Parallel coordinates plot of the four iris measurements coloured by species id")
pos("parallel_coordinates", "intent", "iris", "Compare iris flowers across all four measurements at once, one line per flower",
    {"parallel_coordinates", "scatter_matrix"})
pos("parallel_coordinates", "constrained", "gapminder_2007",
    "Parallel coordinates of life expectancy, GDP per capita and population for every country, coloured by life expectancy in viridis")

pos("parallel_categories", "explicit", "tips", "Parallel categories diagram of sex, smoker, day and time")
pos("parallel_categories", "intent", "tips", "How do diners' traits (gender, smoking, day, meal) combine and flow into each other?",
    {"parallel_categories", "sankey"})
pos("parallel_categories", "constrained", "tips",
    "Parallel categories of sex, smoker and day, with the ribbons coloured by party size in a blue sequential scale")

# --- tile maps
pos("scatter_map", "explicit", "carshare", "Scatter map of the car-share locations")
pos("scatter_map", "intent", "carshare", "Where in the city are the car-share hotspots?", {"scatter_map", "density_map", "scatter_geo"})
pos("scatter_map", "constrained", "carshare",
    "Scatter map of centroid points sized by car_hours and coloured by peak_hour, using a red colour scale")

pos("line_map", "explicit", "trip", "Line map of the road trip route in order of stops")
pos("line_map", "intent", "trip", "Draw the route the road trip took from the first stop to the last on a street map",
    {"line_map", "line_geo"})
pos("line_map", "constrained", "trip",
    "Line map of the trip with the city name on every stop, coloured by day in red, green and blue")

pos("density_map", "explicit", "carshare", "Density map of car hours across the city")
pos("density_map", "intent", "carshare",
    "Where is car-share demand most intense? A smooth heat overlay on a map would be ideal",
    {"density_map", "scatter_map"})
pos("density_map", "constrained", "carshare", "Density map weighted by car hours, in yellow to red colours")

# --- outline maps
pos("scatter_geo", "explicit", "trip", "Scatter geo plot of the trip stops on an outline map of North America")
pos("scatter_geo", "intent", "trip", "Show where the stops on the trip are on a plain political map", {"scatter_geo", "scatter_map"})
pos("scatter_geo", "constrained", "trip",
    "Scatter geo of the stops sized by leg kilometres, labelled with the city, coloured by day, scoped to North America")

pos("line_geo", "explicit", "trip", "Line geo chart of the trip route over an outline map")
pos("line_geo", "intent", "trip", "Connect the trip's stops with lines on a basic country-outline map", {"line_geo", "line_map"})
pos("line_geo", "constrained", "trip", "Line geo of the route, scoped to North America, in dark red, with the city names shown")

pos("choropleth", "explicit", "sales", "Choropleth of total sales by US state")
pos("choropleth", "intent", "gapminder_2007", "Which parts of the world live the longest?", {"choropleth", "bar", "box"})
pos("choropleth", "constrained", "gapminder_2007",
    "Choropleth coloured by population using the iso_alpha codes, red to yellow scale, Europe only")

# --- polar
pos("scatter_polar", "explicit", "wind", "Polar scatter of wind frequency by direction")
pos("scatter_polar", "intent", "wind", "Which compass directions does the wind come from most often?",
    {"bar_polar", "scatter_polar", "line_polar", "bar"})
pos("scatter_polar", "constrained", "wind",
    "Polar scatter of frequency against direction, coloured by wind strength, with bigger markers for higher frequency")

pos("line_polar", "explicit", "wind", "Line polar chart of frequency by direction for each strength")
pos("line_polar", "intent", "wind", "Draw the wind frequency around the compass as a closed shape, one per strength",
    {"line_polar", "scatter_polar", "bar_polar"})
pos("line_polar", "constrained", "wind",
    "Polar line chart of wind frequency by direction for the strengths 0-1 and 1-2 only, in blue and orange")

pos("bar_polar", "explicit", "wind", "Wind rose: polar bar chart of frequency by direction coloured by strength")
pos("bar_polar", "intent", "wind", "Show where the wind blows from, and how strongly, the way meteorologists do",
    {"bar_polar", "scatter_polar", "line_polar"})
pos("bar_polar", "constrained", "wind", "Polar bar chart of frequency by direction stacked by strength, in a blue sequential palette")

# --- ternary
pos("scatter_ternary", "explicit", "election", "Ternary scatter plot of the three candidates' votes")
pos("scatter_ternary", "intent", "election", "How is the vote shared between the three candidates in each district, in one picture?",
    {"scatter_ternary", "bar"})
pos("scatter_ternary", "constrained", "election",
    "Ternary scatter of Coderre, Bergeron and Joly votes, coloured by winner in blue, orange and green, sized by total votes")

pos("line_ternary", "explicit", "election", "Ternary line chart of Coderre, Bergeron and Joly votes")
pos("line_ternary", "intent", "election",
    "Trace a path through the districts in the order listed, showing the three-way vote split",
    {"line_ternary", "scatter_ternary"})
pos("line_ternary", "constrained", "election",
    "Line ternary of Coderre, Bergeron and Joly, one colour per result type, in red and teal")

# --- hand written
pos("sankey", "explicit", "medals_long", "Sankey diagram from nation to medal using the count")
pos("sankey", "intent", "tips", "How does the money spent split between men and women, and then across the days?",
    {"sankey", "bar", "sunburst", "treemap"})
pos("sankey", "constrained", "medals_long", "Sankey of nation to medal weighted by count, in gold, silver and bronze colours")

pos("dumbbell", "explicit", "gapminder_wide", "Dumbbell chart of life expectancy in 1952 and 2007 for Asian countries")
pos("dumbbell", "intent", "gapminder_wide", "How much longer do people live now than in 1952 in each African country?",
    {"dumbbell", "bar", "scatter"})
pos("dumbbell", "constrained", "gapminder_wide",
    "Dumbbell of GDP per capita in 1952 versus 2007 for the 15 countries with the largest 2007 population, 1952 in orange and 2007 in blue")
