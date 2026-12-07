"""Interface languages of the reports: English (in the code), Russian and Spanish (dictionaries in i18n/).

The English text is the key. A page calls __("English text") and gets the text in the chosen language, or the English
text itself when the dictionary has no entry. Dictionaries: i18n/<name>.<lang>.json, one pair per report script
(hooks.ru.json, hooks.es.json, board.ru.json, board.es.json). A new language = a new set of files + LANGS below.

    snippet("hooks")   -> JavaScript to put at the top of the page script (replaces __I18N__ in the template)

In the page:
    __("Creative map")                         text
    __("showing {a} of {b} bodies", {a, b})    text with values
    __("live|status")                          same English word, different meaning: the part after | is a hint,
                                               it is cut off when there is no translation
    _n(n, "body", "bodies")                    the word in the right number (Russian has three forms: the dictionary
                                               holds ["тело","тела","тел"], Spanish ["cuerpo","cuerpos"])
    <span data-t="Video language">Video language</span>      static markup: translated on load
    <b data-t-title="Sort">…</b>                             the title attribute
    LANG, LOCALE                               "en" / "ru" / "es" and the number locale ("en-US", "ru-RU", "es-ES")
    langSelect()                               the language <select>; setLang("ru") switches and reloads

The language comes from ?lang= in the address, then from localStorage, else English. Run i18n_check.py to see
which keys are missing in a dictionary.
"""
import json
import os

LANGS = ["en", "ru", "es"]
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "i18n")

JS = r"""
const I18N=__DICT__;
const LANGS=["en","ru","es"],LANG_NAME={en:"English",ru:"Русский",es:"Español"};
const LANG=(()=>{let l=new URLSearchParams(location.search).get("lang");if(!l)try{l=localStorage.getItem("intel_lang")}catch(e){}return LANGS.includes(l)?l:"en"})();
const LOCALE={en:"en-US",ru:"ru-RU",es:"es-ES"}[LANG];
document.documentElement.lang=LANG;
function __(s,v){let r=I18N[LANG]&&I18N[LANG][s];if(Array.isArray(r))r=r[0];if(r==null)r=s.split("|")[0];return v?r.replace(/\{(\w+)\}/g,(m,k)=>k in v?v[k]:m):r}
function _n(n,one,many){const f=I18N[LANG]&&I18N[LANG][one];n=Math.abs(n);
 if(!Array.isArray(f))return n===1?one:many;
 if(LANG==="ru"){const a=n%100,b=a%10;return f[a>10&&a<20?2:b===1?0:b>=2&&b<=4?1:2]}
 return n===1?f[0]:f[1]}
function setLang(l){try{localStorage.setItem("intel_lang",l)}catch(e){}const u=new URL(location.href);u.searchParams.set("lang",l);location.replace(u.href)}
function langSelect(){const s=document.createElement("select");s.id="lang";s.title=__("Interface language");
 LANGS.forEach(l=>{const o=document.createElement("option");o.value=l;o.textContent=LANG_NAME[l];o.selected=l===LANG;s.append(o)});
 s.onchange=()=>setLang(s.value);return s}
function i18nStatic(root){(root||document).querySelectorAll("[data-t]").forEach(e=>{e.textContent=__(e.getAttribute("data-t"))});
 (root||document).querySelectorAll("[data-t-title]").forEach(e=>{e.title=__(e.getAttribute("data-t-title"))});
 (root||document).querySelectorAll("[data-t-placeholder]").forEach(e=>{e.placeholder=__(e.getAttribute("data-t-placeholder"))})}
"""


def load(*names):
    """{"ru": {...}, "es": {...}} merged from the dictionaries of the given report scripts."""
    out = {}
    for lang in LANGS[1:]:
        d = {}
        for n in names:
            p = os.path.join(DIR, f"{n}.{lang}.json")
            if os.path.exists(p):
                d.update(json.load(open(p, encoding="utf-8")))
        out[lang] = d
    return out


def snippet(*names):
    return JS.replace("__DICT__", json.dumps(load(*names), ensure_ascii=False).replace("</", "<\\/"))
