"""
Region-aware source intelligence for respectful product discovery.

The catalog intentionally stores metadata separately from scraping logic. It
builds direct store-search sources when a public query URL is known or can be
reasonably inferred, and discovery-only search URLs when a country needs local
coverage without pretending every store has a stable scrapeable search page.
"""

import re
from functools import lru_cache
from urllib.parse import quote_plus, urlparse


REGION_PRESETS = {
    "GLOBAL": {
        "label": "Worldwide",
        "countries": [],
        "currencies": [],
        "languages": ["en"],
        "cc_tlds": [],
    },
    "MM": {
        "label": "Myanmar",
        "countries": ["Myanmar", "Burma"],
        "currencies": ["MMK", "Ks"],
        "languages": ["my", "en"],
        "cc_tlds": [".mm", ".com.mm"],
    },
    "JP": {
        "label": "Japan",
        "countries": ["Japan"],
        "currencies": ["JPY", "Yen"],
        "languages": ["ja", "en"],
        "cc_tlds": [".jp", ".co.jp"],
    },
    "CN": {
        "label": "China",
        "countries": ["China", "Hong Kong"],
        "currencies": ["CNY", "RMB", "HKD"],
        "languages": ["zh", "en"],
        "cc_tlds": [".cn", ".com.cn", ".hk"],
    },
    "RU": {
        "label": "Russia",
        "countries": ["Russia"],
        "currencies": ["RUB"],
        "languages": ["ru", "en"],
        "cc_tlds": [".ru"],
    },
    "TH": {
        "label": "Thailand",
        "countries": ["Thailand"],
        "currencies": ["THB", "Baht"],
        "languages": ["th", "en"],
        "cc_tlds": [".th", ".co.th"],
    },
    "SEA": {
        "label": "Southeast Asia",
        "countries": ["Thailand", "Myanmar", "Vietnam", "Malaysia", "Singapore", "Indonesia", "Philippines", "Bangladesh"],
        "currencies": ["THB", "MMK", "VND", "MYR", "SGD", "IDR", "PHP", "BDT"],
        "languages": ["en", "th", "my", "vi", "ms", "id", "tl", "bn"],
        "cc_tlds": [".th", ".mm", ".vn", ".my", ".sg", ".id", ".ph", ".bd"],
    },
    "EU": {
        "label": "Europe",
        "countries": ["Germany", "France", "Italy", "Spain", "Netherlands", "Poland", "United Kingdom", "Turkey"],
        "currencies": ["EUR", "GBP", "PLN", "TRY"],
        "languages": ["en", "de", "fr", "it", "es", "nl", "pl", "tr"],
        "cc_tlds": [".de", ".fr", ".it", ".es", ".nl", ".pl", ".co.uk", ".uk", ".tr"],
    },
    "AMERICAS": {
        "label": "Americas",
        "countries": ["United States", "Canada", "Mexico", "Brazil", "Argentina", "Chile"],
        "currencies": ["USD", "CAD", "MXN", "BRL", "ARS", "CLP"],
        "languages": ["en", "es", "pt", "fr"],
        "cc_tlds": [".com", ".ca", ".com.mx", ".com.br", ".com.ar", ".cl"],
    },
    "MEA": {
        "label": "Middle East & Africa",
        "countries": ["United Arab Emirates", "Saudi Arabia", "Egypt", "South Africa", "Nigeria", "Kenya"],
        "currencies": ["AED", "SAR", "EGP", "ZAR", "NGN", "KES"],
        "languages": ["en", "ar", "fr"],
        "cc_tlds": [".ae", ".sa", ".eg", ".za", ".ng", ".ke"],
    },
    "CUSTOM": {
        "label": "Custom",
        "countries": [],
        "currencies": [],
        "languages": ["en"],
        "cc_tlds": [],
    },
}

GROUP_REGION_CODES = {
    "SEA": {"MM", "TH", "VN", "MY", "SG", "ID", "PH", "BD"},
    "EU": {"EU", "UK", "DE", "FR", "IT", "ES", "NL", "PL", "TR"},
    "AMERICAS": {"US", "CA", "MX", "BR", "AR", "CL"},
    "MEA": {"AE", "SA", "EG", "ZA", "NG", "KE"},
}

# name | domain | regions | countries | categories | tier | priority
CATALOG_ROWS = """
Amazon|amazon.com|GLOBAL,US|United States|marketplace,general|marketplace|92
eBay|ebay.com|GLOBAL,US|United States|marketplace,general,resale|marketplace|90
AliExpress|aliexpress.com|GLOBAL,CN|China|marketplace,general|marketplace|88
Alibaba|alibaba.com|GLOBAL,CN|China|marketplace,wholesale|wholesale|87
Temu|temu.com|GLOBAL,CN,US|China,United States|marketplace,general|marketplace|84
Etsy|etsy.com|GLOBAL,US|United States|marketplace,handmade,fashion,home|marketplace|82
Rakuten|rakuten.co.jp|JP|Japan|marketplace,general|marketplace|95
Mercado Libre|mercadolibre.com|AMERICAS,MX,AR,CL|Mexico,Argentina,Chile|marketplace,general|marketplace|86
Shopee|shopee.com|SEA|Singapore,Thailand,Malaysia,Indonesia,Philippines,Vietnam|marketplace,general|marketplace|88
Lazada|lazada.com|SEA|Singapore,Thailand,Malaysia,Indonesia,Philippines,Vietnam|marketplace,general|marketplace|87
TikTok Shop|shop.tiktok.com|GLOBAL,US,SEA|United States,Singapore,Thailand,Indonesia,Malaysia,Philippines|marketplace,social-commerce|marketplace|75
JD.com|jd.com|CN|China|marketplace,general,electronics|marketplace|94
Tmall|tmall.com|CN|China|marketplace,general|marketplace|93
Taobao|taobao.com|CN|China|marketplace,general|marketplace|92
Pinduoduo|pinduoduo.com|CN|China|marketplace,general|marketplace|86
Coupang|coupang.com|KR|South Korea|marketplace,general|marketplace|84
Flipkart|flipkart.com|IN|India|marketplace,general,electronics|marketplace|84
Meesho|meesho.com|IN|India|marketplace,fashion,general|marketplace|76
Snapdeal|snapdeal.com|IN|India|marketplace,general|marketplace|74
Noon|noon.com|MEA,AE,SA,EG|United Arab Emirates,Saudi Arabia,Egypt|marketplace,general|marketplace|84
Hepsiburada|hepsiburada.com|EU,TR|Turkey|marketplace,general|marketplace|82
Trendyol|trendyol.com|EU,TR|Turkey|marketplace,fashion,general|marketplace|82
Ozon|ozon.ru|RU|Russia|marketplace,general|marketplace|94
Wildberries|wildberries.ru|RU|Russia|marketplace,fashion,general|marketplace|92
Allegro|allegro.pl|EU,PL|Poland|marketplace,general|marketplace|86
Bol.com|bol.com|EU,NL|Netherlands|marketplace,general|marketplace|80
Cdiscount|cdiscount.com|EU,FR|France|marketplace,general|marketplace|80
Jumia|jumia.com|MEA,NG,KE,EG,ZA|Nigeria,Kenya,Egypt,South Africa|marketplace,general|marketplace|80
Takealot|takealot.com|MEA,ZA|South Africa|marketplace,general|marketplace|78
Wish|wish.com|GLOBAL,US|United States|marketplace,general|marketplace|70
ASOS|asos.com|GLOBAL,UK|United Kingdom|fashion|retailer|76
SHEIN|shein.com|GLOBAL,CN|China|fashion|retailer|78
Zara|zara.com|GLOBAL,ES|Spain|fashion|retailer|76
H&M|hm.com|GLOBAL,EU,SE|Sweden|fashion|retailer|74
Uniqlo|uniqlo.com|GLOBAL,JP|Japan|fashion|retailer|78
Mango|mango.com|GLOBAL,ES|Spain|fashion|retailer|72
Bershka|bershka.com|GLOBAL,ES|Spain|fashion|retailer|70
Pull&Bear|pullandbear.com|GLOBAL,ES|Spain|fashion|retailer|70
Stradivarius|stradivarius.com|GLOBAL,ES|Spain|fashion|retailer|70
Massimo Dutti|massimodutti.com|GLOBAL,ES|Spain|fashion|retailer|70
Urban Outfitters|urbanoutfitters.com|GLOBAL,US|United States|fashion,lifestyle|retailer|70
Boohoo|boohoo.com|GLOBAL,UK|United Kingdom|fashion|retailer|68
PrettyLittleThing|prettylittlething.com|GLOBAL,UK|United Kingdom|fashion|retailer|68
Nasty Gal|nastygal.com|GLOBAL,US|United States|fashion|retailer|66
Missguided|missguided.com|GLOBAL,UK|United Kingdom|fashion|retailer|64
Fashion Nova|fashionnova.com|GLOBAL,US|United States|fashion|retailer|70
Revolve|revolve.com|GLOBAL,US|United States|fashion,luxury|retailer|72
Free People|freepeople.com|GLOBAL,US|United States|fashion|retailer|70
Anthropologie|anthropologie.com|GLOBAL,US|United States|fashion,home|retailer|70
Abercrombie & Fitch|abercrombie.com|GLOBAL,US|United States|fashion|retailer|70
Hollister|hollisterco.com|GLOBAL,US|United States|fashion|retailer|68
American Eagle|ae.com|GLOBAL,US|United States|fashion|retailer|70
Gap|gap.com|GLOBAL,US|United States|fashion|retailer|68
Old Navy|oldnavy.gap.com|GLOBAL,US|United States|fashion|retailer|68
Banana Republic|bananarepublic.gap.com|GLOBAL,US|United States|fashion|retailer|68
COS|cos.com|GLOBAL,EU,SE|Sweden|fashion|retailer|68
Weekday|weekday.com|GLOBAL,EU,SE|Sweden|fashion|retailer|64
Monki|monki.com|GLOBAL,EU,SE|Sweden|fashion|retailer|64
Reserved|reserved.com|EU,PL|Poland|fashion|retailer|66
Zalando|zalando.com|EU,DE|Germany|fashion,marketplace|marketplace|80
Farfetch|farfetch.com|GLOBAL,UK|United Kingdom|luxury,fashion|marketplace|78
SSENSE|ssense.com|GLOBAL,CA|Canada|luxury,fashion|retailer|76
Mr Porter|mrporter.com|GLOBAL,UK|United Kingdom|luxury,fashion|retailer|76
Net-a-Porter|net-a-porter.com|GLOBAL,UK|United Kingdom|luxury,fashion|retailer|76
Mytheresa|mytheresa.com|GLOBAL,DE|Germany|luxury,fashion|retailer|74
LuisaViaRoma|luisaviaroma.com|GLOBAL,IT|Italy|luxury,fashion|retailer|74
24S|24s.com|GLOBAL,FR|France|luxury,fashion|retailer|72
Moda Operandi|modaoperandi.com|GLOBAL,US|United States|luxury,fashion|retailer|70
The RealReal|therealreal.com|GLOBAL,US|United States|luxury,resale|marketplace|72
Vestiaire Collective|vestiairecollective.com|GLOBAL,FR|France|luxury,resale|marketplace|72
Grailed|grailed.com|GLOBAL,US|United States|fashion,resale|marketplace|70
StockX|stockx.com|GLOBAL,US|United States|sneakers,resale|marketplace|78
GOAT|goat.com|GLOBAL,US|United States|sneakers,resale|marketplace|76
Stadium Goods|stadiumgoods.com|GLOBAL,US|United States|sneakers,resale|retailer|72
END. Clothing|endclothing.com|GLOBAL,UK|United Kingdom|fashion,sneakers|retailer|72
Selfridges|selfridges.com|GLOBAL,UK|United Kingdom|luxury,department-store|retailer|72
Harrods|harrods.com|GLOBAL,UK|United Kingdom|luxury,department-store|retailer|72
Saks Fifth Avenue|saksfifthavenue.com|GLOBAL,US|United States|luxury,department-store|retailer|72
Neiman Marcus|neimanmarcus.com|GLOBAL,US|United States|luxury,department-store|retailer|72
Nordstrom|nordstrom.com|GLOBAL,US|United States|department-store,fashion|retailer|72
Bloomingdale's|bloomingdales.com|GLOBAL,US|United States|department-store,fashion|retailer|70
Bergdorf Goodman|bergdorfgoodman.com|GLOBAL,US|United States|luxury,department-store|retailer|70
Harvey Nichols|harveynichols.com|GLOBAL,UK|United Kingdom|luxury,department-store|retailer|70
Browns Fashion|brownsfashion.com|GLOBAL,UK|United Kingdom|luxury,fashion|retailer|68
Flannels|flannels.com|EU,UK|United Kingdom|luxury,fashion|retailer|68
Italist|italist.com|GLOBAL,IT|Italy|luxury,fashion|marketplace|68
YOOX|yoox.com|GLOBAL,IT|Italy|luxury,fashion,outlet|retailer|70
Gilt|gilt.com|GLOBAL,US|United States|luxury,fashion,outlet|retailer|66
Rue La La|ruelala.com|GLOBAL,US|United States|luxury,fashion,outlet|retailer|66
Cettire|cettire.com|GLOBAL,AU|Australia|luxury,fashion|retailer|68
Best Buy|bestbuy.com|AMERICAS,US|United States|electronics,tech|retailer|86
Newegg|newegg.com|GLOBAL,US|United States|electronics,tech|retailer|82
B&H Photo Video|bhphotovideo.com|GLOBAL,US|United States|electronics,camera|retailer|82
Micro Center|microcenter.com|US|United States|electronics,tech|retailer|78
Currys|currys.co.uk|EU,UK|United Kingdom|electronics,tech|retailer|76
MediaMarkt|mediamarkt.com|EU,DE|Germany|electronics,tech|retailer|78
Saturn|saturn.de|EU,DE|Germany|electronics,tech|retailer|76
Fnac|fnac.com|EU,FR|France|electronics,books|retailer|76
Darty|darty.com|EU,FR|France|electronics,appliances|retailer|74
Coolblue|coolblue.nl|EU,NL|Netherlands|electronics,tech|retailer|74
Euronics|euronics.com|EU|Europe|electronics,tech|retailer|70
AO|ao.com|EU,UK|United Kingdom|electronics,appliances|retailer|70
Argos|argos.co.uk|EU,UK|United Kingdom|electronics,general|retailer|76
John Lewis|johnlewis.com|EU,UK|United Kingdom|department-store,electronics,home|retailer|74
Apple Store|apple.com|GLOBAL,US|United States|electronics,brand-store|brand|84
Samsung Shop|samsung.com|GLOBAL,KR|South Korea|electronics,brand-store|brand|82
Dell Store|dell.com|GLOBAL,US|United States|electronics,computers|brand|80
HP Store|hp.com|GLOBAL,US|United States|electronics,computers|brand|78
Lenovo Store|lenovo.com|GLOBAL,CN|China|electronics,computers|brand|78
ASUS Store|asus.com|GLOBAL,TW|Taiwan|electronics,computers|brand|76
Acer Store|acer.com|GLOBAL,TW|Taiwan|electronics,computers|brand|74
Microsoft Store|microsoft.com|GLOBAL,US|United States|electronics,software|brand|78
Sony Store|sony.com|GLOBAL,JP|Japan|electronics,brand-store|brand|78
Bose|bose.com|GLOBAL,US|United States|electronics,audio|brand|74
Logitech|logitech.com|GLOBAL,CH|Switzerland|electronics,accessories|brand|74
Razer|razer.com|GLOBAL,US|United States|electronics,gaming|brand|74
Corsair|corsair.com|GLOBAL,US|United States|electronics,gaming|brand|72
SteelSeries|steelseries.com|GLOBAL,DK|Denmark|electronics,gaming|brand|72
GameStop|gamestop.com|AMERICAS,US|United States|games,electronics|retailer|72
Adorama|adorama.com|GLOBAL,US|United States|electronics,camera|retailer|72
Sephora|sephora.com|GLOBAL,US,FR|United States,France|beauty,skincare|retailer|80
Ulta Beauty|ulta.com|US|United States|beauty,skincare|retailer|76
Lookfantastic|lookfantastic.com|GLOBAL,UK|United Kingdom|beauty,skincare|retailer|72
Cult Beauty|cultbeauty.com|GLOBAL,UK|United Kingdom|beauty,skincare|retailer|72
Space NK|spacenk.com|GLOBAL,UK|United Kingdom|beauty,skincare|retailer|70
Dermstore|dermstore.com|US|United States|beauty,skincare|retailer|70
Beauty Bay|beautybay.com|GLOBAL,UK|United Kingdom|beauty,skincare|retailer|70
YesStyle|yesstyle.com|GLOBAL,HK|Hong Kong|beauty,fashion|retailer|72
Stylevana|stylevana.com|GLOBAL,HK|Hong Kong|beauty,skincare|retailer|72
Olive Young|oliveyoung.com|GLOBAL,KR|South Korea|beauty,skincare|retailer|74
Soko Glam|sokoglam.com|GLOBAL,US|United States|beauty,skincare|retailer|68
iHerb|iherb.com|GLOBAL,US|United States|beauty,health|retailer|76
Watsons|watsons.com|SEA,HK,TH,MY,SG,PH|Hong Kong,Thailand,Malaysia,Singapore,Philippines|beauty,pharmacy|retailer|74
Guardian|guardian.com.sg|SEA,SG,MY|Singapore,Malaysia|beauty,pharmacy|retailer|70
Boots|boots.com|EU,UK,TH|United Kingdom,Thailand|beauty,pharmacy|retailer|74
Superdrug|superdrug.com|EU,UK|United Kingdom|beauty,pharmacy|retailer|70
Priceline Pharmacy|priceline.com.au|AU|Australia|beauty,pharmacy|retailer|68
Chemist Warehouse|chemistwarehouse.com.au|AU|Australia|beauty,pharmacy|retailer|72
Mecca|mecca.com|AU|Australia|beauty,skincare|retailer|68
Adore Beauty|adorebeauty.com.au|AU|Australia|beauty,skincare|retailer|68
Nykaa|nykaa.com|IN|India|beauty,skincare|retailer|74
Tira Beauty|tirabeauty.com|IN|India|beauty,skincare|retailer|68
Purplle|purplle.com|IN|India|beauty,skincare|retailer|68
Konvy|konvy.com|TH|Thailand|beauty,skincare|retailer|70
Beautrium|beautrium.com|TH|Thailand|beauty,skincare|retailer|68
Notino|notino.com|EU|Europe|beauty,fragrance|retailer|70
FragranceNet|fragrancenet.com|GLOBAL,US|United States|fragrance,beauty|retailer|68
FragranceX|fragrancex.com|GLOBAL,US|United States|fragrance,beauty|retailer|68
The Ordinary|theordinary.com|GLOBAL,CA|Canada|beauty,skincare|brand|68
Glossier|glossier.com|GLOBAL,US|United States|beauty,skincare|brand|68
IKEA|ikea.com|GLOBAL,SE|Sweden|home,furniture|retailer|84
Wayfair|wayfair.com|GLOBAL,US|United States|home,furniture|retailer|78
Beyond|beyond.com|US|United States|home,general|retailer|66
Home Depot|homedepot.com|AMERICAS,US|United States|home,hardware|retailer|82
Lowe's|lowes.com|AMERICAS,US|United States|home,hardware|retailer|80
HomeGoods|homegoods.com|US|United States|home,lifestyle|retailer|66
West Elm|westelm.com|GLOBAL,US|United States|home,furniture|retailer|70
Pottery Barn|potterybarn.com|GLOBAL,US|United States|home,furniture|retailer|70
Crate & Barrel|crateandbarrel.com|GLOBAL,US|United States|home,furniture|retailer|70
CB2|cb2.com|GLOBAL,US|United States|home,furniture|retailer|68
Williams Sonoma|williams-sonoma.com|GLOBAL,US|United States|home,kitchen|retailer|70
Sur La Table|surlatable.com|US|United States|home,kitchen|retailer|66
Houzz|houzz.com|GLOBAL,US|United States|home,furniture,marketplace|marketplace|70
Article|article.com|GLOBAL,CA|Canada|home,furniture|retailer|66
Burrow|burrow.com|GLOBAL,US|United States|home,furniture|retailer|64
Castlery|castlery.com|GLOBAL,SG|Singapore|home,furniture|retailer|66
Ruggable|ruggable.com|GLOBAL,US|United States|home,rugs|retailer|66
Rugs USA|rugsusa.com|US|United States|home,rugs|retailer|64
The Citizenry|the-citizenry.com|GLOBAL,US|United States|home,lifestyle|retailer|64
World Market|worldmarket.com|US|United States|home,lifestyle|retailer|66
Muji|muji.com|GLOBAL,JP|Japan|home,lifestyle,fashion|retailer|74
Miniso|miniso.com|GLOBAL,CN|China|home,lifestyle|retailer|68
Daiso|daisoglobal.com|GLOBAL,JP|Japan|home,lifestyle|retailer|68
HAY|hay.com|GLOBAL,DK|Denmark|home,furniture|brand|64
Design Within Reach|dwr.com|US|United States|home,furniture|retailer|66
Herman Miller|hermanmiller.com|GLOBAL,US|United States|home,furniture|brand|68
Knoll|knoll.com|GLOBAL,US|United States|home,furniture|brand|64
Vitra|vitra.com|GLOBAL,CH|Switzerland|home,furniture|brand|64
Connox|connox.com|EU,DE|Germany|home,furniture|retailer|64
Amara|amara.com|GLOBAL,UK|United Kingdom|home,lifestyle|retailer|64
Nike|nike.com|GLOBAL,US|United States|sports,shoes,fashion|brand|84
Adidas|adidas.com|GLOBAL,DE|Germany|sports,shoes,fashion|brand|82
Puma|puma.com|GLOBAL,DE|Germany|sports,shoes,fashion|brand|76
Reebok|reebok.com|GLOBAL,US|United States|sports,shoes,fashion|brand|72
New Balance|newbalance.com|GLOBAL,US|United States|sports,shoes|brand|76
ASICS|asics.com|GLOBAL,JP|Japan|sports,shoes|brand|76
Under Armour|underarmour.com|GLOBAL,US|United States|sports,fashion|brand|74
Decathlon|decathlon.com|GLOBAL,FR|France|sports,outdoor|retailer|80
Sports Direct|sportsdirect.com|EU,UK|United Kingdom|sports,shoes|retailer|72
JD Sports|jdsports.com|GLOBAL,UK|United Kingdom|sports,shoes,fashion|retailer|74
Foot Locker|footlocker.com|GLOBAL,US|United States|sports,shoes|retailer|74
Champs Sports|champssports.com|US|United States|sports,shoes|retailer|68
Finish Line|finishline.com|US|United States|sports,shoes|retailer|68
Dick's Sporting Goods|dickssportinggoods.com|US|United States|sports,outdoor|retailer|74
REI|rei.com|US|United States|sports,outdoor|retailer|74
Backcountry|backcountry.com|GLOBAL,US|United States|outdoor,sports|retailer|72
Patagonia|patagonia.com|GLOBAL,US|United States|outdoor,fashion|brand|74
The North Face|thenorthface.com|GLOBAL,US|United States|outdoor,fashion|brand|74
Columbia|columbia.com|GLOBAL,US|United States|outdoor,fashion|brand|72
Arc'teryx|arcteryx.com|GLOBAL,CA|Canada|outdoor,fashion|brand|74
Salomon|salomon.com|GLOBAL,FR|France|outdoor,shoes|brand|72
Merrell|merrell.com|GLOBAL,US|United States|outdoor,shoes|brand|70
On Running|on.com|GLOBAL,CH|Switzerland|sports,shoes|brand|72
Hoka|hoka.com|GLOBAL,US|United States|sports,shoes|brand|72
Gymshark|gymshark.com|GLOBAL,UK|United Kingdom|sports,fashion|brand|70
Lululemon|lululemon.com|GLOBAL,CA|Canada|sports,fashion|brand|74
Alo Yoga|aloyoga.com|GLOBAL,US|United States|sports,fashion|brand|68
Sweaty Betty|sweatybetty.com|GLOBAL,UK|United Kingdom|sports,fashion|brand|66
Trek Bikes|trekbikes.com|GLOBAL,US|United States|sports,bikes|brand|70
Specialized|specialized.com|GLOBAL,US|United States|sports,bikes|brand|70
Barnes & Noble|barnesandnoble.com|US|United States|books|retailer|72
Waterstones|waterstones.com|EU,UK|United Kingdom|books|retailer|70
Blackwell's|blackwells.co.uk|EU,UK|United Kingdom|books|retailer|68
Bookshop.org|bookshop.org|GLOBAL,US|United States|books|marketplace|68
AbeBooks|abebooks.com|GLOBAL,CA|Canada|books,resale|marketplace|70
ThriftBooks|thriftbooks.com|US|United States|books,resale|retailer|68
Better World Books|betterworldbooks.com|GLOBAL,US|United States|books,resale|retailer|68
Alibris|alibris.com|GLOBAL,US|United States|books,resale|marketplace|66
Kobo|kobo.com|GLOBAL,CA|Canada|books,digital|retailer|66
Kinokuniya|kinokuniya.com|GLOBAL,JP|Japan|books|retailer|70
WHSmith|whsmith.co.uk|EU,UK|United Kingdom|books,general|retailer|66
The Works|theworks.co.uk|EU,UK|United Kingdom|books,hobbies|retailer|64
Wordery|wordery.com|GLOBAL,UK|United Kingdom|books|retailer|64
Indigo|indigo.ca|CA|Canada|books,general|retailer|66
Daunt Books|dauntbooks.co.uk|EU,UK|United Kingdom|books|retailer|62
Zavvi|zavvi.com|GLOBAL,UK|United Kingdom|games,hobbies,collectibles|retailer|66
LEGO Store|lego.com|GLOBAL,DK|Denmark|toys,hobbies|brand|78
Toys R Us|toysrus.com|GLOBAL,US|United States|toys|retailer|66
Smyths Toys|smythstoys.com|EU,UK|United Kingdom|toys|retailer|68
Hamleys|hamleys.com|GLOBAL,UK|United Kingdom|toys|retailer|66
Build-A-Bear|buildabear.com|GLOBAL,US|United States|toys|brand|64
HobbyLink Japan|hlj.com|GLOBAL,JP|Japan|hobbies,toys|retailer|70
AmiAmi|amiami.com|GLOBAL,JP|Japan|hobbies,toys|retailer|70
BigBadToyStore|bigbadtoystore.com|GLOBAL,US|United States|toys,collectibles|retailer|68
Entertainment Earth|entertainmentearth.com|GLOBAL,US|United States|toys,collectibles|retailer|66
Play-Asia|play-asia.com|GLOBAL,HK|Hong Kong|games,hobbies|retailer|68
Steam Store|store.steampowered.com|GLOBAL,US|United States|games,digital|marketplace|76
Epic Games Store|store.epicgames.com|GLOBAL,US|United States|games,digital|marketplace|74
GOG|gog.com|GLOBAL,PL|Poland|games,digital|marketplace|70
Nintendo eShop|nintendo.com|GLOBAL,JP|Japan|games,digital|brand|72
Costco|costco.com|AMERICAS,US|United States|grocery,general|retailer|76
Sam's Club|samsclub.com|US|United States|grocery,general|retailer|74
Carrefour|carrefour.com|GLOBAL,FR|France|grocery,general|retailer|76
Tesco|tesco.com|EU,UK|United Kingdom|grocery,general|retailer|74
Sainsbury's|sainsburys.co.uk|EU,UK|United Kingdom|grocery,general|retailer|72
Asda|asda.com|EU,UK|United Kingdom|grocery,general|retailer|72
Morrisons|morrisons.com|EU,UK|United Kingdom|grocery,general|retailer|70
Ocado|ocado.com|EU,UK|United Kingdom|grocery|retailer|70
Waitrose|waitrose.com|EU,UK|United Kingdom|grocery|retailer|70
Aldi|aldi.com|GLOBAL,DE|Germany|grocery,general|retailer|70
Lidl|lidl.com|GLOBAL,DE|Germany|grocery,general|retailer|70
Coles|coles.com.au|AU|Australia|grocery,general|retailer|70
Woolworths Australia|woolworths.com.au|AU|Australia|grocery,general|retailer|70
BigBasket|bigbasket.com|IN|India|grocery|retailer|72
Blinkit|blinkit.com|IN|India|grocery,quick-commerce|retailer|70
Big C Online|bigc.co.th|TH|Thailand|grocery,general|retailer|72
Lotus's Shop Online|lotuss.com|TH|Thailand|grocery,general|retailer|72
Tops Online|tops.co.th|TH|Thailand|grocery,general|retailer|70
Central Online|central.co.th|TH|Thailand|department-store,general|retailer|74
Robinson Online|robinson.co.th|TH|Thailand|department-store,general|retailer|70
Macy's|macys.com|US|United States|department-store,fashion|retailer|72
Kohl's|kohls.com|US|United States|department-store,fashion|retailer|70
JCPenney|jcpenney.com|US|United States|department-store,fashion|retailer|68
Marks & Spencer|marksandspencer.com|EU,UK|United Kingdom|department-store,fashion,grocery|retailer|72
Debenhams|debenhams.com|EU,UK|United Kingdom|department-store,fashion|retailer|66
El Corte Ingles|elcorteingles.es|EU,ES|Spain|department-store,general|retailer|72
Galeries Lafayette|galerieslafayette.com|EU,FR|France|department-store,luxury|retailer|70
Printemps|printemps.com|EU,FR|France|department-store,luxury|retailer|68
La Redoute|laredoute.com|EU,FR|France|department-store,fashion,home|retailer|68
Otto|otto.de|EU,DE|Germany|department-store,general|retailer|74
Tokopedia|tokopedia.com|SEA,ID|Indonesia|marketplace,general|marketplace|84
Bukalapak|bukalapak.com|SEA,ID|Indonesia|marketplace,general|marketplace|78
Blibli|blibli.com|SEA,ID|Indonesia|marketplace,general|marketplace|78
Qoo10|qoo10.sg|SEA,SG|Singapore|marketplace,general|marketplace|76
Gmarket|gmarket.co.kr|KR|South Korea|marketplace,general|marketplace|78
11st|11st.co.kr|KR|South Korea|marketplace,general|marketplace|76
Naver Shopping|shopping.naver.com|KR|South Korea|marketplace,general|marketplace|82
LotteON|lotteon.com|KR|South Korea|marketplace,general|marketplace|76
SSG.com|ssg.com|KR|South Korea|marketplace,grocery,general|marketplace|76
Yodobashi|yodobashi.com|JP|Japan|electronics,general|retailer|78
Bic Camera|biccamera.com|JP|Japan|electronics,general|retailer|76
ZOZOTOWN|zozo.jp|JP|Japan|fashion,marketplace|marketplace|76
Mercari|mercari.com|GLOBAL,JP,US|Japan,United States|marketplace,resale|marketplace|74
Kogan|kogan.com|AU|Australia|marketplace,general,electronics|marketplace|72
The Iconic|theiconic.com.au|AU|Australia|fashion|retailer|72
Catch|catch.com.au|AU|Australia|marketplace,general|marketplace|72
Trade Me|trademe.co.nz|NZ|New Zealand|marketplace,general|marketplace|72
GrabMart|grab.com|SEA,SG,TH,MY,ID,PH,VN|Singapore,Thailand,Malaysia,Indonesia,Philippines,Vietnam|grocery,quick-commerce|marketplace|70
RedMart|redmart.lazada.sg|SEA,SG|Singapore|grocery|retailer|70
Daraz|daraz.com|SEA,BD,PK,NP,LK|Bangladesh,Pakistan,Nepal,Sri Lanka|marketplace,general|marketplace|80
Chaldal|chaldal.com|BD|Bangladesh|grocery|retailer|70
Pickaboo|pickaboo.com|BD|Bangladesh|electronics,general|retailer|68
Amazon UAE|amazon.ae|MEA,AE|United Arab Emirates|marketplace,general|marketplace|82
Jarir Bookstore|jarir.com|MEA,SA|Saudi Arabia|books,electronics,general|retailer|74
Extra Stores|extra.com|MEA,SA|Saudi Arabia|electronics,general|retailer|74
Namshi|namshi.com|MEA,AE,SA|United Arab Emirates,Saudi Arabia|fashion|retailer|72
Ounass|ounass.ae|MEA,AE|United Arab Emirates|luxury,fashion|retailer|70
Konga|konga.com|MEA,NG|Nigeria|marketplace,general|marketplace|70
Kilimall|kilimall.co.ke|MEA,KE|Kenya|marketplace,general|marketplace|70
Bob Shop|bobshop.co.za|MEA,ZA|South Africa|marketplace,general|marketplace|70
""".strip()

MYANMAR_LOCAL_ROWS = """
Shop.com.mm|shop.com.mm|MM|Myanmar|marketplace,general|marketplace|96
City Mall Online|citymall.com.mm|MM|Myanmar|grocery,general,department-store|retailer|94
rgo47|rgo47.com|MM|Myanmar|fashion,marketplace,general|marketplace|90
OneKyat Myanmar|onekyat.com|MM|Myanmar|classified,marketplace,resale|classified|86
Myanmar Plaza|myanmarplaza.com.mm|MM|Myanmar|shopping-mall,retail|discovery|72
City Mall Centers Myanmar|citymallcentersmm.com|MM|Myanmar|shopping-mall,retail|discovery|70
Gamone Pwint|gmp-myanmar.com|MM|Myanmar|department-store,shopping-mall|discovery|68
Marketplace by City Mart|citymart.com.mm|MM|Myanmar|grocery,general|discovery|68
Myanmar business shopping discovery|mmbusinessguide.com|MM|Myanmar|local-directory,shopping|discovery|60
Facebook Myanmar shop discovery|facebook.com|MM|Myanmar|social-commerce,discovery|discovery|50
""".strip()

SEARCH_OVERRIDES = {
    "amazon.com": "https://www.amazon.com/s?k={query}",
    "amazon.co.jp": "https://www.amazon.co.jp/s?k={query}",
    "amazon.ae": "https://www.amazon.ae/s?k={query}",
    "ebay.com": "https://www.ebay.com/sch/i.html?_nkw={query}",
    "aliexpress.com": "https://www.aliexpress.com/wholesale?SearchText={query}",
    "alibaba.com": "https://www.alibaba.com/trade/search?SearchText={query}",
    "etsy.com": "https://www.etsy.com/search?q={query}",
    "rakuten.co.jp": "https://search.rakuten.co.jp/search/mall/{query}/",
    "shopee.com": "https://shopee.com/search?keyword={query}",
    "shopee.co.th": "https://shopee.co.th/search?keyword={query}",
    "shopee.sg": "https://shopee.sg/search?keyword={query}",
    "lazada.com": "https://www.lazada.com/catalog/?q={query}",
    "lazada.sg": "https://www.lazada.sg/catalog/?q={query}",
    "jd.com": "https://search.jd.com/Search?keyword={query}",
    "tmall.com": "https://list.tmall.com/search_product.htm?q={query}",
    "taobao.com": "https://s.taobao.com/search?q={query}",
    "pinduoduo.com": "https://mobile.yangkeduo.com/search_result.html?search_key={query}",
    "coupang.com": "https://www.coupang.com/np/search?q={query}",
    "flipkart.com": "https://www.flipkart.com/search?q={query}",
    "noon.com": "https://www.noon.com/search?q={query}",
    "hepsiburada.com": "https://www.hepsiburada.com/ara?q={query}",
    "trendyol.com": "https://www.trendyol.com/sr?q={query}",
    "ozon.ru": "https://www.ozon.ru/search/?text={query}",
    "wildberries.ru": "https://www.wildberries.ru/catalog/0/search.aspx?search={query}",
    "allegro.pl": "https://allegro.pl/listing?string={query}",
    "bol.com": "https://www.bol.com/nl/nl/s/?searchtext={query}",
    "cdiscount.com": "https://www.cdiscount.com/search/10/{query}.html",
    "takealot.com": "https://www.takealot.com/all?search={query}",
    "shop.com.mm": "https://www.shop.com.mm/catalog/?q={query}",
    "citymall.com.mm": "https://www.citymall.com.mm/citymall/en/search/?text={query}",
    "rgo47.com": "https://www.rgo47.com/search?q={query}",
    "onekyat.com": "https://www.onekyat.com/en/search?keyword={query}",
    "bestbuy.com": "https://www.bestbuy.com/site/searchpage.jsp?st={query}",
    "bhphotovideo.com": "https://www.bhphotovideo.com/c/search?q={query}",
    "newegg.com": "https://www.newegg.com/p/pl?d={query}",
    "walmart.com": "https://www.walmart.com/search?q={query}",
    "homedepot.com": "https://www.homedepot.com/s/{query}",
    "lowes.com": "https://www.lowes.com/search?searchTerm={query}",
    "ikea.com": "https://www.ikea.com/us/en/search/?q={query}",
    "wayfair.com": "https://www.wayfair.com/keyword.php?keyword={query}",
    "nike.com": "https://www.nike.com/w?q={query}",
    "adidas.com": "https://www.adidas.com/us/search?q={query}",
    "decathlon.com": "https://www.decathlon.com/search?query={query}",
    "zalando.com": "https://www.zalando.com/catalog/?q={query}",
    "stockx.com": "https://stockx.com/search?s={query}",
    "goat.com": "https://www.goat.com/search?query={query}",
    "sephora.com": "https://www.sephora.com/search?keyword={query}",
    "ulta.com": "https://www.ulta.com/search?search={query}",
    "iherb.com": "https://www.iherb.com/search?kw={query}",
    "bookshop.org": "https://bookshop.org/search?keywords={query}",
    "barnesandnoble.com": "https://www.barnesandnoble.com/s/{query}",
    "lego.com": "https://www.lego.com/search?q={query}",
    "tokopedia.com": "https://www.tokopedia.com/search?st=product&q={query}",
    "bukalapak.com": "https://www.bukalapak.com/products?search%5Bkeywords%5D={query}",
    "blibli.com": "https://www.blibli.com/cari/{query}",
    "gmarket.co.kr": "https://browse.gmarket.co.kr/search?keyword={query}",
    "shopping.naver.com": "https://search.shopping.naver.com/search/all?query={query}",
    "yodobashi.com": "https://www.yodobashi.com/?word={query}",
    "biccamera.com": "https://www.biccamera.com/bc/category/?q={query}",
    "mercari.com": "https://www.mercari.com/search/?keyword={query}",
    "daraz.com": "https://www.daraz.com/catalog/?q={query}",
}


def normalize_domain(url_or_domain: str) -> str:
    """Return a lowercase domain without www."""
    if not url_or_domain:
        return ""
    value = str(url_or_domain).strip()
    if "://" in value:
        value = urlparse(value).netloc
    value = value.lower()
    if value.startswith("www."):
        value = value[4:]
    return value


@lru_cache(maxsize=1)
def marketplace_catalog() -> tuple:
    """Return the parsed catalog with supplemental Myanmar local sources."""
    profiles = []
    for row in [*CATALOG_ROWS.splitlines(), *MYANMAR_LOCAL_ROWS.splitlines()]:
        parts = [part.strip() for part in row.split("|")]
        if len(parts) != 7:
            continue
        name, domain, regions, countries, categories, tier, priority = parts
        domain = normalize_domain(domain)
        profile = {
            "name": name,
            "domain": domain,
            "regions": [item.strip().upper() for item in regions.split(",") if item.strip()],
            "countries": [item.strip() for item in countries.split(",") if item.strip()],
            "categories": [item.strip() for item in categories.split(",") if item.strip()],
            "tier": tier,
            "priority": int(priority),
            "search_url": SEARCH_OVERRIDES.get(domain),
        }
        profiles.append(profile)
    return tuple(_dedupe_profiles(profiles))


def _dedupe_profiles(profiles: list) -> list:
    by_domain = {}
    for profile in profiles:
        existing = by_domain.get(profile["domain"])
        if not existing or profile["priority"] > existing["priority"]:
            by_domain[profile["domain"]] = profile
    return sorted(by_domain.values(), key=lambda item: (-item["priority"], item["name"]))


MARKETPLACE_PROFILES = list(marketplace_catalog())
KNOWN_ECOMMERCE_DOMAINS = {profile["domain"] for profile in MARKETPLACE_PROFILES}
DOMAIN_PRIORITY = {profile["domain"]: profile["priority"] for profile in MARKETPLACE_PROFILES}
DOMAIN_TIER = {profile["domain"]: profile["tier"] for profile in MARKETPLACE_PROFILES}


def get_region(region_code: str = "GLOBAL", custom_country: str = "", custom_currency: str = "") -> dict:
    """Resolve a region preset plus optional custom country/currency hints."""
    code = (region_code or "GLOBAL").upper()
    region = dict(REGION_PRESETS.get(code, REGION_PRESETS["GLOBAL"]))
    region["code"] = code
    region["custom_country"] = (custom_country or "").strip()
    region["custom_currency"] = (custom_currency or "").strip().upper()

    if code == "CUSTOM" and region["custom_country"]:
        region["label"] = region["custom_country"]
        region["countries"] = [region["custom_country"]]
    elif region["custom_country"]:
        region["countries"] = [region["custom_country"]] + [
            country for country in region.get("countries", [])
            if country.lower() != region["custom_country"].lower()
        ]
        region["label"] = region["custom_country"]

    if region["custom_currency"]:
        region["currencies"] = [region["custom_currency"]] + [
            currency for currency in region.get("currencies", [])
            if currency.upper() != region["custom_currency"]
        ]
    return region

def source_tokens(text: str) -> set:
    """Tokenizer tuned for model numbers, cable sizes, colors, and lengths."""
    if not text:
        return set()
    lowered = text.lower()
    tokens = set()
    for token in re.findall(r"[a-zA-Z0-9]+(?:[._/-][a-zA-Z0-9]+)*|[a-zA-Z0-9]+", lowered):
        token = token.strip("._/-")
        if len(token) >= 2:
            tokens.add(token)
        for part in re.split(r"[._/-]+", token):
            if len(part) >= 2:
                tokens.add(part)
    for size in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:sq\.?\s*mm|mm2|mm²)", lowered):
        value = size.replace(",", ".")
        tokens.add(f"{value}mm2")
        tokens.add(f"{value}sqmm")
    for length in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:meters?|metres?|meter|metre|m)\b", lowered):
        value = length.replace(",", ".")
        tokens.add(f"{value}m")
        tokens.add(f"{value}meter")
    for core, size in re.findall(r"(\d+)\s*c?\s*x\s*(\d+(?:[.,]\d+)?)", lowered):
        value = size.replace(",", ".")
        tokens.add(f"{core}x{value}")
        tokens.add(f"{core}cx{value}")
    for value in re.findall(r"\biec\s*0*([0-9]{1,3})\b", lowered):
        tokens.add(f"iec{value.zfill(2)}")
    return tokens


def build_marketplace_sources(
    query: str,
    limit: int = 120,
    region_code: str = "GLOBAL",
    custom_country: str = "",
    custom_currency: str = "",
) -> list:
    """Build strict region-aware catalog sources for the user's product query."""
    encoded = quote_plus(query.strip())
    region = get_region(region_code, custom_country, custom_currency)
    profiles = [
        profile for profile in MARKETPLACE_PROFILES
        if _profile_matches_region(profile, region)
    ]

    profiles.sort(key=lambda profile: (
        _region_sort_bucket(profile, region),
        -profile["priority"],
        profile["name"].lower(),
    ))

    sources = []
    for profile in profiles[:limit]:
        search_url = _profile_search_url(profile, encoded)
        match = _region_match(profile, region)
        sources.append({
            "url": search_url,
            "title": f"{profile['name']} catalog search",
            "snippet": f"Search {profile['name']} for this exact product query.",
            "domain": profile["domain"],
            "is_ecommerce": True,
            "source": "Catalog",
            "source_type": "marketplace_search",
            "source_tier": profile["tier"],
            "region": region.get("code", "GLOBAL") if match == "local" else ",".join(profile["regions"]),
            "country": profile["countries"][0] if profile["countries"] else "",
            "countries": profile["countries"],
            "categories": profile["categories"],
            "catalog_source": True,
            "region_match": match,
            "local_confidence": _local_confidence(profile, region),
            "discovery_mode": "direct_search",
            "relevance_score": round(profile["priority"] / 100, 3),
            "target_reason": _target_reason(match),
            "scrape_ready": profile["tier"] != "discovery",
        })

    sources.extend(build_regional_discovery_sources(query, region, limit=max(8, min(24, limit // 4))))
    return _dedupe_sources(sources)


def build_regional_queries(
    query: str,
    region_code: str = "GLOBAL",
    custom_country: str = "",
    custom_currency: str = "",
) -> list:
    """Build strict country/currency-aware discovery queries."""
    region = get_region(region_code, custom_country, custom_currency)
    base = query.strip()
    variants = []

    if region.get("code") == "GLOBAL":
        variants.extend([base, f'"{base}"', f'"{base}" price', f"{base} buy online"])
    else:
        countries = region.get("countries", [])
        currencies = region.get("currencies", [])
        label = countries[0] if countries else region.get("label", "")
        variants.extend([
            f'"{base}" {label}',
            f"{base} buy online {label}",
            f"{base} shopping {label}",
        ])
        for currency in currencies[:3]:
            variants.append(f'"{base}" price {currency}')
        for country in countries[:4]:
            variants.append(f'"{base}" {country} online store')
        for tld in region.get("cc_tlds", [])[:4]:
            variants.append(f'"{base}" site:{tld}')

    seen = []
    for variant in variants:
        if variant and variant not in seen:
            seen.append(variant)
    return seen[:10]


def build_regional_discovery_sources(query: str, region: dict, limit: int = 12) -> list:
    """Create discovery-only search URLs for local stores and non-famous catalogs."""
    sources = []
    variants = build_regional_queries(
        query,
        region.get("code", "GLOBAL"),
        region.get("custom_country", ""),
        region.get("custom_currency", ""),
    )

    if region.get("code") == "MM":
        mm_domains = [
            "shop.com.mm", "citymall.com.mm", "rgo47.com", "onekyat.com",
            "citymart.com.mm", "myanmarplaza.com.mm", "gmp-myanmar.com",
        ]
        for domain in mm_domains:
            variants.append(f'"{query}" site:{domain}')

    for variant in variants[:limit]:
        encoded = quote_plus(variant)
        sources.append({
            "url": f"https://duckduckgo.com/html/?q={encoded}",
            "title": f"{region.get('label', 'Global')} discovery: {variant}",
            "snippet": "Regional discovery query for local stores, catalogs, and product pages.",
            "domain": "duckduckgo.com",
            "is_ecommerce": False,
            "source": "Regional Discovery",
            "source_type": "regional_search",
            "source_tier": "discovery",
            "region": region.get("code", "GLOBAL"),
            "country": (region.get("countries") or [""])[0],
            "countries": region.get("countries", []),
            "categories": ["discovery"],
            "catalog_source": False,
            "region_match": "local" if region.get("code") != "GLOBAL" else "global",
            "local_confidence": 0.80 if region.get("code") != "GLOBAL" else 0.35,
            "currency_hint": ", ".join(region.get("currencies", [])[:3]),
            "relevance_score": 0.64,
            "target_reason": "Country/currency/TLD search expansion",
            "discovery_mode": "search_discovery",
            "scrape_ready": False,
        })
    return sources


def rank_sources(
    query: str,
    results: list,
    max_results: int,
    region_code: str = "GLOBAL",
    custom_country: str = "",
    custom_currency: str = "",
) -> list:
    """Deduplicate and rank candidates using exact product tokens and region fit."""
    query_tokens = source_tokens(query)
    region = get_region(region_code, custom_country, custom_currency)
    ranked = []
    seen_urls = set()
    domain_counts = {}

    for result in results:
        url = result.get("url", "")
        if not url:
            continue
        key = url.rstrip("/").lower()
        if key in seen_urls:
            continue
        seen_urls.add(key)

        domain = normalize_domain(result.get("domain") or url)
        profile = _profile_for_domain(domain)
        if profile:
            result = _merge_profile_metadata(result, profile, region)
        elif region.get("code") != "GLOBAL" and not _organic_result_matches_region(result, domain, region):
            continue

        if region.get("code") != "GLOBAL" and result.get("region_match") == "mismatch":
            continue

        title = result.get("title", "")
        snippet = result.get("snippet", "")
        haystack_tokens = source_tokens(f"{title} {snippet} {url}")
        overlap = len(query_tokens & haystack_tokens)
        coverage = overlap / len(query_tokens) if query_tokens else 0
        domain_score = DOMAIN_PRIORITY.get(domain, 52) / 100
        ecom_score = 0.16 if result.get("is_ecommerce") else 0
        direct_score = 0.20 if result.get("source_type") == "marketplace_search" else 0
        local_score = float(result.get("local_confidence", 0) or 0)
        discovery_penalty = -0.10 if result.get("scrape_ready") is False else 0
        relevance = max(0.0, min(1.0, (
            coverage * 0.46
            + domain_score * 0.20
            + local_score * 0.24
            + ecom_score
            + direct_score
            + discovery_penalty
        )))

        enriched = dict(result)
        enriched["domain"] = domain
        enriched["source_tier"] = result.get("source_tier") or DOMAIN_TIER.get(domain, "web")
        enriched["relevance_score"] = round(relevance, 3)
        enriched["model_token_overlap"] = overlap
        enriched["model_token_coverage"] = round(coverage, 3)
        enriched["target_reason"] = result.get("target_reason") or (
            "Known commerce source" if result.get("is_ecommerce") else "Search result match"
        )
        ranked.append(enriched)

    ranked.sort(
        key=lambda item: (
            _region_rank_value(item.get("region_match", "mismatch")),
            item.get("scrape_ready") is False,
            item.get("source_type") != "marketplace_search",
            -item.get("model_token_coverage", 0),
            -item.get("relevance_score", 0),
            not item.get("is_ecommerce", False),
            item.get("domain", ""),
        )
    )

    final = []
    per_domain_limit = 1 if region.get("code") != "GLOBAL" else 2
    for item in ranked:
        domain = item.get("domain", "")
        if domain_counts.get(domain, 0) >= per_domain_limit:
            continue
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
        final.append(item)
        if len(final) >= max_results:
            break
    return final


def catalog_stats() -> dict:
    """Small diagnostics helper for tests and capability reporting."""
    profiles = MARKETPLACE_PROFILES
    return {
        "count": len(profiles),
        "domains": len({profile["domain"] for profile in profiles}),
        "regions": sorted({region for profile in profiles for region in profile["regions"]}),
    }


def _profile_matches_region(profile: dict, region: dict) -> bool:
    code = region.get("code", "GLOBAL")
    if code == "GLOBAL":
        return True
    if code == "CUSTOM":
        wanted = {country.lower() for country in region.get("countries", [])}
        return bool(wanted & {country.lower() for country in profile.get("countries", [])})
    if code in profile.get("regions", []):
        return True
    if code in GROUP_REGION_CODES:
        return bool(set(profile.get("regions", [])) & GROUP_REGION_CODES[code])
    region_countries = {country.lower() for country in region.get("countries", [])}
    profile_countries = {country.lower() for country in profile.get("countries", [])}
    return bool(region_countries & profile_countries)


def _profile_for_domain(domain: str):
    normalized = normalize_domain(domain)
    for profile in MARKETPLACE_PROFILES:
        if normalized == profile["domain"] or normalized.endswith("." + profile["domain"]):
            return profile
    return None


def _merge_profile_metadata(result: dict, profile: dict, region: dict) -> dict:
    merged = dict(result)
    match = _region_match(profile, region)
    merged.setdefault("country", profile["countries"][0] if profile["countries"] else "")
    merged.setdefault("countries", profile["countries"])
    merged.setdefault("categories", profile["categories"])
    merged.setdefault("catalog_source", True)
    merged.setdefault("source_tier", profile["tier"])
    merged.setdefault("region_match", match)
    merged.setdefault("local_confidence", _local_confidence(profile, region))
    merged.setdefault("discovery_mode", "organic_catalog_match")
    return merged


def _organic_result_matches_region(result: dict, domain: str, region: dict) -> bool:
    text = f"{result.get('title', '')} {result.get('snippet', '')} {result.get('url', '')}".lower()
    if any(country.lower() in text for country in region.get("countries", [])):
        result["region_match"] = "local"
        result["local_confidence"] = 0.72
        return True
    if any(domain.endswith(tld.lstrip(".")) for tld in region.get("cc_tlds", [])):
        result["region_match"] = "local"
        result["local_confidence"] = 0.78
        return True
    return False


def _profile_search_url(profile: dict, encoded_query: str) -> str:
    template = profile.get("search_url") or _default_search_template(profile["domain"])
    return template.format(query=encoded_query)


def _default_search_template(domain: str) -> str:
    host = domain if domain.startswith(("www.", "store.")) else f"www.{domain}"
    return f"https://{host}/search?q={{query}}"


def _region_match(profile: dict, region: dict) -> str:
    code = region.get("code", "GLOBAL")
    if code == "GLOBAL":
        return "global"
    if code in profile.get("regions", []):
        return "local"
    region_countries = {country.lower() for country in region.get("countries", [])}
    profile_countries = {country.lower() for country in profile.get("countries", [])}
    if region_countries & profile_countries:
        return "local"
    if code in GROUP_REGION_CODES and set(profile.get("regions", [])) & GROUP_REGION_CODES[code]:
        return "regional"
    return "mismatch"


def _local_confidence(profile: dict, region: dict) -> float:
    match = _region_match(profile, region)
    if match == "local":
        return min(1.0, 0.70 + (profile["priority"] / 400))
    if match == "regional":
        return 0.56
    if match == "global":
        return 0.38
    return 0.0


def _region_sort_bucket(profile: dict, region: dict) -> int:
    match = _region_match(profile, region)
    return {"local": 0, "regional": 1, "global": 2, "mismatch": 9}.get(match, 9)


def _region_rank_value(match: str) -> int:
    return {"local": 0, "regional": 1, "global": 2, "mismatch": 8}.get(match, 8)


def _target_reason(match: str) -> str:
    if match == "local":
        return "Strict country/local catalog match"
    if match == "regional":
        return "Regional catalog match"
    if match == "global":
        return "Worldwide catalog source"
    return "Catalog source"


def _dedupe_sources(sources: list) -> list:
    seen = set()
    deduped = []
    for source in sources:
        key = source.get("url", "").rstrip("/").lower()
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(source)
    return deduped
