"""Curated, verified stock photos (Unsplash, free to use under the Unsplash License).

Every id below was checked to load and was labelled by looking at the photo, so a
"cold brew" card never gets a burger picture. Generated sites hotlink
images.unsplash.com with size parameters; if a photo ever fails to load, the
generated page swaps in a gradient placeholder (see the onerror handler that the
validator adds).
"""

import re
from typing import Dict, List, Optional

BASE = "https://images.unsplash.com/photo-{id}?auto=format&fit=crop&w={w}&q=80"

# (photo id, short description, tags)
PHOTOS: List[tuple] = [
    # bakery & desserts
    ("1486427944299-d1955d23e34d", "row of mint frosted cupcakes", "bakery dessert cupcake sweet"),
    ("1509440159596-0249088772ff", "rustic sourdough bread loaves", "bakery bread loaf"),
    ("1517433670267-08bbd4be890f", "bakery counter full of breads and pastries", "bakery shop interior counter"),
    ("1555507036-ab1f4038808a", "croissants", "bakery croissant pastry breakfast"),
    ("1558961363-fa8fdf82db35", "chocolate chip cookies", "bakery cookie dessert sweet"),
    ("1578985545062-69928b1d9587", "chocolate drip cake", "bakery cake dessert chocolate"),
    ("1612203985729-70726954388c", "chocolate cupcakes with cream", "bakery cupcake dessert"),
    ("1565958011703-44f9829ba187", "raspberry cream cake slice", "dessert cake bakery sweet"),
    ("1567620905732-2d1ec7ab7445", "pancake stack with syrup", "breakfast pancake dessert brunch"),
    # coffee
    ("1442512595331-e89e73853f31", "pour-over coffee brewing station", "coffee pourover brew barista"),
    ("1447933601403-0c6688de566e", "roasted coffee beans", "coffee beans roast"),
    ("1453614512568-c4024d13c247", "coffee shop counter with hanging lights", "coffee cafe interior counter"),
    ("1461023058943-07fcbe16d735", "iced coffee in a glass", "coffee coldbrew iced drink"),
    ("1495474472287-4d71bcdd2085", "friends holding latte art cups", "coffee latte cappuccino people"),
    ("1497935586351-b67a49e012bf", "espresso tools and latte on wooden board", "coffee espresso barista"),
    ("1501339847302-ac426a4a7cbb", "cafe sign and moody interior", "coffee cafe interior"),
    ("1509042239860-f550ce710b93", "latte art cups with plants", "coffee latte cappuccino"),
    ("1511920170033-f8396924c348", "espresso portafilter and beans", "coffee espresso beans"),
    ("1514432324607-a09d9b4aefdd", "black coffee cup from above", "coffee americano espresso"),
    ("1517701604599-bb29b565090c", "iced latte on wooden table", "coffee coldbrew iced latte"),
    ("1521017432531-fbd92d768814", "spacious industrial cafe interior", "coffee cafe interior restaurant"),
    ("1554118811-1e0d58224f24", "bright cafe with plants and seating", "coffee cafe interior"),
    ("1559925393-8be0ec4767c8", "street cafe terrace", "coffee cafe restaurant outdoor"),
    # food & restaurants
    ("1414235077428-338989a2e8c0", "fine dining plated dish", "restaurant food finedining dinner"),
    ("1473093295043-cdd812d0e601", "pasta salad with tomatoes", "food pasta italian salad"),
    ("1476224203421-9ac39bcb3327", "grilled chicken platter", "food grill chicken platter"),
    ("1482049016688-2d3e1b311543", "avocado toast with eggs", "food breakfast brunch healthy"),
    ("1504674900247-0877df9cc836", "table of colourful dishes", "food restaurant dishes"),
    ("1512621776951-a57141f2eefd", "vegetable buddha bowl", "food healthy salad vegan bowl"),
    ("1513104890138-7c749659a591", "pepperoni pizza", "food pizza italian"),
    ("1517248135467-4c7edcad34c4", "modern restaurant interior", "restaurant interior dining"),
    ("1529042410759-befb1204b468", "meatballs with greens", "food meat dinner"),
    ("1540189549336-e6e99c3679fe", "fresh salad bowl", "food salad healthy vegan"),
    ("1546069901-ba9599a7e63c", "salmon poke bowl", "food healthy bowl seafood"),
    ("1550547660-d9450f859349", "two burgers with drinks", "food burger fastfood"),
    ("1551782450-a2132b4ba21d", "burger and fries", "food burger fries fastfood"),
    ("1555396273-367ea4eb4db5", "busy restaurant interior", "restaurant interior dining"),
    ("1563379091339-03b21ab4a4f8", "vegetable biryani", "food indian biryani rice"),
    ("1565299624946-b28f40a0ae38", "loaded pizza on board", "food pizza italian"),
    ("1568901346375-23c9450c58cd", "classic cheeseburger", "food burger fastfood"),
    ("1585937421612-70a008356fbe", "indian curry bowls", "food indian curry"),
    ("1601050690597-df0568f70950", "samosas with chutney", "food indian snack samosa"),
    # fashion & products
    ("1434389677669-e08b4cac3105", "knit top on hanger", "fashion clothing women top"),
    ("1441986300917-64674bd600d8", "clothing boutique interior", "fashion store shop interior"),
    ("1483985988355-763728e1935b", "woman with shopping bags", "fashion shopping store people"),
    ("1490481651871-ab68de25d43d", "clothes rack neutral tones", "fashion clothing rack"),
    ("1491553895911-0055eca6402d", "black running shoe", "shoes sneakers footwear sports"),
    ("1503341504253-dff4815485f1", "graphic t-shirt", "fashion clothing tshirt men"),
    ("1515886657613-9f3515b0c78f", "yellow streetwear outfit", "fashion clothing streetwear"),
    ("1556905055-8f358a7a47b2", "folded casual outfit flat lay", "fashion clothing casual"),
    ("1560343090-f0409e92791a", "teal suede shoe", "shoes footwear fashion"),
    ("1542291026-7eec264c27ff", "red running sneaker", "shoes sneakers footwear sports"),
    ("1549298916-b41d501d3772", "tan leather sneaker", "shoes sneakers footwear"),
    ("1618354691373-d851c5c3a990", "black t-shirt on hanger", "fashion clothing tshirt"),
    ("1553062407-98eeb64c6a62", "navy backpack", "bags backpack accessories travel"),
    ("1572635196237-14b3f281503f", "black sunglasses", "accessories sunglasses fashion"),
    # apparel & accessories (each checked by eye, 2026-12-15)
    ("1521572163474-6864f9cf17ab", "plain white t-shirt on a man", "fashion clothing tshirt tee basic men"),
    ("1576566588028-4147f3842f27", "beige graphic print tee", "fashion clothing tshirt tee graphic oversized print"),
    ("1583743814966-8936f5b7be1a", "black t-shirt on a hanger", "fashion clothing tshirt tee oversized streetwear"),
    ("1618517351616-38fb9c5210c6", "man in a black tee and sunglasses", "fashion clothing tshirt tee men streetwear"),
    ("1622445275463-afa2ab738c34", "man in a white tee and cap", "fashion clothing tshirt tee men"),
    ("1503342217505-b0a15ec3261c", "woman in a black graphic tee", "fashion clothing tshirt tee graphic women streetwear"),
    ("1556821840-3a63f95609a7", "grey hoodie seen from behind", "fashion clothing hoodie sweatshirt fleece streetwear"),
    ("1609873814058-a8928924184a", "yellow graphic hoodie", "fashion clothing hoodie sweatshirt fleece graphic streetwear"),
    ("1620799140408-edc6dcb6d633", "white sweatshirt flat lay", "fashion clothing sweatshirt hoodie fleece crewneck"),
    ("1578587018452-892bacefd3f2", "orange sweatshirt with jeans", "fashion clothing sweatshirt sweater women"),
    ("1591047139829-d91aecb6caea", "rust bomber jacket on a hanger", "fashion clothing jacket bomber outerwear zip"),
    ("1611312449408-fcece27cdbb7", "denim jacket on a hanger", "fashion clothing jacket denim outerwear"),
    ("1542272604-787c3835535d", "stack of folded jeans", "fashion clothing jeans denim pants trousers"),
    ("1624378439575-d8705ad7ae80", "dark work pants", "fashion clothing pants trousers cargo jeans utility"),
    ("1594633312681-425c7b97ccd1", "pink cargo joggers", "fashion clothing pants joggers cargo trousers track"),
    ("1617137968427-85924c800a22", "man in a navy suit", "fashion clothing suit menswear formal blazer"),
    ("1572804013309-59a88b7e92f1", "red patterned dress", "fashion clothing dress women"),
    ("1595777457583-95e059d581b8", "flowing red gown", "fashion clothing dress gown women"),
    ("1588850561407-ed78c282e89b", "white baseball cap", "accessories cap hat baseball"),
    ("1576871337632-b9aef4c17ab9", "knit beanies", "accessories beanie hat winter knit"),
    ("1599643478518-a784e5dc4c8f", "layered gold chain necklaces", "accessories jewelry necklace chain pendant"),
    ("1515562141207-7a88fb7ce338", "pearl necklace in a box", "accessories jewelry necklace pearl"),
    ("1611591437281-460bfbe1220a", "rose gold bracelet", "accessories jewelry bracelet"),
    ("1548036328-c9fa89d128fa", "black quilted chain bag", "accessories bags handbag crossbody purse"),
    ("1590874103328-eac38a683ce7", "orange woven handbag", "accessories bags handbag tote purse"),
    ("1523170335258-f5ed11844a49", "steel diver watch", "accessories watch wristwatch men"),
    ("1524592094714-0f0654e20314", "minimal leather watch in hand", "accessories watch wristwatch"),
    ("1595950653106-6c9ebd614d3a", "pastel sneakers", "shoes sneakers footwear"),
    # jewellery (checked by eye)
    ("1605100804763-247f67b3557e", "diamond solitaire ring", "jewelry ring rings diamond solitaire engagement"),
    ("1603561591411-07134e71a2a9", "pink gemstone ring", "jewelry ring rings gemstone cocktail"),
    ("1543294001-f7cd5d7fb516", "stacked gold diamond rings", "jewelry ring rings stack band gold"),
    ("1596944924616-7b38e7cfac36", "hands wearing rings and a bracelet", "jewelry ring rings bracelet model"),
    ("1535632066927-ab7c9ab60908", "sapphire and diamond drop earrings", "jewelry earrings drop diamond sapphire"),
    ("1629224316810-9d8805b95e76", "rose gold drop earrings", "jewelry earrings drop dangle"),
    ("1630019852942-f89202989a59", "blue heart dangle earrings", "jewelry earrings dangle heart"),
    ("1584302179602-e4c3d3fd629d", "gold hoop earrings on a gift box", "jewelry earrings hoops huggie gift"),
    ("1617038220319-276d3cfab638", "gold hoops on a shell", "jewelry earrings hoops huggie"),
    ("1588444837495-c6cfeb53f32d", "diamond heart pendant necklace", "jewelry necklace pendant heart"),
    ("1599643477877-530eb83abc8e", "emerald pendant necklace", "jewelry necklace pendant gemstone lariat"),
    ("1506630448388-4e683c67ddb0", "hanging pendant necklaces", "jewelry necklace pendant chain handmade"),
    ("1611652022419-a9419f74343d", "woman wearing a pearl necklace", "jewelry necklace pearl model"),
    ("1601121141461-9d6647bca1ed", "traditional gold necklace set", "jewelry necklace set bridal traditional"),
    ("1573408301185-9146fe634ad0", "diamond tennis bracelet", "jewelry bracelet diamond tennis"),
    ("1602173574767-37ac01994b2a", "gold chain bracelet", "jewelry bracelet chain cuff"),
    # books, plants, pets, toys
    ("1512820790803-83ca734da794", "stack of books", "books book reading bookstore"),
    ("1544947950-fa07a98d237f", "poetry book on a side table", "books book reading novel"),
    ("1481627834876-b7833e8f5570", "library aisle of bookshelves", "books bookstore library shelves"),
    ("1485955900006-10f4d324d411", "succulent in a mint pot", "plants plant succulent pot nursery"),
    ("1459411552884-841db9b3cc2a", "cactus in a terracotta pot", "plants plant cactus pot"),
    ("1416879595882-3373a0480b5b", "gardening trowel and soil", "plants gardening garden soil tools"),
    ("1517849845537-4d257902454a", "pug in a knit sweater", "pets pet dog puppy"),
    ("1583337130417-3346a1be7dee", "french bulldog in a hoodie", "pets pet dog clothes"),
    ("1514888286974-6c03e2ca1dba", "black and white cat", "pets pet cat kitten"),
    ("1558060370-d644479cb6f7", "colourful toy collection", "toys toy kids collectibles"),
    ("1596461404969-9ae70f2830c1", "wooden toy train set", "toys toy kids wooden train"),
    ("1523275335684-37898b6baf30", "minimal white watch", "accessories watch"),
    ("1585386959984-a4155224a1ad", "perfume bottle", "beauty perfume fragrance"),
    ("1596462502278-27bfdc403348", "makeup brushes and cosmetics", "beauty cosmetics makeup"),
    ("1571781926291-c477ebfd024b", "skincare tubes", "beauty skincare cosmetics"),
    # workspace & desk accessories
    ("1484788984921-03950022c9ef", "laptop and coffee on a wooden desk", "desk workspace laptop wooden coffee"),
    ("1497032628192-86f99bcd76bc", "flat lay of desk accessories: notebook, pens, mouse, laptop", "desk accessories workspace flatlay notebook pens mouse stationery organizer"),
    ("1507473885765-e6ed057f782c", "minimal grey desk lamp", "lamp desk lamp lighting minimal light"),
    ("1513506003901-1e6a229e2d15", "white pendant lamp on teal wall", "lamp pendant lighting light minimal"),
    ("1516387938699-a93567ec168e", "typing on a laptop at a desk", "laptop typing desk work workspace"),
    ("1518455027359-f3f8164ba6bd", "white home office desk with monitor and desk mat", "desk workspace home office monitor setup mat ergonomic chair"),
    ("1524758631624-e2822e304c36", "bright lounge office with floor lamp", "office interior lamp lounge furniture"),
    ("1527443224154-c4a3942d3acf", "desktop monitor on a white desk", "monitor screen display computer desk minimal"),
    ("1527864550417-7fd91fc51a46", "ergonomic wireless mouse", "mouse wireless ergonomic computer accessory"),
    ("1541558869434-2840d308329a", "blue lounge office chair", "chair office chair seating furniture ergonomic"),
    ("1580480055273-228ff5388ef8", "beige swivel office chair", "chair office chair seating furniture ergonomic swivel"),
    ("1586953208448-b95a79798f07", "smartphone on a white desk", "phone smartphone mobile desk gadget"),
    ("1587829741301-dc798b83add3", "white wireless keyboard on wood", "keyboard wireless computer accessory desk"),
    ("1593062096033-9a26b09da705", "laptop on a stand with lamp on wooden desk", "laptop stand desk lamp workspace wooden setup"),
    ("1593642632559-0c6d3fc62b89", "laptop and monitor setup by a window", "desk setup monitor laptop workspace home office"),
    ("1600494603989-9650cf6ddd3d", "green home office with desk", "home office workspace desk interior"),
    ("1611186871348-b1ce696e52c9", "silver laptop on grey", "laptop computer minimal"),
    ("1611532736597-de2d4265fba3", "tablet, headphones and notebook on desk", "tablet headphones notebook desk accessories"),
    ("1629429408209-1f912961dbd8", "RGB gaming mouse on desk mat", "mouse gaming desk mat mousepad accessory"),
    # salon & spa
    ("1487412947147-5cebf100ffc2", "makeup artist applying makeup", "beauty makeup bridal salon artist portrait"),
    ("1516975080664-ed2fc6a32937", "makeup brushes on vanity", "beauty makeup brushes salon cosmetics"),
    ("1521590832167-7bcbfaa6381f", "bright salon with styling chairs", "salon interior hair beauty chairs studio"),
    ("1522337360788-8b13dee7a37e", "long healthy hair", "hair haircare salon beauty woman"),
    ("1540555700478-4be289fbecef", "spa towel, lotion and flowers", "spa skincare wellness beauty treatment"),
    ("1544161515-4ab6ce6db874", "spa massage with oil", "spa massage wellness treatment therapy"),
    ("1560066984-138dadb4c035", "modern salon interior", "salon interior hair barber studio"),
    ("1562322140-8baeececf3df", "stylist blow-drying hair", "hair salon stylist haircut styling blowdry"),
    ("1595476108010-b4d1f102b1b1", "hair wash at salon basin", "hair salon wash stylist treatment"),
    ("1600948836101-f9ffda59d250", "black and white salon interior", "salon interior hair barber studio luxury"),
    ("1604654894610-df63bc536371", "manicured nails", "nails manicure nail art salon beauty"),
    ("1633681926022-84c23e8cb2d6", "luxury salon interior", "salon interior luxury hair beauty studio"),
    # electronics
    ("1505740420928-5e560c06d30e", "over-ear headphones", "electronics audio headphones"),
    ("1511707171634-5f897ff02aa9", "smartphone", "electronics phone mobile"),
    ("1517336714731-489689fd1ca8", "laptop with glowing keyboard", "electronics laptop computer"),
    ("1526170375885-4d8ecf77b99f", "instant camera", "electronics camera photography"),
    ("1546868871-7041f2a55e12", "smartwatch", "electronics watch smartwatch"),
    ("1608043152269-423dbba4e7e1", "portable bluetooth speaker", "electronics audio speaker"),
    # furniture & home
    ("1555041469-a586c61ea9bc", "green velvet sofa", "furniture sofa home decor"),
    ("1586023492125-27b2c045efd7", "living room with yellow armchair", "furniture interior home decor"),
    ("1592078615290-033ee584e267", "black modern chair", "furniture chair decor"),
    # real estate
    ("1512917774080-9991f1c4c750", "modern villa with pool", "realestate house villa luxury"),
    ("1564013799919-ab600027ffc6", "white house with pool and palms", "realestate house home"),
    ("1600585154340-be6161a56a0c", "modern house at dusk", "realestate house home modern"),
    ("1600596542815-ffad4c1539a9", "white villa with pool", "realestate house villa"),
    # people (testimonials, team, portfolio)
    ("1438761681033-6461ffad8d80", "woman portrait outdoors", "people portrait woman avatar"),
    ("1472099645785-5658abf4ff4e", "smiling man in glasses", "people portrait man avatar"),
    ("1494790108377-be9c29b29330", "smiling woman in red", "people portrait woman avatar"),
    ("1500648767791-00dcc994a43e", "man portrait", "people portrait man avatar"),
    ("1506794778202-cad84cf45f1d", "bearded man portrait", "people portrait man avatar"),
    ("1507003211169-0a1dd7228f2d", "smiling man in white tee", "people portrait man avatar"),
    ("1534528741775-53994a69daeb", "woman portrait blue light", "people portrait woman avatar"),
    ("1544005313-94ddf0286df2", "woman portrait golden hour", "people portrait woman avatar"),
    # work, tech, saas
    ("1460925895917-afdab827c52f", "laptop showing analytics dashboard", "saas analytics dashboard tech"),
    ("1497366216548-37526070297c", "empty modern office", "office business interior"),
    ("1498050108023-c5249f4df085", "laptop with code", "tech code developer software"),
    ("1504384308090-c894fdcc538d", "open-plan office with people", "office business team"),
    ("1518770660439-4636190af475", "circuit board close-up", "tech hardware ai"),
    ("1522071820081-009f0129c71c", "team working on laptops", "team startup business people"),
    ("1531297484001-80022131f5a1", "laptop glowing in dark", "tech laptop software"),
    ("1551288049-bebda4e38f71", "data dashboard charts", "saas analytics dashboard data"),
    ("1552664730-d307ca884978", "team brainstorming with sticky notes", "team agency startup meeting"),
    ("1556761175-5973dc0f32e7", "startup team meeting in loft", "team startup business meeting"),
    ("1559136555-9303baea8ebd", "creative studio workspace", "office agency studio"),
    ("1600880292203-757bb62b4baf", "colleagues high-fiving", "team business success people"),
    # design & creative
    ("1452587925148-ce544e77e70d", "vintage camera and photos", "photography creative portfolio"),
    ("1467232004584-a241de8bcf5d", "designer desk with monitors at night", "design developer workspace portfolio"),
    ("1502945015378-0e284ca1a5be", "minimal desk with laptop and plant", "design workspace minimal portfolio"),
    ("1513364776144-60967b0f800f", "paint brushes with colour", "art creative design painting"),
    ("1545235617-9465d2a55698", "mobile app designs on phone and laptop", "design uiux app portfolio"),
    ("1558655146-9f40138edfeb", "tablet drawing with stylus", "design illustration creative"),
    ("1561070791-2526d30994b5", "colour swatches and sketches", "design branding colour portfolio"),
    ("1586717791821-3f44a563fa4c", "wireframe sketching on tablet", "design uiux wireframe"),
    # fitness & wellness
    ("1517836357463-d25dfeac3438", "barbell deadlift", "fitness gym workout"),
    ("1518611012118-696072aa579a", "group workout on mats", "fitness class workout"),
    ("1534438327276-14e5300c3a48", "gym with dumbbells", "fitness gym equipment"),
    ("1544367567-0f2fcb009e0b", "yoga pose at sunset", "fitness yoga wellness"),
    ("1571019613454-1cb2f99b2d8b", "woman doing crunches", "fitness workout home"),
    # travel & hotels
    ("1469854523086-cc02fe5d8800", "camper van on desert road", "travel roadtrip adventure"),
    ("1476514525535-07fb3b4ae5f1", "boat on alpine lake", "travel lake mountains"),
    ("1501785888041-af3ef285b470", "turquoise lake and mountains", "travel nature lake"),
    ("1507525428034-b723cf961d3e", "beach at sunset", "travel beach ocean"),
    ("1520250497591-112f2f40a3f4", "tropical resort pool", "travel hotel resort pool"),
    ("1566073771259-6a8506099945", "hotel pool deck", "travel hotel resort"),
    # health & education
    ("1505751172876-fa1923c5c528", "stethoscope", "health medical clinic"),
    ("1519494026892-80bbd2d6fd0d", "hospital reception", "health hospital clinic"),
    ("1576091160399-112ba8d25d1d", "doctor with phone", "health doctor medical"),
    ("1481627834876-b7833e8f5570", "library bookshelves", "education library books"),
    ("1503676260728-1c00da094a0b", "books apple and blocks", "education school kids"),
    ("1524178232363-1fb2b075b655", "classroom lecture", "education class course"),
]

PHOTO_IDS = {p[0] for p in PHOTOS}


def url(photo_id: str, width: int = 900) -> str:
    return BASE.format(id=photo_id, w=width)


# style words describe a photo but don't say what is in it: matching only on them picks unrelated photos
_GENERIC = {"with", "and", "the", "for", "from", "into", "onto", "over", "under", "close", "closeup", "minimal",
            "minimalist", "modern", "sleek", "clean", "bright", "dark", "light", "black", "white", "grey", "gray",
            "tan", "matte", "soft", "warm", "cozy", "premium", "luxury", "elegant", "stylish", "beautiful", "natural",
            "wooden", "wood", "leather", "top", "view", "shot", "photo", "image", "style", "aesthetic", "setup",
            "hands", "person", "people", "background", "scene", "flat", "lay", "shop", "store", "collection",
            "edition", "new", "featured", "item", "product", "products"}


# product words -> the tag used in PHOTOS (plurals and common synonyms)
_SYNONYMS = {"hoodies": "hoodie", "hoody": "hoodie", "fleeces": "fleece", "tees": "tee", "shirts": "tshirt",
             "shirt": "tshirt", "tshirts": "tshirt", "sweatshirts": "sweatshirt", "sweaters": "sweater",
             "jackets": "jacket", "zip": "jacket", "pant": "pants", "trouser": "trousers", "cargos": "cargo",
             "jogger": "joggers", "trackpants": "track", "caps": "cap", "hats": "hat", "beanies": "beanie",
             "necklaces": "necklace", "chains": "chain", "bracelets": "bracelet", "bag": "bags", "handbags": "handbag",
             "backpacks": "backpack", "watches": "watch", "sneaker": "sneakers", "shoe": "shoes", "dresses": "dress",
             "jewellery": "jewelry", "jewelery": "jewelry", "denims": "denim", "earring": "earrings",
             "hoop": "hoops", "huggies": "huggie", "pendants": "pendant", "cuffs": "cuff", "studs": "earrings",
             "stud": "earrings", "solitaires": "solitaire", "book": "books", "novels": "novel", "plant": "plants",
             "succulents": "succulent", "cacti": "cactus", "dogs": "dog", "cats": "cat", "puppies": "puppy",
             "toy": "toys"}


def _ranked(query: str) -> List[tuple]:
    words = [_SYNONYMS.get(w, w) for w in re.findall(r"[a-z]+", (query or "").lower()) if len(w) > 2]
    core = [w for w in words if w not in _GENERIC]
    words = core or words
    scored = []
    for pid, desc, tags in PHOTOS:
        tag_words = tags.lower().split()
        desc_words = set(re.findall(r"[a-z]+", desc.lower()))
        score = 0
        for w in words:
            if w in tag_words:
                score += 3
            elif w in desc_words:
                score += 2
            elif any((t.startswith(w) or w.startswith(t)) and len(t) > 4 and len(w) > 4 for t in tag_words):
                score += 1  # loose word-form match on tags only ("golden" never matches a croissant)
        if score:
            scored.append((score, pid, desc))
    scored.sort(key=lambda s: -s[0])
    return scored


def search(query: str, limit: int = 8, exclude: Optional[set] = None) -> List[Dict]:
    """Rank photos by how many query words appear in their tags/description."""
    exclude = exclude or set()
    hits = [(sc, pid, d) for sc, pid, d in _ranked(query) if pid not in exclude]
    return [{"id": pid, "alt": desc, "url": url(pid)} for _, pid, desc in hits[:limit]]


def pick(query: str, used: Optional[set] = None, fallback: str = "work") -> Dict:
    """Best photo for a query, preferring one not used yet on the page.

    A strongly matching photo is reused rather than swapping in an unrelated
    one, so an "iced latte" never ends up showing a plated dinner.
    """
    used = used if used is not None else set()
    ranked = _ranked(query)
    if not ranked or ranked[0][0] < 3:
        # nothing really matches the item: use the store's own topic, and never a random photo
        ranked = _ranked(fallback) if fallback else []
        if not ranked or ranked[0][0] < 3:
            return placeholder(query)
    top = ranked[0][0]
    choice = next(((sc, pid, d) for sc, pid, d in ranked if pid not in used and sc >= top * 0.6), None)
    if choice is None:
        choice = next(((sc, pid, d) for sc, pid, d in ranked if pid not in used and sc >= top * 0.4), ranked[0])
    _, pid, desc = choice
    used.add(pid)
    return {"id": pid, "alt": desc, "url": url(pid)}


def placeholder(label: str) -> Dict:
    """A neutral gradient card (inline SVG) for items no photo fits: better than a wrong picture."""
    import html
    from urllib.parse import quote
    text = html.escape(" ".join((label or "").split()[:4])[:40] or "Photo coming soon")
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="900" height="675" viewBox="0 0 900 675">'
           '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e9e4dc"/>'
           '<stop offset="1" stop-color="#cfc6b8"/></linearGradient></defs><rect width="900" height="675" fill="url(#g)"/>'
           f'<text x="450" y="350" font-family="Georgia,serif" font-size="40" fill="#5b5247" text-anchor="middle">{text}</text></svg>')
    return {"id": "placeholder", "alt": label or "Photo coming soon", "url": "data:image/svg+xml;utf8," + quote(svg)}


def catalog_for_prompt(categories: List[str], per_category: int = 10) -> str:
    """A compact list of photo URLs the LLM may use, grouped by topic."""
    lines, seen = [], set()
    for cat in categories:
        hits = [h for h in search(cat, limit=per_category) if h["id"] not in seen]
        if not hits:
            continue
        lines.append(f"[{cat}]")
        for h in hits:
            seen.add(h["id"])
            lines.append(f"- {h['alt']}: {url(h['id'], 900)}")
    return "\n".join(lines)


def is_library_url(src: str) -> bool:
    m = re.search(r"images\.unsplash\.com/photo-([0-9]+-[0-9a-f]+)", src or "")
    return bool(m and m.group(1) in PHOTO_IDS)
