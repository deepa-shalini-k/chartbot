"""Reference data for geographic detection and map hooks (no external dependency)."""

US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}
US_STATE_CODES = set(US_STATES.values())

_COUNTRY_TEXT = """
Afghanistan:AFG;Albania:ALB;Algeria:DZA;Andorra:AND;Angola:AGO;Argentina:ARG;Armenia:ARM;Australia:AUS;
Austria:AUT;Azerbaijan:AZE;Bahamas:BHS;Bahrain:BHR;Bangladesh:BGD;Barbados:BRB;Belarus:BLR;Belgium:BEL;
Belize:BLZ;Benin:BEN;Bhutan:BTN;Bolivia:BOL;Bosnia and Herzegovina:BIH;Botswana:BWA;Brazil:BRA;Brunei:BRN;
Bulgaria:BGR;Burkina Faso:BFA;Burundi:BDI;Cambodia:KHM;Cameroon:CMR;Canada:CAN;Cape Verde:CPV;
Central African Republic:CAF;Chad:TCD;Chile:CHL;China:CHN;Colombia:COL;Comoros:COM;Congo:COG;
Democratic Republic of the Congo:COD;Costa Rica:CRI;Cote d'Ivoire:CIV;Croatia:HRV;Cuba:CUB;Cyprus:CYP;
Czechia:CZE;Denmark:DNK;Djibouti:DJI;Dominican Republic:DOM;Ecuador:ECU;Egypt:EGY;El Salvador:SLV;
Equatorial Guinea:GNQ;Eritrea:ERI;Estonia:EST;Eswatini:SWZ;Ethiopia:ETH;Fiji:FJI;Finland:FIN;France:FRA;
Gabon:GAB;Gambia:GMB;Georgia:GEO;Germany:DEU;Ghana:GHA;Greece:GRC;Guatemala:GTM;Guinea:GIN;
Guinea-Bissau:GNB;Guyana:GUY;Haiti:HTI;Honduras:HND;Hong Kong:HKG;Hungary:HUN;Iceland:ISL;India:IND;
Indonesia:IDN;Iran:IRN;Iraq:IRQ;Ireland:IRL;Israel:ISR;Italy:ITA;Jamaica:JAM;Japan:JPN;Jordan:JOR;
Kazakhstan:KAZ;Kenya:KEN;Kuwait:KWT;Kyrgyzstan:KGZ;Laos:LAO;Latvia:LVA;Lebanon:LBN;Lesotho:LSO;
Liberia:LBR;Libya:LBY;Liechtenstein:LIE;Lithuania:LTU;Luxembourg:LUX;Macao:MAC;Madagascar:MDG;Malawi:MWI;
Malaysia:MYS;Maldives:MDV;Mali:MLI;Malta:MLT;Mauritania:MRT;Mauritius:MUS;Mexico:MEX;Moldova:MDA;
Monaco:MCO;Mongolia:MNG;Montenegro:MNE;Morocco:MAR;Mozambique:MOZ;Myanmar:MMR;Namibia:NAM;Nepal:NPL;
Netherlands:NLD;New Zealand:NZL;Nicaragua:NIC;Niger:NER;Nigeria:NGA;North Korea:PRK;North Macedonia:MKD;
Norway:NOR;Oman:OMN;Pakistan:PAK;Palestine:PSE;Panama:PAN;Papua New Guinea:PNG;Paraguay:PRY;Peru:PER;
Philippines:PHL;Poland:POL;Portugal:PRT;Puerto Rico:PRI;Qatar:QAT;Romania:ROU;Russia:RUS;Rwanda:RWA;
Saudi Arabia:SAU;Senegal:SEN;Serbia:SRB;Seychelles:SYC;Sierra Leone:SLE;Singapore:SGP;Slovakia:SVK;
Slovenia:SVN;Somalia:SOM;South Africa:ZAF;South Korea:KOR;South Sudan:SSD;Spain:ESP;Sri Lanka:LKA;
Sudan:SDN;Suriname:SUR;Sweden:SWE;Switzerland:CHE;Syria:SYR;Taiwan:TWN;Tajikistan:TJK;Tanzania:TZA;
Thailand:THA;Timor-Leste:TLS;Togo:TGO;Trinidad and Tobago:TTO;Tunisia:TUN;Turkey:TUR;Turkmenistan:TKM;
Uganda:UGA;Ukraine:UKR;United Arab Emirates:ARE;United Kingdom:GBR;United States:USA;Uruguay:URY;
Uzbekistan:UZB;Venezuela:VEN;Vietnam:VNM;Yemen:YEM;Zambia:ZMB;Zimbabwe:ZWE;Kosovo:XKX
"""

COUNTRIES = {}
for _pair in _COUNTRY_TEXT.replace("\n", "").split(";"):
    if ":" in _pair:
        _name, _code = _pair.rsplit(":", 1)
        COUNTRIES[_name.strip().lower()] = _code.strip()

_ALIASES = {
    "usa": "USA", "us": "USA", "u.s.": "USA", "u.s.a.": "USA", "united states of america": "USA",
    "america": "USA", "uk": "GBR", "u.k.": "GBR", "great britain": "GBR", "britain": "GBR", "england": "GBR",
    "uae": "ARE", "russian federation": "RUS", "south korea": "KOR", "korea, south": "KOR",
    "republic of korea": "KOR", "korea": "KOR", "north korea": "PRK", "viet nam": "VNM",
    "czech republic": "CZE", "ivory coast": "CIV", "cote d’ivoire": "CIV", "côte d'ivoire": "CIV",
    "burma": "MMR", "swaziland": "SWZ", "macedonia": "MKD", "holland": "NLD", "the netherlands": "NLD",
    "turkiye": "TUR", "türkiye": "TUR", "democratic republic of congo": "COD", "dr congo": "COD",
    "drc": "COD", "congo, dem. rep.": "COD", "congo (kinshasa)": "COD", "congo (brazzaville)": "COG",
    "republic of the congo": "COG", "iran, islamic rep.": "IRN", "syrian arab republic": "SYR",
    "lao pdr": "LAO", "cabo verde": "CPV", "east timor": "TLS", "the bahamas": "BHS", "the gambia": "GMB",
    "hong kong sar": "HKG", "taiwan, china": "TWN", "slovak republic": "SVK", "venezuela, rb": "VEN",
    "egypt, arab rep.": "EGY", "yemen, rep.": "YEM", "kyrgyz republic": "KGZ", "bolivia (plurinational state of)": "BOL",
    # World Bank / Gapminder spellings: the comma puts the qualifier last, so the plain name never matched
    "congo, rep.": "COG", "hong kong, china": "HKG", "korea, rep.": "KOR", "west bank and gaza": "PSE",
}
COUNTRIES.update(_ALIASES)
COUNTRY_CODES = {code for code in COUNTRIES.values()}

LAT_NAMES = {"lat", "latitude", "lat_deg", "y_lat"}
LON_NAMES = {"lon", "lng", "long", "longitude", "lon_deg", "x_lon"}
