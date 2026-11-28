import json, sys
OUT = sys.argv[1]
# name, abbr, capital, largest city, region, nickname
S = """Alabama|AL|Montgomery|-|South|Yellowhammer State
Alaska|AK|Juneau|Anchorage|West|The Last Frontier
Arizona|AZ|Phoenix|Phoenix|West|Grand Canyon State
Arkansas|AR|Little Rock|Little Rock|South|The Natural State
California|CA|Sacramento|Los Angeles|West|Golden State
Colorado|CO|Denver|Denver|West|Centennial State
Connecticut|CT|Hartford|Bridgeport|Northeast|Constitution State
Delaware|DE|Dover|Wilmington|South|First State
Florida|FL|Tallahassee|Jacksonville|South|Sunshine State
Georgia|GA|Atlanta|Atlanta|South|Peach State
Hawaii|HI|Honolulu|Honolulu|West|Aloha State
Idaho|ID|Boise|Boise|West|Gem State
Illinois|IL|Springfield|Chicago|Midwest|Prairie State
Indiana|IN|Indianapolis|Indianapolis|Midwest|Hoosier State
Iowa|IA|Des Moines|Des Moines|Midwest|Hawkeye State
Kansas|KS|Topeka|Wichita|Midwest|Sunflower State
Kentucky|KY|Frankfort|Louisville|South|Bluegrass State
Louisiana|LA|Baton Rouge|New Orleans|South|Pelican State
Maine|ME|Augusta|Portland|Northeast|Pine Tree State
Maryland|MD|Annapolis|Baltimore|South|Old Line State
Massachusetts|MA|Boston|Boston|Northeast|Bay State
Michigan|MI|Lansing|Detroit|Midwest|Great Lakes State
Minnesota|MN|Saint Paul|Minneapolis|Midwest|North Star State
Mississippi|MS|Jackson|Jackson|South|Magnolia State
Missouri|MO|Jefferson City|Kansas City|Midwest|Show Me State
Montana|MT|Helena|Billings|West|Treasure State
Nebraska|NE|Lincoln|Omaha|Midwest|Cornhusker State
Nevada|NV|Carson City|Las Vegas|West|Silver State
New Hampshire|NH|Concord|Manchester|Northeast|Granite State
New Jersey|NJ|Trenton|Newark|Northeast|Garden State
New Mexico|NM|Santa Fe|Albuquerque|West|Land of Enchantment
New York|NY|Albany|New York City|Northeast|Empire State
North Carolina|NC|Raleigh|Charlotte|South|Tar Heel State
North Dakota|ND|Bismarck|Fargo|Midwest|Peace Garden State
Ohio|OH|Columbus|Columbus|Midwest|Buckeye State
Oklahoma|OK|Oklahoma City|Oklahoma City|South|Sooner State
Oregon|OR|Salem|Portland|West|Beaver State
Pennsylvania|PA|Harrisburg|Philadelphia|Northeast|Keystone State
Rhode Island|RI|Providence|Providence|Northeast|Ocean State
South Carolina|SC|Columbia|Charleston|South|Palmetto State
South Dakota|SD|Pierre|Sioux Falls|Midwest|Mount Rushmore State
Tennessee|TN|Nashville|Nashville|South|Volunteer State
Texas|TX|Austin|Houston|South|Lone Star State
Utah|UT|Salt Lake City|Salt Lake City|West|Beehive State
Vermont|VT|Montpelier|Burlington|Northeast|Green Mountain State
Virginia|VA|Richmond|Virginia Beach|South|Old Dominion
Washington|WA|Olympia|Seattle|West|Evergreen State
West Virginia|WV|Charleston|Charleston|South|Mountain State
Wisconsin|WI|Madison|Milwaukee|Midwest|Badger State
Wyoming|WY|Cheyenne|Cheyenne|West|Equality State"""
out = []
for line in S.splitlines():
    n, ab, cap, big, reg, nick = line.split("|")
    d = {"name": n, "abbreviation": ab, "capital": cap, "largest_city": big,
         "region": reg, "nickname": nick}
    if big == "-":  # changed recently (Birmingham -> Huntsville); not a stable fact
        del d["largest_city"]
    out.append(d)
assert len(out) == 50
json.dump(out, open(OUT + "/us_states.json", "w"), indent=1)
