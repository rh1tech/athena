import re
# One spelling: American, to match the rest of the fact DB ("aluminum").
US = {"colour": "color", "colours": "colors", "colourful": "colorful", "flavour": "flavor", "odour": "odor",
      "honour": "honor", "honoured": "honored", "neighbour": "neighbor", "neighbours": "neighbors",
      "marvellous": "marvelous", "labour": "labor", "favourite": "favorite", "grey": "gray",
      "fantasise": "fantasize", "centre": "center", "metre": "meter", "metres": "meters", "theatre": "theater",
      "travelled": "traveled", "jewellery": "jewelry", "organise": "organize", "realise": "realize",
      "litre": "liter", "litres": "liters", "kilometre": "kilometer", "kilometres": "kilometers",
      "behaviour": "behavior", "harbour": "harbor", "armour": "armor", "humour": "humor", "rumour": "rumor", "practising": "practicing"}
def us(s):
    return re.sub(r"[A-Za-z]+", lambda m: US.get(m.group(0), US.get(m.group(0).lower(), m.group(0)).capitalize()
                  if m.group(0)[0].isupper() and m.group(0).lower() in US else US.get(m.group(0), m.group(0))), s)
def deep_us(x):
    if isinstance(x, str): return us(x)
    if isinstance(x, list): return [deep_us(v) for v in x]
    if isinstance(x, dict): return {k: deep_us(v) for k, v in x.items()}
    return x
