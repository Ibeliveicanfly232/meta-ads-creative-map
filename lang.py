"""Язык ролика по самому видеоряду: озвучка (faster-whisper small) и текст в кадре (RapidOCR).

Озвучка: речь ищется VAD, расшифровывается с таймингами; язык каждой фразы — detect_language Whisper
по её аудио (одна модель на весь ролик путает хук и тело на разных языках).
Текст в кадре: кадры берутся из самого ролика (360×640; кадры в data/frames 256×144 — мелко для OCR):
0–30 с раз в HEAD_STEP с (по умолчанию 2: надпись в кадре держится дольше), дальше раз в 5 с, эндкард включён. Детекция и многоязычное распознавание —
PP-OCRv6 (латиница, китайский, японский); корейский и кириллица — отдельные распознаватели PP-OCRv5
на тех же фрагментах, берётся вариант с лучшей уверенностью. Дольше всего в OCR — детекция: кадр растягивается
по меньшей стороне до Det.limit_side_len (736), это ~80% времени кадра. Проверено на 32 роликах WOS (2026-12-07):
шаг 2 с вместо 1 с — OCR в 1,7 раза быстрее, язык тот же у 32 из 32; детекция на 480 — ещё вдвое быстрее, но язык
поменялся у 2 из 32; CoreML на Mac медленнее CPU (у распознавателя каждый фрагмент своей ширины). Язык строки — по письменности
(хангыль → ko, кана → ja, ханьцзы → zh, кириллица → ru), латиница — lingua.

Результат по ролику кэшируется в data/lang/<md5>.json.

    python lang.py --manifest data/reports/wos_ios_all.json --ads 1696579885390153 2206894176708232
"""
import argparse
import json
import os
import re
import subprocess
import time
from collections import Counter

import numpy as np

W, H = 360, 640
HEAD_S, TAIL_STEP = 30, 5
HEAD_STEP = int(os.environ.get("LANG_HEAD_STEP", 2))   # шаг кадров OCR в первые 30 с; до 2026-12-07 был 1
DET_SIDE = int(os.environ.get("LANG_DET_SIDE", 736))   # меньшая сторона кадра для детекции текста
OUT_DIR = "data/lang"
MIN_LETTERS = 4          # строки короче (цифры, «Lv.», «x2») язык не определяют
LATIN = ["ENGLISH", "GERMAN", "FRENCH", "SPANISH", "PORTUGUESE", "TURKISH", "ITALIAN", "DUTCH",
         "POLISH", "INDONESIAN", "VIETNAMESE", "SWEDISH", "DANISH", "ROMANIAN", "CZECH", "MALAY"]

_RE = {
    "ko": re.compile(r"[가-힣ᄀ-ᇿ㄰-㆏]"),
    "ja": re.compile(r"[぀-ヿ]"),
    "zh": re.compile(r"[一-鿿]"),
    "ru": re.compile(r"[Ѐ-ӿ]"),
    "lat": re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-žşŞğĞıİ]"),
}


class Models:
    def __init__(self, whisper=True, ocr=True):
        self.wh = self.ocr = self.lingua = None
        from lingua import Language, LanguageDetectorBuilder
        self.lingua = LanguageDetectorBuilder.from_languages(*[getattr(Language, x) for x in LATIN]).build()
        if whisper:
            from faster_whisper import WhisperModel
            dev = os.environ.get("WHISPER_DEVICE", "cpu")
            self.wh = WhisperModel("small", device=dev, compute_type="int8" if dev == "cpu" else "float16",
                                   download_root="models/whisper")
        if ocr:
            from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
            root = os.path.abspath("models/rapidocr")
            os.makedirs(root, exist_ok=True)
            base = {"Global.model_root_dir": root, "Global.log_level": "error", "Global.use_cls": False}
            self.ocr = RapidOCR(params={**base, "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.SMALL,
                                        "Det.limit_side_len": DET_SIDE,
                                        "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.SMALL})
            self.rec_extra = {
                "ko": RapidOCR(params={**base, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.KOREAN}),
                "ru": RapidOCR(params={**base, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.CYRILLIC}),
            }


def text_lang(s, lingua):
    """Язык строки по письменности; латиница — lingua. None, если букв мало."""
    cnt = {k: len(r.findall(s)) for k, r in _RE.items()}
    if sum(cnt.values()) < MIN_LETTERS:
        return None
    if cnt["ko"]:
        return "ko"
    if cnt["ja"]:
        return "ja"
    top = max(cnt, key=cnt.get)
    if top != "lat":
        return top
    if cnt["lat"] < 8:          # одно-два коротких слова — латиница, но язык не ясен
        return "lat?"
    lg = lingua.detect_language_of(s)
    return lg.iso_code_639_1.name.lower() if lg else "lat?"


# ---------- озвучка ----------

def load_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def speech(m, path):
    a = load_audio(path)
    if not len(a):
        return []
    segs, info = m.wh.transcribe(a, vad_filter=True, multilingual=True, beam_size=1,
                                 condition_on_previous_text=False)
    out = []
    for s in segs:
        if s.no_speech_prob > 0.6 or not s.text.strip():
            continue
        # язык фразы — по письменности расшифровки (Whisper пишет фразу на её языке), латиница — lingua;
        # detect_language на коротких фразах шумит (японская фраза 1 с → ko/ru/fr), берём его только для коротких латинских
        lang, prob = text_lang(s.text, m.lingua) if m.lingua else None, 1.0
        if lang in (None, "lat?"):
            chunk = a[int(s.start * 16000):int(s.end * 16000)]
            lang, prob = info.language, info.language_probability
            if len(chunk) >= 16000:
                lang, prob, _ = m.wh.detect_language(chunk)
        out.append(dict(start=round(s.start, 1), end=round(s.end, 1), text=s.text.strip(), lang=lang,
                        prob=round(float(prob), 2), logprob=round(s.avg_logprob, 2)))
    return out


# ---------- текст в кадре ----------

def frames(path, dur):
    """Кадры 360×640: 0–30 с раз в HEAD_STEP с, дальше раз в 5 с (вместе с эндкардом)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps=1,scale={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
    for k in range(len(fr)):
        if (k < HEAD_S and k % HEAD_STEP == 0) or (k >= HEAD_S and (k - HEAD_S) % TAIL_STEP == 0):
            yield float(k), fr[k]


def ocr_frame(m, img):
    """Детекция и распознавание PP-OCRv6; каждый фрагмент с буквами ещё раз читают корейский и кириллический
    распознаватели. Многоязычная модель не знает хангыль и кириллицу и уверенно читает их как похожие знаки
    (속도증가 → 今丘吾, ВЫЖИВАНИЕ → BbIXMBAHME), поэтому низкая уверенность — не признак ошибки."""
    r = m.ocr(img)
    if r.boxes is None:
        return []
    out = []
    for box, txt, sc in zip(r.boxes, r.txts, r.scores):
        x0, y0 = np.maximum(box.min(0).astype(int) - 2, 0)
        x1, y1 = box.max(0).astype(int) + 2
        best = (txt, float(sc), "multi")
        if re.search(r"[^\W\d_]", txt):
            crop = np.ascontiguousarray(img[y0:y1, x0:x1])
            for k, eng in m.rec_extra.items():
                rr = eng(crop, use_det=False, use_cls=False, use_rec=True)
                if not rr.txts:
                    continue
                alt, asc = rr.txts[0], float(rr.scores[0])
                # другой вариант берём, только если в нём есть своя письменность и уверенность не хуже
                if len(_RE[k].findall(alt)) >= 2 and asc >= best[1] - 0.1:
                    best = (alt, asc, k)
        if best[1] >= 0.6:
            out.append(dict(text=best[0], score=round(best[1], 2), rec=best[2], y=int(y0)))
    return out


def screen_text(m, path, dur):
    res = []
    for t, img in frames(path, dur):
        for d in ocr_frame(m, img):
            d["t"] = t
            res.append(d)
    return res


# ---------- сводка ----------

# логотип игры латиницей стоит в роликах на всех языках, OCR читает его с ошибками (NHITEOUT, HITERLET),
# и lingua раскидывает эти обрывки по случайным языкам. Такие слова выбрасываем до определения языка.
BRAND = ("WHITEOUT", "SURVIVAL", "WHITEOUTSURVIVAL")
ENDCARD_S = 5.0          # эндкард: последние 5 с ролика (озвучка «скачай бесплатно» и логотип)
MIN_SPEECH_S = 3.0       # меньше 3 с речи вне эндкарда — озвучки нет
LATIN_MIN = 6            # строка латиницей короче 6 букв язык не определяет
LATIN_WINDOW = 20        # латиница в окне (хук, тело, эндкард) засчитывается от 20 букв и 2 разных строк


def strip_brand(s):
    from difflib import SequenceMatcher
    return " ".join(w for w in s.split() if max(SequenceMatcher(None, re.sub(r"\W", "", w.upper()), b).ratio()
                                                 for b in BRAND) < 0.7)


def frame_langs(items, lingua, head_step=1):
    """Язык текста по кадрам: нелатинская письменность — по символам; латиница — все строки кадра вместе, lingua.
    Возвращает Counter {язык: число букв}. Кадр первых 30 с весит head_step (сколько секунд он покрывает):
    при шаге 2 с кадров вдвое меньше, а пороги (LATIN_WINDOW) и доли считаются как при шаге 1 с."""
    c, lat_c, lat_strings = Counter(), Counter(), set()
    by_t = {}
    for d in items:
        by_t.setdefault(d["t"], []).append(d["text"])
    for t, txts in by_t.items():
        w = head_step if t < HEAD_S else 1
        lat = []
        for x in dict.fromkeys(txts):
            cnt = {k: len(r.findall(x)) for k, r in _RE.items()}
            if cnt["ko"] >= 2:
                c["ko"] += w * cnt["ko"]
            elif cnt["ja"] >= 2:
                c["ja"] += w * (cnt["ja"] + cnt["zh"])
            elif cnt["zh"] >= 2:
                c["zh"] += w * cnt["zh"]
            elif cnt["ru"] >= MIN_LETTERS:
                c["ru"] += w * cnt["ru"]
            elif cnt["lat"]:
                lat.append(strip_brand(x))
        # латиница: каждая строка голосует долями уверенности lingua (обрывки OCR дают размытую уверенность
        # и почти не влияют, нормальные фразы — почти целиком за свой язык)
        for x in lat:
            n = len(_RE["lat"].findall(x))
            if n < LATIN_MIN:
                continue
            conf = lingua.compute_language_confidence_values(x)
            if not conf or conf[0].value < 0.5:     # обрывок без явного языка (MHIOIW, HITERLET) — не голосует
                continue
            lat_strings.add(x)
            for cv in conf[:3]:
                lat_c[cv.language.iso_code_639_1.name.lower()] += w * n * cv.value
    # одна повторяющаяся строка (обрывок логотипа на каждом кадре) — не основание для языка
    if len(lat_strings) >= 2 and sum(lat_c.values()) >= LATIN_WINDOW:
        c.update(lat_c)
    # кана и ханьцзы в одном ролике — японский (кандзи без каны в отдельных строках)
    if c["ja"] and c["zh"] and c["ja"] >= 0.2 * c["zh"]:
        c["ja"] += c.pop("zh")
    return c


def shares(c, k=4, min_share=0.1):
    tot = sum(v for v in c.values() if v > 0)
    c = Counter({a: b for a, b in c.items() if tot and b / tot >= min_share})
    tot = sum(c.values())
    return {a: round(b / tot, 2) for a, b in c.most_common(k)} if tot else {}


def fix_seg(s):
    """Поправка фразы Whisper. На роликах под музыку VAD отдаёт один сегмент на весь ролик, а слов в нём —
    одна фраза эндкарда («Play Free Now», «Whiteout Survival» с 0 до 60 с). Такой сегмент (≥5 с, <1 буквы в
    секунду) ужимаем к его концу: фраза звучит там. Язык фразы с нелатинскими буквами — по письменности,
    даже если букв мало (`えぇ!?` detect_language дал sv, `廢油丸` — nn)."""
    s = dict(s)
    n = sum(ch.isalpha() for ch in s["text"])
    if s["end"] - s["start"] >= 5 and n / (s["end"] - s["start"]) < 1:
        s["start"] = round(max(s["start"], s["end"] - max(1.0, n / 8)), 1)
    cnt = {k: len(r.findall(s["text"])) for k, r in _RE.items() if k != "lat"}
    if any(cnt.values()):
        s["lang"] = "ko" if cnt.get("ko") else "ja" if cnt.get("ja") else max(cnt, key=cnt.get)
    return s


def summarize(sp, tx, dur, hook_end=None, lingua=None, head_step=1):
    """Доли языков: озвучка — по секундам речи, текст — по числу букв.
    Эндкард (последние 5 с) отдельно: там у всех роликов логотип и «скачай», это не язык самого креатива.
    Хук и тело — отдельно, если граница известна (bodies.py)."""
    sp = [fix_seg(s) for s in sp]
    end0 = dur - ENDCARD_S
    content_sp = [s for s in sp if s["start"] < end0 - 1]
    end_sp = [s for s in sp if s["start"] >= end0 - 1]
    content_tx = [d for d in tx if d["t"] < end0]
    end_tx = [d for d in tx if d["t"] >= end0]

    def sp_c(items):
        c = Counter()
        for s in items:
            if s["lang"] and s["lang"] != "lat?":
                c[s["lang"]] += s["end"] - s["start"]
        return c

    speech_s = round(sum(s["end"] - s["start"] for s in content_sp), 1)
    out = {"speech_s": speech_s,
           "speech": shares(sp_c(content_sp)) if speech_s >= MIN_SPEECH_S else {},
           "text": shares(frame_langs(content_tx, lingua, head_step)),
           "endcard_speech": shares(sp_c(end_sp)), "endcard_text": shares(frame_langs(end_tx, lingua, head_step))}
    if hook_end:
        out["hook_end"] = hook_end
        h_sp = [s for s in content_sp if s["start"] < hook_end]
        b_sp = [s for s in content_sp if s["start"] >= hook_end]
        out["hook_speech"] = shares(sp_c(h_sp))
        out["hook_text"] = shares(frame_langs([d for d in content_tx if d["t"] < hook_end], lingua, head_step))
        out["body_speech"] = shares(sp_c(b_sp))
        out["body_text"] = shares(frame_langs([d for d in content_tx if d["t"] >= hook_end], lingua, head_step))
    # итоговый язык ролика: озвучка, иначе текст в кадре, иначе озвучка эндкарда
    for src in ("speech", "text", "endcard_speech", "endcard_text"):
        if out[src]:
            out["lang"], out["lang_src"] = next(iter(out[src])), src
            break
    else:
        out["lang"], out["lang_src"] = None, None
    return out


def hook_ends(pairs_path, V):
    """Конец хука каждого ролика: самое раннее начало общего тела по парам «body» из bodies.py."""
    if not pairs_path or not os.path.exists(pairs_path):
        return {}
    h = {}
    for p in json.load(open(pairs_path))["pairs"]:
        if p["kind"] != "body":
            continue
        for i, s in ((p["x"], p["start_a"]), (p["y"], p["start_b"])):
            h[V[i]["md5"]] = min(h.get(V[i]["md5"], 99.0), s)
    return h


def run(m, v, hook_end=None, force=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    fp = f"{OUT_DIR}/{v['md5']}.json"
    if os.path.exists(fp) and not force:
        r = json.load(open(fp))
    else:
        t0 = time.time()
        sp = speech(m, v["file"]) if m.wh else []
        t1 = time.time()
        tx = screen_text(m, v["file"], v["dur"]) if m.ocr else []
        t2 = time.time()
        r = dict(md5=v["md5"], speech=sp, text=tx, sec_speech=round(t1 - t0, 1), sec_ocr=round(t2 - t1, 1),
                 ocr_cfg=dict(head_step=HEAD_STEP, det_side=DET_SIDE))
        json.dump(r, open(fp, "w"), ensure_ascii=False, indent=1)
    r["summary"] = summarize(r["speech"], r["text"], v["dur"], hook_end if hook_end and hook_end > 2.5 else None,
                             m.lingua, r.get("ocr_cfg", {}).get("head_step", 1))   # старый кэш — шаг 1 с
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--ads", nargs="*", help="только эти объявления (иначе все ролики манифеста)")
    ap.add_argument("--pairs", default="data/reports/pairs_wos_ios.json", help="для границы хука")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--brand", help="слова логотипа через запятую (не учитываются при определении языка)")
    ap.add_argument("--summary-only", action="store_true", help="только пересчитать сводку из кэша data/lang")
    ap.add_argument("--out", help="сводка по всем роликам, json")
    ap.add_argument("--cache-dir", default=OUT_DIR, help="кэш по роликам (для проб — отдельная папка)")
    a = ap.parse_args()
    OUT_DIR = a.cache_dir
    if a.brand:
        w = [x.strip().upper() for x in a.brand.split(",") if x.strip()]
        BRAND = tuple(w) + ("".join(w),)
    V = json.load(open(a.manifest))
    if a.ads:
        V = [v for v in V if set(v["ads"]) & set(a.ads)]
    he = hook_ends(a.pairs, json.load(open(a.manifest)))
    m = Models(whisper=not a.summary_only, ocr=not a.summary_only)
    res = []
    for n, v in enumerate(V, 1):
        r = run(m, v, he.get(v["md5"]), a.force)
        res.append(dict(md5=v["md5"], ads=v["ads"], **r["summary"]))
        print(f"[{n}/{len(V)}] …{v['ads'][0][-5:]} речь {r['sec_speech']}s ocr {r['sec_ocr']}s  {r['summary']}", flush=True)
    if a.out:
        json.dump(res, open(a.out, "w"), ensure_ascii=False, indent=1)
