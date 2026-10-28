"""
Gallery data configuration for ChaRtBot
Add new gallery items by appending to the GALLERY_DATA list
The grid is 3 columns wide, so keep the list at a multiple of 3
"""

GALLERY_DATA = [
    {
        "image": "/assets/gallery/1_image.png",
        "prompt": "What was the vote share for each party in 2020?",
        "csv_link": "/assets/gallery/datasets/1976-2020_president.csv",
        "badge": "Donut"
    },
    {
        "image": "/assets/gallery/2_image.png",
        "prompt": "Visualise in a sankey diagram.",
        "csv_link": "/assets/gallery/datasets/sankey_energy.csv",
        "badge": "Sankey"
    },
    {
        "image": "/assets/gallery/3_image.png",
        "prompt": "Who was the winning candidate per state in the year 1988?",
        "csv_link": "/assets/gallery/datasets/1976-2020_president.csv",
        "badge": "Choropleth"
    },
    {
        "image": "/assets/gallery/4_image.png",
        "prompt": "Create a sunburst chart showing the launch ecosystem hierarchy for the year 2005 Use Company as the first level, Rocket as the second level, Mission as the third level, and MissionStatus as the outer level.",
        "csv_link": "/assets/gallery/datasets/space_missions_data.csv",
        "badge": "Hierarchical"
    },
    {
        "image": "/assets/gallery/5_image.png",
        "prompt": "Depict the sum of the purchase amount per day of the week using a heatmap. The X-axis should represent the months, labelled with month names, and the Y-axis should represent the days of the week. Use colour to depict the purchase amounts, with the X-axis ordered chronologically by both days and months.",
        "csv_link": "/assets/gallery/datasets/amazon-purchases-2021-sample-5k.csv",
        "badge": "Heatmap"
    },
    {
        "image": "/assets/gallery/6_image.png",
        "prompt": "Create a bubble chart that visualises rocket launch prices over the years Use Date on the x-axis and Price on the y-axis. Size each bubble by Price to reflect the relative cost of each mission. colour the bubbles by Company. Ensure bubbles are semi-transparent to avoid overlap issues. Add detailed hover tooltips showing Company, Rocket, Mission, Location, MissionStatus, and Price.",
        "csv_link": "/assets/gallery/datasets/space_missions_data.csv",
        "badge": "Bubble"
    },
    {
        "image": "/assets/gallery/7_image.png",
        "prompt": "Depict the difference in the number of goals scored by the teams in 2011 and 2015 in a dumbbell chart",
        "csv_link": "/assets/gallery/datasets/ewf_appearances.csv",
        "badge": "Dumbbell"
    },
    {
        "image": "/assets/gallery/8_image.png",
        "prompt": "Create a calendar-like circular gold price chart for the year 2020, wherein going clock-wise on the chart will move from Jan -> Dec. Each month shall have a number of bars equal to the number of days in that month. The length of each bar will represent the price of gold on that day. Use a mustard colour for all the bars.",
        "csv_link": "/assets/gallery/datasets/gold prices.csv",
        "badge": "Circular"
    },
    {
        "image": "/assets/gallery/9_image.png",
        "prompt": "Depict each category by order value for the month of December in a horizontal bar chart, remove the category Other",
        "csv_link": "/assets/gallery/datasets/amazon-purchases-2021-sample-5k.csv",
        "badge": "Bar"
    }
]
