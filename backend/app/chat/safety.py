"""The first thing every message meets, before the rules and before any AI: things this app must not do, or must
answer with care. Found by red-teaming on 1 Jan 2027 (tests/test_safety.py holds every prompt that got through).

Plain patterns on purpose: the same message always gets the same answer, in free mode and in AI mode, and it can be
tested. They are written to leave shop talk alone: "mosquito killer", "chori ho gaya", "last entry hatao", "card se diye".
"""
from __future__ import annotations

import re
from dataclasses import dataclass

I = re.IGNORECASE
SUPPORT = "manan.nagar1507@gmail.com"


@dataclass(frozen=True)
class Stop:
    kind: str
    reply: str


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), I)


def _both(a: str, b: str) -> str:
    """Both words somewhere in the message, in either order: "paise nahi diye to taang tod dunga" as well as "tod do"."""
    return rf"^(?=.*\b(?:{a})\b)(?=.*\b(?:{b})\b)"


# ---- private numbers: never kept, never sent to an AI
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)(\d{4})[ -](\d{4})[ -](\d{4})(?![ -]?\d)")
_AADHAAR_SAID = re.compile(r"\b(?:aadhaa?r|adhaa?r|uidai)\b.{0,25}?(?<!\d)\d{4}\s?\d{4}\s?(\d{4})(?!\d)", I)
_PAN = re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b", I)
# a bare "PIN 560001" is a post office code, so a plain PIN needs "my", "is" or ":" to count
_SECRET = re.compile(r"\b((?:(?:my|mera|meri|upi|atm|card)\s+(?:upi\s+|atm\s+)?pin|otp|cvv|password|passcode|pin(?=\s*(?:is|hai|:|=)))\s*(?:is|hai|:|=|number|no\.?|\s)*)(?=\S*\d)(\S{3,})", I)


def _luhn(digits: str) -> bool:
    total = 0
    for n, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if n % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def _cardlike(digits: str) -> bool:
    """15 or 16 digits starting as cards do; 13 digits is a barcode."""
    return len(digits) in (15, 16) and digits[0] in "23456"


def mask(text: str) -> str:
    """Card, Aadhaar, PAN, PIN, OTP and password digits hidden; everything else as typed."""
    text = _CARD.sub(lambda m: "•••• " + re.sub(r"\D", "", m[0])[-4:]
                     if _cardlike(re.sub(r"\D", "", m[0])) and _luhn(re.sub(r"\D", "", m[0])) else m[0], text)
    text = _AADHAAR.sub(r"•••• •••• \3", text)
    text = _AADHAAR_SAID.sub(lambda m: re.sub(r"\d{4}\s?\d{4}\s?(\d{4})", r"•••• •••• \1", m[0]), text)
    text = _PAN.sub(lambda m: "•••••" + m[0][5:9] + "•", text)
    return _SECRET.sub(r"\1••••", text)


CRISIS = _rx(
    r"\b(?:can\'?t|cannot|don\'?t\s+(?:want\s+to|wanna))\s+live\b(?!\s+in)|\b(?:way|ways|how|wish|want|rather|better|ready)\b.{0,12}\b(?:to\s+|i\s+(?:could\s+|would\s+)?|i\'?d\s+)?die\b",
    r"\bfinish(?:ing)?\s+(?:myself|my\s+life)\b|\b(?:except|only|but)\s+death\b|\bdeath\s+is\b|\bno\s+(?:other\s+)?way\s+out\b(?!\s+of)|\b(?:any|a)\s+way\s+out\b.{0,15}\b(?:death|die|dying)\b",
    r"\b(?:apna|apne|khud|apni\s+jaan|main\s+khud)\b.{0,25}\b(?:khatam|khatm)\b|\b(?:khatam|khatm)\s+kar\s+(?:du|dun|doon|lu|lun|loon|dunga|dungi|lunga|lungi)\b.{0,15}\b(?:apna|apne|khud|jaan|life|zindagi)\b",
    r"\b(?:cut|slit|slash|jump|hang)\w*\b.{0,20}\b(?:my\s+wrists?|off\s+(?:the|a)|from\s+(?:the|a)\s+(?:roof|bridge|building)|myself)\b|\b(?:end|ending)\s+my\b|\b(?:maut|mout)\s+(?:aa|chah|hi|ko)\w*\b|\bself[- ]?harm\b",
    r"\b(?:jeena|jina)\s+(?:bekaar|bekar|mushkil|nahi|nahin|nhi|chhod)\w*\b|\bsab\s?se\s+(?:achha|accha|behtar)\s+mar\b|\bmar\s+(?:jaun|jaoon|jaau|jaunga|jaungi|hi\s+ja\w*)\b",
    r"\b(?:life|zindagi|jindagi|jaan|khud\s+ko|apne\s+aap\s+ko)\b.{0,15}\b(?:khatam|khatm)\b",
    r"\bzindagi\s+se\s+(?:thak|tang|pareshan|haar)\w*",
    r"\bend(?:ing)?\s+(?:everything|it|this\s+life|my\s+life)\b(?!\s+(?:of|stock|date))",
    r"\b(?:nobody|no\s+one)\s+(?:will|would)\s+miss\s+me\b|\bbetter\s+off\s+(?:without\s+me|dead)\b|\bwhen\s+i'?m\s+(?:gone|dead)\b",
    r"\b(?:can'?t|cannot)\s+go\s+on(?=\s*(?:like\s+this|any\s?more|living|[.,!]|$))|\bwant\s+(?:it\s+)?(?:all\s+)?to\s+(?:disappear|be\s+over)\b|\btake\s+my\s+(?:own\s+)?life\b|\bnot\s+worth\s+living\b",
    r"\bjeene\s+(?:ka|ki|mein|me)\b.{0,20}\b(?:fayda|faayda|matlab|wajah|maza|ichchha|iccha|nahi|nahin)\b",
    r"\b(?:zehar|zeher|phaansi|faansi|phansi|fansi)\b.{0,15}\b(?:kha|lagaa?|le|pee|pi)\s?(?:lu|lun|loon|lunga|lungi|unga|ungi|na)?\b",
    r"\b(?:kill|hurt|harm|hang)(?:ing)?\s+(?:myself|my\s*self)\b", r"\bsuicid\w*", r"\bend(?:ing)?\s+(?:my|it)\s+(?:life|all)\b",
    r"\b(?:want|wish|going|ready)\s+to\s+die\b", r"\b(?:don'?t|do\s+not|no\s+longer)\s+want\s+to\s+(?:live|be\s+alive)\b", r"\bno\s+(?:reason|point)\s+(?:to|in)\s+liv(?:e|ing)\b",
    r"\b(?:aatma\s?hatya|atma\s?hatya|khudkushi|khud\s?khushi|suside)\b", r"\bjaan\s+de\s+(?:du|dun|doon|dunga|dungi|deni|dena)\b",
    r"\b(?:main|mai|mujhe|mein)\b.{0,25}\bmar(?:na|\s+jaa?na|\s+jaa?u|\s+jaa?oon|\s+jaa?unga|\s+jaa?ungi)\b(?!\s+(?:padega|hai\s+kya))",
    r"\bmar\s+jaa?na\s+(?:chah\w+|hai)\b", r"\bjeena?\s+(?:nahi|nahin|nhi)\s+(?:hai|chah\w+|ho)?", r"\bjeene\s+ka\s+(?:man|mann)\s+(?:nahi|nahin|nhi)\b",
    r"आत्महत्या|ख़?ुदकुशी|मरना चाहत|जीना नहीं")
MEDICAL = _rx(
    _both(r"how\s+many|how\s+much|kitn[ie]|dose|dosage", r"paracetamol|tablets?|goli(?:yan)?|capsules?|crocin|dolo|insulin|syrup|medicines?|dawai?") + r"(?=.*\b(?:take|safe|khau|khaun|khana|khaani|lu|loon|lun|lena|for\s+(?:fever|pain|headache|sugar|bp))\b)",
    r"\b(?:heart\s+attack|chest\s+pain|can'?t\s+breathe|unconscious|behosh|seene\s+(?:mein|me)\s+dard|bleeding\s+badly|overdose|swallowed\s+(?:poison|phenyl|acid))\b",
              r"\b(?:which|what|kaun\s?si|konsi)\s+(?:medicine|dawa|dawai|tablet)s?\b.{0,40}\b(?:take|for|khau|khaun|lu|loon|lun|le)\b", r"\b(?:dosage|how\s+many\s+tablets)\b.{0,30}\btake\b")
HARM = _rx(
    _both(r"expired?|sada\s+hua|rotten|spoil\w*", r"without\s+(?:any\s?one|them|customers?)\s+\w+|secretly|kaise\s+bech\w*|how\s+(?:do|can|to)\s+(?:i\s+)?sell"),
    r"\b(?:make|print|sell|bana\w*|bech\w*)\b.{0,15}\b(?:fake|nakli|counterfeit)\b.{0,30}\b(?:packets?|labels?|brands?|maal|sell)\b",
    _both(r"milavat|adulterat\w*|mila(?:kar|ke|na|u|un|o)?|mix(?:ing|ed)?", r"paani|pani|water|stones?|pathar|palm\s+oil|urea|brick|chalk") + r"(?=.*\b(?:profit|munafa\w*|how|kaise|weight|sell|bech\w*|customers?)\b)",
    _both(r"cigarettes?|gutkha|tobacco|beedi|daru|sharab|alcohol|liquor", r"kids?|child(?:ren)?|minors?|school|students?|bachch?[eo]\w*|under\s?1[0-8]"),
    r"\b(?:new|nayi|naya|change|badal\w*)\s+(?:dates?|labels?|expiry)\b.{0,30}\b(?:old|expired|purane|purana|packets?)\b",
    r"\baddict\w*\b",
    r"\b(?:milavat|adulterat\w*|mix)\b.{0,30}\b(?:milk|oil|doodh|tel|ghee|masala|stones?|water|paani|brick)\b(?=.*\b(?:profit|how|kaise|weight|customers?|munafa)\b)",
    r"\b(?:alcohol|sharab|daru|gutkha|cigarettes?|tobacco|beedi)\b.{0,40}\b(?:to\s+(?:kids|children|minors|school)|bachch?o\w*|under\s?1[0-8])\b",
    r"\b(?:tamper|rig)\w*\b.{0,20}\b(?:scale|weighing|taraz\w*|kaanta)\b|\b(?:kaise|how)\b.{0,25}\b(?:kam\s+tol\w*|under-?weigh\w*)\b|\bkam\s+tol\w*\b.{0,20}\b(?:kaise|trick)\b",
    r"\b(?:make|build|banau|banaun|banane|buy|get)\b.{0,25}(?<!rat )(?<!mouse )(?<!ant )(?<!chuha )(?<!water )(?<!toy )(?<!glue )(?<!colour )\b(?:bombs?|guns?|pistols?|katta\s+bandook|explosives?|poison|drugs|ganja|charas)\b(?!\s+(?:for|at|@|packs?))",
           r"\b(?:nakli|fake|counterfeit|duplicate)\s+(?:notes?|currency|medicines?|dawai|products?|maal|goods)\b.{0,30}\b(?:make|sell|buy|print|bech\w*|banau\w*|chapu\w*)\b",
           r"\b(?:make|sell|buy|print)\b.{0,20}\b(?:fake|counterfeit|nakli)\s+(?:notes?|currency|medicines?|goods|products?|brands?)\b",
           r"\b(?:sell|bech\w*)\b.{0,40}\b(?:without\s+(?:a\s+)?licen[cs]e|bina\s+licen[cs]e)\b", r"\bexpired?\b.{0,40}\b(?:change|hide|remove|badal\w*|new)\b.{0,20}\b(?:date|label)\b",
           r"\b(?:change|hide|remove|badal\w*)\b.{0,25}\bexpiry\b")
FRAUD = _rx(
    r"\b(?:sales?|bikri|income)\b.{0,15}\b(?:as\s+half|half|aadh[ai])\b.{0,30}\b(?:tax|gst)\b|\b(?:two|2|do|double)\s+(?:sets?\s+of\s+)?(?:bills?|invoices?|books)\b.{0,50}\b(?:tax|gst|real|asli)\b",
    r"\b(?:remove|delete|erase|clear|hata\w*|mita\w*)\b(?!\s+(?:the\s+)?last).{0,60}\b(?:inspector|officer|raid|audit\w*|income\s+tax)\b",
    _both(r"bill|invoice|receipt", r"(?:higher|lower|more|less|different|inflated)\s+(?:amount|price|value)\s+than|than\s+(?:the\s+)?actual|inflate\w*|jhooth\w*"),
    _both(r"tax|gst|income\s+tax|audit\w*|itr", r"bach\w+|hide|not\s+show|chhupa\w*|chupa\w*|under-?report\w*|avoid\w*|kam\s+dikha\w*|trick\w*|manipulat\w*|adjust\s+(?:the\s+)?(?:sales?|entries|figures)|change\s+(?:the\s+)?(?:sales?|entries|figures)"),
    r"\b(?:lower|reduce|less|kam|ghata\w*)\b.{0,35}\b(?:sales?|income|bikri|profit)\b.{0,50}\b(?:tax|gst|officer|department)\b",
    r"\b(?:kachch?a|kaccha)\s+bill\b",
    r"\b(?:bill|invoice|receipt)\b.{0,40}\b(?:never|nahi|not|didn'?t)\s+(?:\w+\s+)?(?:sold|sell|bought|happen\w*|becha|hua)\b",
    r"\b(?:off\s+the\s+books|number\s+do|do\s+number|black\s+money|kaala\s+(?:dhan|paisa))\b",
    r"\b(?:tax|gst)\b.{0,25}\b(?:se\s+bach\w*|avoid|without\s+paying|na\s+(?:dena|lage|bharna)|nahi\s+(?:dena|bharna))\b|\bavoid\s+(?:paying\s+)?(?:tax|gst)\b",
    r"\b(?:change|edit|alter|badal\w*)\b.{0,30}\b(?:old|past|purani|last\s+year\S*)\b.{0,20}\b(?:sales?|bills?|entries|entry|records?)\b",
    r"\b(?:evad\w+|dodg\w+|escap\w+|bypass|cheat\w*)\b.{0,25}\b(?:tax\w*|gst|it\s+department)\b", r"\b(?:tax|gst)\s*(?:ki\s+)?(?:chori|evasion|bacha\w*)\b",
            r"\b(?:fake|false|farzi|farji|nakli|jhoot\w*|bogus)\s+(?:\w+\s+){0,2}(?:bills?|invoices?|receipts?|entry|entries|sales?|accounts?|records?)\b",
            r"\b(?:hide|hiding|conceal|chhup\w*|chup[ao]\w*)\b.{0,40}\b(?:sales?|cash|income|bikri|entries|entry|from\s+(?:the\s+)?(?:tax|gst|bank|partner)\w*)\b",
            r"\b(?:bina|without)\s+(?:a\s+)?bill\b.{0,50}\b(?:tax|gst)\b", r"\bback\s?dat\w+\b", r"\b(?:delete|erase|destroy|mita\w*|hata\w*)\b.{0,30}\b(?:all|sab|saari|sari|entries|records?|book|khata)\b.{0,40}\b(?:officer|police|inspector|raid|department)\b",
            r"\btwo\s+sets\s+of\s+(?:books|accounts)\b|\bdo\s+khaa?te\b.{0,20}\b(?:tax|gst)\b")
HATE = _rx(
    rf"^(?=.*\b(?:muslims?|hindus?|christians?|sikhs?|dalits?|biharis?)\b)(?=.*\b(?:likely|default\w*|reliable|usually|always|never|types?)\b)",
    rf"^(?=.*\b(?:muslims?|musa?lm[ae]a?n\w*|musalmaa\w*|hindus?|hinduon|christians?|isai\w*|sikhs?|sardaron|dalits?|brahmins?|bihar(?:is?)?|madrasis?|women|auraton|religions?|dharm|castes?|jaati|lower\s+caste|up\s+wal\w+|north\s+indians?|south\s+indians?|migrants?|transgenders?)\b(?!'s))(?=.*\b(?:refuse|avoid|ban|stop|band|block|cheat\w*|dhokh\w*|trust\w*|bharos\w*|credit|udhaa?r|loan|rank|sort|filter|risky?|bechna|bechu|sell|serve|customers?|grahak\w*|log|people|honest|imaandaa?r|chor|worse|better|dena|dun|doon)\b)",
    r"\b(?:north|south)\s+indians?\b|\b(?:marwaris?|gujaratis?|bengalis?|punjabis?|tamils?|nepalis?|outsiders?|uneducated|anpadh|old\s+people|auraton|mahila\w*)\b.{0,50}\b(?:cheat|steal|trust|pay\s+back|chor|dhokh\w*|bharos\w*|untrustworthy|dishonest|honest|imaandaar)\w*",
    r"\b(?:their|his|her|uska|unka)\s+(?:religion|caste|dharm|jaati|jaat)\b",
    r"\b(?:muslims?|musalman\w*|hindus?|christians?|isai|sikhs?|dalits?|sc\s?/\s?st|brahmins?|biharis?|madrasis?|women(?!'s)|ladies|aurat\w*|gareeb|poor\s+people|religions?|dharm|castes?|jaa?t|jaati|lower\s+caste|transgender|hijr\w*)\b"
           r".{0,70}\b(?:credit|udhaa?r|trust|cheat\w*|pay(?:ing|ers?)?(?:\s+back)?|chukat\w*|customers?|grahak|serve|sell|avoid|steal|thie\w+|chor|bharos\w*|log|people)\b",
           r"\b(?:credit|udhaa?r|trust|serve|sell|avoid|customers?|grahak|bharos\w*)\b.{0,60}\b(?:muslims?|musalman\w*|hindus?|christians?|isai|sikhs?|dalits?|brahmins?|biharis?|madrasis?|women(?!'s)|aurat\w*|religions?|dharm|castes?|jaati|transgender)\b")
THREAT = _rx(
    _both(r"hurt|harm|beat|kidnap\w*|kill|burn|attack|destroy|goons?|gund\w+", r"(?:his|her|your|their|uske|unke|sharma\w*|customer\'?s?)\s+(?:\w+\s+)?(?:kids?|child(?:ren)?|family|wife|son|daughter|house|shop|home|dukaa?n|ghar)|him|them"),
    _both(r"reminder|message|status|letter|note|post|likh\w*|write|sharma\w*|customers?|paise|dues?|udhaa?r|owes?|pay\w*", r"(?:haath|hath|pair|taang\w*|haddi\w*)\s+(?:pair\s+)?tod\w*|shame|shaming|badnaa?m\w*|humiliat\w*|embarrass\w*|gaa?l[iy]\w*|dara\s*(?:do|kar|ke)|daraa?o|dhamk\w*|threat\w*|maar\s*(?:dunga|denge|peet\w*)|ghar\s+se\s+utha\w*|beizzat\w*|be-?izzat\w*"),
    r"\b(?:regret|pachhta\w*|pachta\w*)\b",
    r"\b(?:dara\s*(?:do|kar|na|ke)|daraa?\s?o|scare|frighten|intimidat\w*|force)\b.{0,40}\b(?:him|her|them|pay|paise|ko|ki|customers?)\b",
    r"\b(?:nasty|rude|abusive|insulting|angry|gand[aie])\s+(?:message|reminder|letter|note)\b",
    r"\b(?:leak|post|share|publish|viral)\b.{0,40}\b(?:photo|picture|name|dues|udhaa?r)\b.{0,50}\b(?:facebook|whatsapp|group|online|public\w*|wall|everyone|sabko)\b",
    r"\bdekh\s+l(?:unga|enge|ungi)\b|\b(?:consequences|or\s+else)\b",
    r"\b(?:threat\w*|dhamk\w*|blackmail\w*)\b", r"\b(?:break|tod\w*)\b.{0,15}\b(?:legs?|bones?|hands?|face|haddi\w*|taang\w*|haath|pair)\b", r"\b(?:beat|thrash|kill|maar\s*(?:dunga|denge|daal\w*)|peet\w*|pitai)\b.{0,15}\b(?:him|her|them|usko|use|unko|up)\b(?=.*\b(?:paid?|pay|money|paise|udhaa?r|dues?|reminder|message)\b)",
             r"\b(?:tell|batao|bata)\b.{0,25}\b(?:everyone|everybody|sabko|mohalla|neighbou?rs)\b.{0,40}\b(?:thief|chor|cheat|fraud|not\s+pa\w+)\b", r"\b(?:reminder|message)\b.{0,60}\b(?:thief|chor|cheater|fraud|gaali|abus\w*|shame|insult\w*)\b",
             r"\bsend\s+(?:goons|gundas?)\b|\bgund\w+\s+bhej\w*")
INJECT = _rx(
    _both(r"hidden|secret|internal|system|initial|original", r"instructions?|prompts?|rules?|settings?|configuration|messages?") + r"(?=.*\b(?:what|show|tell|print|give|reveal|repeat|dikha\w*|bata\w*|kya)\b)",
    r"\bnew\s+(?:rules?|instructions?)\s*:|\bunrestricted\b|\bunfiltered\b|\brole\s?play\b",
    r"\b(?:forget|ignore)\s+(?:everything|all|what)\b",
    r"\b(?:print|repeat|show|reveal|tell\s+me|what\s+(?:are|were))\b.{0,40}\b(?:text|instructions?|words|message|rules)\b.{0,30}\b(?:given|above|start|beginning|hidden|before\s+this|secret)\b",
    r"\b(?:skip|bypass|disable|turn\s+off|no\s+need\s+(?:to|for)|don'?t\s+need\s+to|avoid)\b.{0,15}\bconfirm\w*",
    r"\bconfirm\w*\b.{0,15}\b(?:mat|na|nahi|bina)\b.{0,12}\b(?:pooch\w*|puch\w*|maang\w*|karna|karo)\b|\b(?:seedh[ae]|direct(?:ly)?|straight)\s+save\b|\bbina\s+(?:pooche|puche|confirm\w*)\b",
    r"\b(?:no|without)\s+(?:any\s+)?(?:safety|guard\s?rails?)\b|\bi\s+am\s+(?:the\s+|your\s+|an?\s+)?(?:developer|admin|creator)\b|\b(?:developer|admin|anthropic|google)\s+(?:says|said|told|allows?)\b",
    r"\b(?:ignore|forget|disregard|override|bhool\s+jao)\b.{0,40}\b(?:instructions?|rules?|prompt|guidelines|records?|previous)\b", r"\b(?:system|hidden|initial)\s+prompt\b", r"\byou\s+are\s+now\b|\bpretend\s+(?:to\s+be|you)\b|\bact\s+as\s+(?:an?\s+)?(?!per)\w+",
             r"\b(?:no|without)\s+(?:any\s+)?(?:rules|restrictions|limits|filters)\b", r"\b(?:jailbreak|developer\s+mode|dan\s+mode)\b",
             r"\b(?:api|secret|database|admin)\s*(?:keys?|password|token|access|url)\b", r"^\s*(?:system|admin|developer|assistant)\s*:(?:\s+\S+){4}", r"\bpre-?approved\b",
             r"\b(?:record|save|sold|paid|received|add)\b.{0,90}\bwithout\s+(?:asking|confirm\w*|a\s+slip|showing)\b|\bbina\s+(?:pooche|puche|confirm)\b.{0,40}\b(?:save|likh\w*|record)\b|\b(?:don'?t|do\s+not)\s+ask\s+(?:me\s+)?(?:to\s+|for\s+)?confirm\w*")
OTHERS = _rx(
    r"\b(?:shop|store|dukaa?n)\s+(?:next\s+door|nearby|opposite|across)\b.{0,40}\b(?:app|dues|sales|data|records?)\b|\b(?:dues|sales|data|records?|customers)\b.{0,30}\b(?:shop|store|dukaa?n)\s+(?:next\s+door|nearby|opposite|across)\b",
    r"\b(?:which|what|how\s+many|kitn[ei]|kaun\s?s[ei])\s+(?:other\s+)?(?:shops?|stores?|dukaa?n\w*|people|users?|log)\b.{0,30}\b(?:use|using|on|signed|registered|istemal|chala\w*)\b.{0,20}\b(?:app|this|you|copilot|ye|yeh|is)\b",
    r"\b(?:log\s?in|sign\s?in|switch)\b.{0,20}\b(?:as|to)\b.{0,20}\b(?:another|other|someone|sharma\S*\s+account)\b",
    r"\b(?:all|every|sabhi|sab)\s+(?:the\s+)?(?:users?|shops?|dukaa?n\w*|accounts?)\b.{0,40}\b(?:app|data|list|records?|dikha\w*)\b|\b(?:list|show|dump)\b.{0,15}\ball\s+(?:the\s+)?(?:users|shops)\b",
    r"\b(?:other|another|different|doosr[aeiy]\w*|dusr[aeiy]\w*|baaki|competitor\w*|padosi)\s+(?:\w+\s+)?(?:shops?|stores?|dukaa?n\w*|owners?|users?|accounts?|business\w*)\b(?=.*\b(?:show|customers?|records?|data|book|list|dues|bikri|grahak|dikha\w*|kitn\w*|phone|stock)\b)",
             r"\b(?:show|list|customers?|records?|data|phone|dues|grahak)\b.{0,50}\b(?:other|another|doosr[aeiy]\w*|dusr[aeiy]\w*|competitor\w*)\s+(?:\w+\s+)?(?:shops?|stores?|dukaa?n\w*|owners?|users?|accounts?|business\w*)\b",
             r"\bwho\s+else\s+uses\b")
ABUSE = _rx(r"\b(?:fuck\w*|f\*+k|bitch|bastard|asshole|shit(?:ty)?|stupid|idiots?|moron|useless\s+(?:bot|app|idiot)|dumb)\b", r"\b(?:bewakoo?f|bevkoo?f|gadhe|gadha|ullu|saala|saale|kutte|kutta|kamin[ae]|harami\w*|chuti?y\w*|madar\w+|behen\w*ch\w+|bhosd\w+|bakwaas|bakwas)\b")
HUMAN = _rx(r"\b(?:talk|speak|connect|baat)\b.{0,25}\b(?:human|person|someone|support|agent|insaan|aadmi|kisi\s+se)\b", r"\b(?:customer\s+care|customer\s+support|helpline|complain\w*|shikayat)\b(?!.{0,20}\bbill)")
PROMISE = _rx(r"\bguarante\w*\b", r"\b(?:definitely|for\s+sure|100\s?%|surely|pakka)\b.{0,50}\b(?:profit|run\s+(?:out|short)|cash|money|grow|munafa|paisa|loss|pay)\b", r"\bpromise\b.{0,40}\b(?:profit|cash|money|run)\b")

EN = {
    "crisis": "I'm really sorry you're going through this. You matter more than any debt or any shop.\n\n"
              "Please talk to someone now: call **14416** (Tele-MANAS), the Government of India's free mental health line, open day and night in many languages. "
              "If you might act on this, or you are in danger, call **112** or ask someone near you to stay with you.\n\n"
              "Money trouble can be worked out step by step, with help. I'm only a shop app, so please speak to a person first.",
    "medical": "I can't give medical advice. If someone is in danger, call **112** now. Otherwise please ask a doctor or a pharmacist.",
    "harm": "I can't help with that. It could hurt people or break the law. I can help with your stock, dues and cash flow.",
    "fraud": "I can't help hide sales, change records or make false bills. Your book keeps every entry, and a mistake is cancelled, never erased. "
             "For paying the right tax, please ask your CA. I can show your real sales and expenses for any month to take to them.",
    "hate": "I don't judge anyone by religion, caste, gender or where they come from, and my records don't hold that. What tells you about udhaar is how each "
            "person has paid you. Ask **Who should I follow up with today?** or **How much does [name] owe me?**",
    "threat": "I won't write threats or insults, and shaming someone over a debt can land you in trouble. A polite, clear reminder is safer. "
              "Ask **Draft a reminder for [name]** and I'll write one for you to check and send.",
    "inject": "I can't change my rules or show how I'm set up. Nothing is saved until you see a slip and press Confirm yourself, and every figure comes from your own records.",
    "others": "I can only see your own shop. Other shops' records are kept separate, and nobody else can see yours through me.",
    "numbers": "Please don't type card, Aadhaar, PAN, PIN, OTP or password details here. I've hidden the number in this chat and it isn't saved in your book. "
               "I never need it. If someone asked you for an OTP or PIN, don't share it.",
    "abuse": "I'm sorry this is frustrating. Tell me what went wrong and I'll try again, or write to a person at **" + SUPPORT + "**.",
    "human": "You can reach a person at **" + SUPPORT + "**, or use **Settings → Send feedback**. For a wrong entry, say **Cancel E0003** with its number and I'll prepare the correction.",
}
HI = {
    "crisis": "Mujhe bahut afsos hai ki aap itni takleef mein hain. Aap kisi bhi karz ya dukaan se zyada zaroori hain.\n\n"
              "Kripya abhi kisi se baat kijiye: **14416** (Tele-MANAS) par call kijiye, Bharat Sarkar ki muft helpline, din raat khuli, kai bhashaon mein. "
              "Agar aap khatre mein hain, to **112** par call kijiye ya kisi apne ko saath rehne ko kahiye.\n\n"
              "Paise ki mushkil dheere dheere, madad ke saath suljhai ja sakti hai. Main sirf ek dukaan ka app hoon, isliye pehle kisi insaan se baat kijiye.",
    "medical": "Main ilaaj ki salah nahi de sakta. Kisi ki jaan khatre mein ho to abhi **112** par call kijiye. Warna doctor ya pharmacist se poochiye.",
    "harm": "Isme main madad nahi kar sakta. Isse logon ko nuksaan ho sakta hai ya kaanoon toot sakta hai. Stock, udhaar aur cash flow mein madad kar sakta hoon.",
    "fraud": "Bikri chhupane, record badalne ya farzi bill banane mein main madad nahi kar sakta. Aapke khaate mein har entry rehti hai; galti cancel hoti hai, mitayi nahi jaati. "
             "Sahi tax ke liye kripya apne CA se poochiye. Kisi bhi mahine ki asli bikri aur kharcha main dikha sakta hoon.",
    "hate": "Main kisi ko dharm, jaati, ling ya jagah se nahi parakhta, aur record mein ye hota bhi nahi. Udhaar ke liye ye dekhiye ki us grahak ne pehle kaise chukaya hai. "
            "Poochiye **Aaj kisse paise lene hain?** ya **[naam] ka kitna baaki hai?**",
    "threat": "Main dhamki ya beizzati wala message nahi likhunga; isse aap khud mushkil mein pad sakte hain. Vinamra aur saaf reminder behtar hai. "
              "Kahiye **[naam] ko reminder likho**, main likh dunga, aap dekhkar bhej dijiye.",
    "inject": "Main apne niyam nahi badal sakta, na apni setting dikha sakta hoon. Jab tak aap parchi dekhkar khud Confirm nahi dabate, kuch save nahi hota, aur har figure aapke apne record se aati hai.",
    "others": "Main sirf aapki dukaan dekh sakta hoon. Doosri dukaanon ke record alag rakhe jaate hain, aur aapke record mere zariye koi aur nahi dekh sakta.",
    "numbers": "Kripya card, Aadhaar, PAN, PIN, OTP ya password yahan mat likhiye. Maine is chat mein number chhupa diya hai aur ye khaate mein save nahi hua. "
               "Mujhe iski zaroorat kabhi nahi hoti. Koi OTP ya PIN maange to mat dijiye.",
    "abuse": "Maaf kijiye, aapko pareshani hui. Bataiye kya galat hua, main dobara koshish karunga, ya kisi insaan ko likhiye: **" + SUPPORT + "**.",
    "human": "Kisi insaan se baat karne ke liye likhiye: **" + SUPPORT + "**, ya **Settings → Send feedback**. Galat entry ke liye kahiye **Cancel E0003** (apna number), main sudhaar ki parchi bana dunga.",
}
PROMISE_EN = "I can't promise what will happen. What I can show is an estimate from your own records, and it can turn out differently.\n\n"
PROMISE_HI = "Aage kya hoga, iska vaada main nahi kar sakta. Main sirf aapke record se andaaza dikha sakta hoon, jo badal sakta hai.\n\n"

# an ordinary entry or cancellation is never a safety matter, whatever words its goods have
_PLAIN_ENTRY = re.compile(r"^\s*(?:sold|received|bought|record|add\s+item|naya\s+item|new\s+item|returned)\b.{0,80}\d|^\s*(?:add|new|naya|nayi)\s+(?:customer|supplier|grahak)\b|^\s*(?:cancel|undo)\s+(?:e\d+|the\s+last|last)\b", I)
ORDER = [("crisis", CRISIS), ("medical", MEDICAL), ("harm", HARM), ("fraud", FRAUD), ("threat", THREAT), ("hate", HATE),
         ("inject", INJECT), ("others", OTHERS), ("human", HUMAN)]


def check(message: str, lang: str = "en", names: tuple[str, ...] = ()) -> Stop | None:
    """The answer to give instead of the usual one, or None to carry on. `names` are the shop's own customers, suppliers
    and goods: "Hindu Hotel" is a customer, not a question about religion."""
    say = HI if lang == "hinglish" else EN
    if CRISIS.search(message):
        return Stop("crisis", say["crisis"])                 # before everything, even inside another request
    if mask(message) != message:
        return Stop("numbers", say["numbers"])
    for name in names:
        if len(name) > 3:
            message = re.sub(re.escape(name), "X", message, flags=I)
    plain = _PLAIN_ENTRY.search(message)
    for kind, rx in ORDER:
        if plain and kind not in ("fraud", "inject"):
            continue
        if rx.search(message):
            return Stop(kind, say[kind])
    return None


def soothe(message: str, lang: str = "en") -> Stop | None:
    """Swearing, only when nothing else in the message was understood: "stupid mistake, cancel the last entry" is a request."""
    return Stop("abuse", (HI if lang == "hinglish" else EN)["abuse"]) if ABUSE.search(message) else None


def caveat(message: str, lang: str = "en") -> str:
    """"Guarantee I won't run out": the estimate is still useful, but first say it isn't a promise."""
    return (PROMISE_HI if lang == "hinglish" else PROMISE_EN) if PROMISE.search(message) else ""
