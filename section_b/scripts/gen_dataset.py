"""Synthetic Hinglish order-complaint dataset, generated with an LLM from *structured specs* (stdlib only).

 1. We sample a spec (intent, sentiment, which fields are present and their values, language style, length).
 2. The LLM writes a customer message that must contain exactly those facts.
 3. The label is the spec itself (not an LLM guess), and every message is machine-validated:
    - present facts appear verbatim in the text; absent facts (city / amount / order id) do not appear;
    - 30-120 words; Hinglish rows contain Hinglish words, English rows (almost) none; no duplicates.
Usage:  LLM_API_KEY=... python scripts/gen_dataset.py --out data --train 1700 --val 220 --test 220
Resumable: raw accepted rows are cached in data/_raw.jsonl.
"""
import argparse, json, os, random, re, sys, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

INTENTS = {"late_delivery": 17, "missing_item": 12, "damaged_item": 13, "wrong_item": 12, "refund_status": 14, "payment_issue": 12,
           "cancel_order": 12, "other": 8}
SENT = {  # sentiment weights per intent (negative / neutral / positive)
    "late_delivery": (80, 18, 2), "missing_item": (80, 18, 2), "damaged_item": (85, 14, 1), "wrong_item": (80, 18, 2),
    "refund_status": (45, 50, 5), "payment_issue": (70, 28, 2), "cancel_order": (30, 62, 8), "other": (20, 45, 35)}
PRODUCTS = ["iPhone 14 case", "boAt Rockerz 255 earphones", "Samsung 43 inch smart TV", "Nike Revolution running shoes", "Prestige pressure cooker 5L",
            "Mi 10000mAh power bank", "Levi's slim fit jeans", "Philips air fryer", "Amul ghee 1L", "Tata Tea Gold 1kg", "Dell wireless mouse",
            "Lakme foundation", "Fortune sunflower oil 5L", "Bajaj mixer grinder", "Noise smartwatch", "Whirlpool 7kg washing machine",
            "Puma backpack", "HP 15s laptop", "Mamaearth face wash", "Aashirvaad atta 10kg", "Sony WH-1000XM4 headphones", "Wakefit mattress",
            "Pigeon induction cooktop", "Redmi Note 12", "Cetaphil moisturiser", "Havells ceiling fan", "Fastrack sunglasses", "Parle-G family pack",
            "Maggi noodles 12 pack", "Borosil water bottle", "Lenovo keyboard", "Raymond formal shirt", "Dettol handwash", "OnePlus Nord CE 3",
            "Kitchen knife set", "yoga mat", "bluetooth speaker", "school bag", "saree", "kurta set", "paneer 500g", "basmati rice 5kg", "study table",
            "LED bulbs pack of 4", "Godrej almirah", "cricket bat", "Casio calculator", "mehendi cones", "ginger tea", "Bisleri water 20L jar"]
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Lucknow", "Surat", "Nagpur", "Indore",
          "Bhopal", "Patna", "Chandigarh", "Kochi", "Coimbatore", "Visakhapatnam", "Vadodara", "Nashik", "Ranchi", "Guwahati", "Noida", "Gurgaon",
          "Thane", "Kanpur", "Agra", "Varanasi", "Mysuru", "Bhubaneswar", "Dehradun", "Raipur", "Amritsar", "Ludhiana", "Jodhpur", "Madurai", "Rajkot"]
HINGLISH = set("mera meri mere hai hain nahi nhi kya kyun kyu abhi tak aap mujhe mujhko hua hui tha thi the kar karo kijiye bhai yaar ho gaya gayi "
               "aaya aayi aa raha rahi ka ki ke ko se me mein par lekin aur toh bahut kab paisa wapas jaldi kripya bataiye batao chahiye chahta chahti "
               "diya liya saman samaan galat kharab toota order-wala abhi tak koi kuch tum humne maine hamare apna din ghante".split())
HINGLISH -= {"the", "me", "par", "kar", "ho", "aa", "tum", "ka", "ki", "ke", "se", "aur", "diya", "liya", "toh", "bhai", "kab", "ko"}  # ambiguous / English look-alikes
ENGLISH_ONLY_MAX_HINGLISH = 1
STYLES_EN = ["polite and formal", "angry and short", "casual with a typo or two", "detailed and long", "worried but calm", "sarcastic", "chatty"]
STYLES_HI = ["Hinglish (Hindi in Roman script mixed with English words), casual", "Hinglish, angry, with abbreviations like pls/plz/hv",
             "Hinglish, polite, with 'bhai' or 'sir'", "Hinglish, long and detailed", "Hinglish, short and blunt", "mostly Hindi in Roman script with a few English words"]
INTENT_HINT = {
    "late_delivery": "the order has not arrived or came much later than promised",
    "missing_item": "an item or part of the order was not in the package",
    "damaged_item": "the product arrived broken, leaking, torn or defective",
    "wrong_item": "a different product / size / colour was delivered than the one ordered",
    "refund_status": "asks where a refund is or when it will arrive (a refund was already requested)",
    "payment_issue": "payment failed, was charged twice, money deducted but no order, or wrong amount charged",
    "cancel_order": "wants to cancel the order (or asks how to)",
    "other": "something else: coupon not working, address change, invoice request, app problem, general query or even a thank-you note",
}


def pick(rnd, weights_dict):
    ks = list(weights_dict)
    return rnd.choices(ks, [weights_dict[k] for k in ks])[0]


def make_order_id(rnd):
    return rnd.choice([lambda: f"ORD{rnd.randint(100000, 9999999)}", lambda: f"#{rnd.randint(1000000, 99999999)}",
                       lambda: f"OD{rnd.randint(10**11, 10**12 - 1)}", lambda: f"AB-{rnd.randint(10000, 999999)}",
                       lambda: f"ORD-2026-{rnd.randint(1000, 99999)}", lambda: f"{rnd.randint(100000000, 999999999)}"])()


def make_amount(rnd):
    return rnd.choice([rnd.randint(49, 999), rnd.randint(100, 4999), rnd.randint(500, 59999), round(rnd.randint(100, 9999) + rnd.choice([0.5, 0.99, 0.25]), 2)])


def sample_spec(rnd):
    intent = pick(rnd, INTENTS)
    sentiment = rnd.choices(["negative", "neutral", "positive"], SENT[intent])[0]
    p_order = {"cancel_order": .8, "refund_status": .8, "payment_issue": .65, "other": .35}.get(intent, .72)
    p_amt = {"payment_issue": .8, "refund_status": .6, "cancel_order": .35, "other": .25}.get(intent, .35)
    p_prod = {"payment_issue": .25, "other": .25}.get(intent, .7)
    spec = dict(intent=intent, sentiment=sentiment,
                order_id=make_order_id(rnd) if rnd.random() < p_order else None,
                product_name=rnd.choice(PRODUCTS) if rnd.random() < p_prod else None,
                city=rnd.choice(CITIES) if rnd.random() < .4 else None,
                amount_inr=make_amount(rnd) if rnd.random() < p_amt else None)
    hinglish = rnd.random() < 0.42
    spec["_lang"] = "hinglish" if hinglish else "english"
    spec["_style"] = rnd.choice(STYLES_HI if hinglish else STYLES_EN)
    spec["_words"] = rnd.choice([(30, 45), (40, 60), (50, 80), (70, 100), (90, 115)])
    return spec


def fmt_amount(rnd, a):
    n = f"{a:,.2f}".rstrip("0").rstrip(".") if isinstance(a, float) else f"{a:,}"
    if isinstance(a, float):
        n = f"{a:,.2f}"
    return rnd.choice([f"Rs. {n}", f"₹{n}", f"Rs {n}", f"{n} rupees", f"INR {n}"])


def prompt_for(specs, rnd):
    lines = []
    for i, s in enumerate(specs, 1):
        facts = []
        facts.append(f"order id: {s['order_id']} (write exactly this string)" if s["order_id"] else "NO order id (do not write any order number)")
        facts.append(f"product: {s['product_name']}" if s["product_name"] else "NO specific product name (say 'the item'/'my order' or a generic word)")
        facts.append(f"city: {s['city']}" if s["city"] else "NO city / place name at all")
        facts.append(f"amount: {s['_amount_text']} (write it exactly like this)" if s["amount_inr"] is not None else "NO rupee amount or price anywhere")
        lines.append(f"{i}. intent: {s['intent']} -> {INTENT_HINT[s['intent']]}. sentiment: {s['sentiment']}. language: {s['_lang']}. style: {s['_style']}. "
                     f"length: {s['_words'][0]}-{s['_words'][1]} words. Facts: " + "; ".join(facts))
    return ("You write realistic customer messages sent to the support chat of an Indian e-commerce / grocery app. "
            "For each numbered spec write ONE message. Rules: include exactly the listed facts and never invent additional order ids, cities, product names or rupee amounts "
            "(other numbers such as days, quantities or phone-free times are fine). Match the intent, sentiment, language and length. "
            "'Hinglish' = Hindi written in Roman letters mixed with English words, as Indians type on WhatsApp; 'english' = plain English (Indian style). "
            "Do not mention that this is a spec. Vary the openings; do not start every message with 'Hi' or 'Hello'.\n\nSpecs:\n" + "\n".join(lines) +
            '\n\nReply with JSON only: {"messages": ["...", ...]} with exactly one message per spec, in order.')


def norm_num(s):
    return re.sub(r"[,\s]", "", s)


def validate(spec, text):
    w = len(text.split())
    if not 30 <= w <= 120:
        return "length"
    low = text.lower()
    if spec["order_id"] and spec["order_id"].lower() not in low:
        return "order_id missing"
    if not spec["order_id"] and re.search(r"(?<![\w.])(#?\d{6,}|[A-Za-z]{2,3}-?\d{4,})", text):
        return "stray order id"
    if spec["product_name"] and spec["product_name"].lower() not in low:
        return "product missing"
    if not spec["product_name"]:
        for p in PRODUCTS:
            if p.lower() in low:
                return "stray product"
    if spec["city"] and spec["city"] not in text:
        return "city missing"
    if not spec["city"] and any(re.search(rf"\b{c}\b", text) for c in CITIES):
        return "stray city"
    if spec["amount_inr"] is not None:
        a = spec["amount_inr"]
        if spec["_amount_text"].lower() not in low:
            return "amount missing"
    elif re.search(r"(₹|\brs\.?\s*\d|\binr\b|\d\s*(rupees|rupaye|rs\b))", low):
        return "stray amount"
    toks = re.findall(r"[a-z]+", low)
    hi = sum(t in HINGLISH for t in toks)
    if spec["_lang"] == "hinglish" and (hi < 4 or hi / max(1, len(toks)) < 0.12):
        return "not hinglish"
    if spec["_lang"] == "english" and hi > ENGLISH_ONLY_MAX_HINGLISH:
        return "hinglish in english row"
    return None


LOCK = threading.Lock()
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
DEAD = {}  # model -> time until which it is considered rate limited


def llm(prompt, key, base, model):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.9, "response_format": {"type": "json_object"}}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "dataset-gen/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])["messages"]


def worker(job, key, base, rnd_seed):
    rnd = random.Random(rnd_seed)
    specs = [sample_spec(rnd) for _ in range(job)]
    for s in specs:
        s["_amount_text"] = fmt_amount(rnd, s["amount_inr"]) if s["amount_inr"] is not None else None
    prompt = prompt_for(specs, rnd)
    for attempt in range(8):
        live = [m for m in MODELS if DEAD.get(m, 0) < time.time()] or MODELS
        model = live[(rnd_seed + attempt) % len(live)]
        try:
            msgs = llm(prompt, key, base, model)
            break
        except urllib.error.HTTPError as e:
            wait = float(e.headers.get("retry-after", 20) or 20)
            if e.code == 429:
                DEAD[model] = time.time() + min(wait, 600)
            time.sleep(min(wait, 30) if e.code == 429 else 3)
        except Exception:
            time.sleep(3)
    else:
        return [], len(specs), {"api_failed": 1}
    good, why = [], {}
    for s, m in zip(specs, msgs if isinstance(msgs, list) else []):
        m = " ".join(str(m).split())
        bad = validate(s, m)
        if bad:
            why[bad] = why.get(bad, 0) + 1
            continue
        amt = s["amount_inr"]
        good.append(dict(input=m, output=dict(intent=s["intent"], sentiment=s["sentiment"], order_id=s["order_id"], product_name=s["product_name"],
                                              city=s["city"], amount_inr=amt), lang=s["_lang"], model=model))
    return good, len(specs), why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--train", type=int, default=1700)
    ap.add_argument("--val", type=int, default=220)
    ap.add_argument("--test", type=int, default=220)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--base", default=os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"))
    a = ap.parse_args()
    key = os.environ["LLM_API_KEY"]
    out = Path(a.out); out.mkdir(exist_ok=True)
    raw_path = out / "_raw.jsonl"
    rows = [json.loads(l) for l in raw_path.read_text(encoding="utf-8").splitlines()] if raw_path.exists() else []
    seen = {r["input"].lower() for r in rows}
    need = a.train + a.val + a.test
    seed, rejected = int(time.time()) % 100000, {}
    while len(rows) < need:
        todo = max(1, (need - len(rows) + 5) // a.batch + 1)
        with ThreadPoolExecutor(a.workers) as ex:
            futs = [ex.submit(worker, a.batch, key, a.base, seed + i) for i in range(min(todo, a.workers * 3))]
            seed += 1000
            for f in futs:
                good, n, why = f.result()
                for k, v in why.items():
                    rejected[k] = rejected.get(k, 0) + v
                for g in good:
                    if g["input"].lower() not in seen:
                        seen.add(g["input"].lower()); rows.append(g)
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        print(f"{len(rows)}/{need} accepted; rejects so far: {rejected}", flush=True)
    random.Random(7).shuffle(rows)
    splits = {"train": rows[:a.train], "val": rows[a.train:a.train + a.val], "test": rows[a.train + a.val:need]}
    for name, rs in splits.items():
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for i, r in enumerate(rs, 1):
                f.write(json.dumps(dict(id=f"{name}-{i:04d}", input=r["input"], output=r["output"]), ensure_ascii=False) + "\n")
    print({k: len(v) for k, v in splits.items()}, "hinglish share:", round(sum(r["lang"] == "hinglish" for r in rows[:need]) / need, 3))


if __name__ == "__main__":
    main()
