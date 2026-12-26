from __future__ import annotations

import contextlib
import glob
import hashlib
import json
import os
import re
import statistics
import sys
import tempfile
import time

# Keep a deployed skill directory clean: importing the package below would
# otherwise write __pycache__/*.pyc beside the sources, leaving build artifacts
# inside the skill. Must be set BEFORE `book_to_skill` is imported.
sys.dont_write_bytecode = True
import shutil
import zipfile
from pathlib import Path

from book_to_skill.exceptions import ExtractionError

from book_to_skill.config import (
    OUTPUT_DIR,
    OUTPUT_TEXT,
    OUTPUT_META,
    WORDS_PER_TOKEN,
    CJK_CHARS_PER_TOKEN,
    SUPPORTED_EXTENSIONS,
    TEXT_EXTENSIONS,
    HTML_EXTENSIONS,
    CALIBRE_EBOOK_EXTENSIONS,
    supported_formats_message,
)
from book_to_skill.dependencies import (
    normalize_install_mode,
    prepare_dependencies,
    run_dependency_check,
)
from book_to_skill.parsers.text import read_text_file
from book_to_skill.parsers.html import extract_html_file
from book_to_skill.parsers.docx import extract_docx
from book_to_skill.parsers.rtf import extract_rtf
from book_to_skill.parsers.calibre import extract_with_ebook_convert
from book_to_skill.parsers.pdf import (
    extract_with_docling,
    extract_with_pdftotext,
    extract_with_pypdf,
    extract_with_pdfminer,
    extract_pypdf_page_records,
    looks_image_only,
    count_pages,
    count_pdf_images,
)
from book_to_skill.parsers.epub import (
    extract_with_ebooklib,
    extract_with_zipfile,
    count_epub_chapters,
    count_epub_images,
)
from book_to_skill.sanitize import sanitize_extracted_text


# Covers and decorative assets are common in prose books, so only surface the
# omission when the source contains more than five images.
_IMAGE_NOTICE_THRESHOLD = 5


def report_dropped_images(filename: str, images_dropped: int | None) -> int | None:
    """Warn when a source holds enough images that their loss matters."""
    if images_dropped is not None and images_dropped > _IMAGE_NOTICE_THRESHOLD:
        print(
            f"  [warn] {filename} contains {images_dropped} image(s); "
            "their content is not extracted",
            file=sys.stderr,
        )
    return images_dropped


# CJK codepoints: ideographs + extensions, kana, hangul, CJK punctuation, and
# fullwidth forms. These are not whitespace-delimited, so counting "words" on a
# Chinese/Japanese book collapses it to a handful of tokens; count them directly.
#
# The last range is Planes 2 and 3 (U+20000-U+3FFFF), the ideographic
# supplementary planes, taken end to end rather than enumerated block by block
# so a future extension does not silently fall through the way Extension H
# (U+31350-U+323AF) did. Nothing non-ideographic lives up here: emoji,
# mathematical alphanumerics and regional indicators are all in Plane 1, which
# this range does not touch. Classical Chinese, Cantonese, Hong Kong and
# Taiwan place/personal names, and Japanese 人名用漢字 all draw on it. Without it
# those characters fell through to the whitespace-word branch, where a
# space-less run of them counts as a single "word": the same ~1000x undercount
# #103 fixed for the BMP, one plane up.
# The Kangxi-radical range (U+2F00-U+2FDF) is included because some Chinese
# ebooks render ordinary Han characters — 网 as ⽹ (U+2F79), 大 as ⼤
# (U+2F24), 一 as ⼀ (U+2F00) — as radical forms throughout the whole text;
# without it such a book still falls through to the whitespace-word branch.
_CJK_RE = re.compile(
    r"[⼀-⿟　-〿぀-ヿ㐀-䶿一-鿿"
    r"가-힣豈-﫿＀-￯"
    r"\U00020000-\U0003FFFF]"
)


def estimate_tokens(text: str) -> int:
    """Estimate the token count of ``text`` with a deterministic heuristic.

    Latin / whitespace-delimited text is counted by words (``words /
    WORDS_PER_TOKEN`` — the project's long-standing ratio). CJK characters are
    counted directly against ``CJK_CHARS_PER_TOKEN`` because they carry little
    or no whitespace; without this a space-less Chinese/Japanese book estimates
    at a few tokens and the cost pre-flight under-reports by ~1000x. Kept
    dependency-free on purpose so the same book always yields the same number.
    """
    if not text:
        return 0
    cjk = len(_CJK_RE.findall(text))
    if not cjk:
        return int(len(text.split()) / WORDS_PER_TOKEN)
    latin_words = len(_CJK_RE.sub(" ", text).split())
    return int(latin_words / WORDS_PER_TOKEN + cjk / CJK_CHARS_PER_TOKEN)


# Explicit chapter heading: "Chapter 5", "Capítulo 5: ...", "Chapter 1. Intro".
# Also French/German/Italian/Dutch/Vietnamese chapter words (chapitre/kapitel/
# capitolo/hoofdstuk/chương), matching the ToC languages added alongside. "ch.?"
# stays last so the longer words match in full. Captures the number (bounded to
# three digits — drops years like "2025.") and whatever follows it on the line, so we
# can reject prose.
_EXPLICIT_CHAPTER = re.compile(
    r"^\s*(?:chapter|chapitre|kapitel|cap[ií]tulo|capitolo|hoofdstuk|chương|ch\.?)\s*(?:(\d{1,3})|(?P<roman>[IVXLCDMivxlcdm]{1,7}))\b(?P<rest>.*)$",
    re.IGNORECASE,
)
# A heading's number is followed by end-of-line, punctuation (“. : - —“), or a
# Capitalized title word. A lowercase continuation (“Chapter 6 explores...”,
# “Chapter 8 are relevant...”) is prose / a cross-reference, not a heading.
# The uppercase class is À-Þ so titles starting with Ü/Û (common in German, e.g. “Überblick”) are recognized.
_HEADING_TAIL = re.compile(r"^\s*$|^\s*[.:\-—–]|^\s+[A-ZÀ-Þ0-9\"“(]")
# Same tail once a Markdown/AsciiDoc marker has been stripped. A lowercase word
# there is the title ("## Chapter 1 title"), not the bare-line cross-reference
# the guard above exists to reject ("Chapter 6 explores..."). (Upstream #333)
_MARKED_LOWER_TITLE = re.compile(r"^\s+\S")

# Roman-numeral chapter heading: "I: Loomings", "II. The Carpet-Bag".
# Uppercase alone at line start is safe — no common English word is a valid
# uppercase Roman numeral.  Lowercase ("i: Loomings") is only accepted inside
# a markdown heading ("## i. introduction") to avoid false positives from
# words that happen to be valid Roman numerals ("vi: the editor" → 6).
_ROMAN_HEAD = re.compile(r"^\s*([IVXLCDM]+)\s*[:.]\s+[A-ZÀ-Þ0-9\"“(]")
_LC_MD_ROMAN = re.compile(r"^\s*#{1,6}\s+([ivxlcdm]+)\s*[:.]\s+[A-Za-zÀ-Þ\"“(]")
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

# Optional Markdown / AsciiDoc heading prefix ("## Chapter 1", "== Section").
# Stripped in _chapter_number() as a second pass so the CJK/Thai/Korean
# matchers (which already tolerate the prefix inline) are untouched. (Issue #91)
_MD_HEADING_PREFIX = re.compile(r"^(#{1,6}|={1,6})\s+")

# Chinese chapter headings. Two common styles:
#   1. explicit "第N章" / "第 3 回" / "第十二节" / "第一讲" — 第 + numeral + a
#      chapter classifier (章回卷节篇讲);
#   2. a Markdown heading led by a CJK ordinal and a separator, e.g.
#      "## 一 · 缘起" or "## 第一讲" — common in CJK ebooks and lecture notes.
# Scoped to CJK numerals, so Latin/Roman detection above is completely unaffected
# (e.g. "## 5 Setup" is still not treated as a heading here). detect_structure()
# dedupes by number, so a "##" heading and a repeated "###" sub-ordinal collapse
# to a single chapter.
_CN_NUM_VALUES = {
    "〇": 0, "零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}
_CN_NUM_UNITS = {"十": 10, "百": 100, "千": 1000}
_CN_NUM_CLASS = "〇零一二两三四五六七八九十百千"

# Kangxi-radical numerals → CJK ideograph numerals. Some Chinese ebooks
# (e.g. certain e-reader platforms) encode numerals as Kangxi radicals from
# the U+2F00 block instead of CJK unified ideographs — "第⼀章" with
# U+2F00 (⼀) rather than U+4E00 (一). NFKC does not map these, so normalize
# them explicitly before chapter detection. Only numerals that exist as
# Kangxi radicals are listed (三/四/五/六/七/九 have no radical form).
_KANGXI_NUMERAL_TRANS = {
    0x2F00: ord("一"),  # ⼀ KANGXI RADICAL ONE
    0x2F06: ord("二"),  # ⼆ KANGXI RADICAL TWO
    0x2F0B: ord("八"),  # ⼋ KANGXI RADICAL EIGHT
    0x2F17: ord("十"),  # ⼗ KANGXI RADICAL TEN
}
# Full-width Arabic digits (U+FF10–U+FF19) are common in Japanese typesetting,
# e.g. "第１章". int() already parses them (str.isdigit() is True), so only the
# regex character classes need to accept them.
_FW_DIGITS = "０-９"
_CN_CHAPTER = re.compile(rf"^\s*第\s*([0-9{_FW_DIGITS}{_CN_NUM_CLASS}]+)\s*[章回卷节篇讲]")
_MD_CN_HEADING = re.compile(rf"^#{{1,6}}\s+第?\s*([{_FW_DIGITS}{_CN_NUM_CLASS}]+)\s*[·、.:：章回卷节篇讲]")

# Thai chapter headings: "บทที่ 3", "บทที่ ๑๒", "ตอนที่ ๘๗", "ภาคที่ 2".
# Thai digits (U+0E50-U+0E59) are positional like Arabic — unlike the Chinese
# numerals above they need no unit composition, only a digit remap. Optional
# Markdown "#" prefix so "## บทที่ ๑" is recognized in converted ebooks.
_TH_DIGITS = "๐-๙"
_TH_DIGIT_MAP = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_TH_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?(?:บทที่|ตอนที่|ภาคที่|บท|ตอน|ภาค)\s*([0-9{_TH_DIGITS}]+)\b"
)

# Hindi (Devanagari) chapter headings: "अध्याय 1", "अध्याय १", "## अध्याय 2".
# अध्याय ("chapter") + a number. Devanagari digits (U+0966-U+096F) are positional
# like Arabic, so — as with Thai — only a digit remap is needed, no composition.
# Optional Markdown "#" prefix so "## अध्याय १" is recognized in converted ebooks.
# Scoped to the digit form (not word ordinals like "पहला अध्याय") and requiring a
# number keeps prose that merely uses the word अध्याय from matching.
_HI_DIGITS = "०-९"
_HI_DIGIT_MAP = str.maketrans("०१२३४५६७८९", "0123456789")
_HI_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?अध्याय\s*([0-9{_HI_DIGITS}]+)\b"
)

# Bengali chapter headings: "অধ্যায় 1", "অধ্যায় ১", "## অধ্যায় 2".
# অধ্যায় ("chapter") + a number. Bengali digits (U+09E6-U+09EF) are positional
# like the Hindi block above, so only a digit remap is needed. Optional Markdown
# "#" prefix so "## অধ্যায় ১" is recognized in converted ebooks. Requiring a
# number keeps prose that merely uses the word অধ্যায় from matching.
_BN_DIGITS = "০-৯"
_BN_DIGIT_MAP = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_BN_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?অধ্যায়\s*([0-9{_BN_DIGITS}]+)\b"
)

# Tamil chapter headings: "அத்தியாயம் 1", "அத்தியாயம் ௧", "## அத்தியாயம் 2".
# Tamil digits (U+0BE6-U+0BEF) are positional like the Devanagari/Bengali blocks
# above, so only a digit remap is needed. Requiring a number keeps prose that
# merely uses the word — or an inflected form such as "அத்தியாயத்தில்", which is a
# different stem — from matching.
_TA_DIGITS = "௦-௯"
_TA_DIGIT_MAP = str.maketrans("௦௧௨௩௪௫௬௭௮௯", "0123456789")
_TA_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?அத்தியாயம்\s*([0-9{_TA_DIGITS}]+)\b"
)

# Telugu chapter headings: "అధ్యాయము 1", "అధ్యాయం ౧", "## అధ్యాయం 2".
# The word has two common spellings sharing the stem అధ్యాయ — అధ్యాయము (formal)
# and అధ్యాయం (modern) — so both endings are matched. Telugu digits
# (U+0C66-U+0C6F) are positional, so only a digit remap is needed. Requiring the
# full word then a number keeps prose, or an inflected form such as "అధ్యాయంలో",
# from matching.
_TE_DIGITS = "౦-౯"
_TE_DIGIT_MAP = str.maketrans("౦౧౨౩౪౫౬౭౮౯", "0123456789")
_TE_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?అధ్యాయ(?:ము|ం)\s*([0-9{_TE_DIGITS}]+)\b"
)

# Punjabi (Gurmukhi) chapter headings: "ਕਾਂਡ 1", "ਅਧਿਆਇ ੧", "## ਕਾਂਡ 2".
# Punjabi uses two words for "chapter" — ਕਾਂਡ (usual in books) and ਅਧਿਆਇ — so
# both are matched. ਅਧਿਆਇ resembles Devanagari अध्याय, but the scripts are
# disjoint (Gurmukhi U+0A00-U+0A7F, Devanagari U+0900-U+097F), so neither
# pattern can see the other's text. Gurmukhi digits (U+0A66-U+0A6F) are
# positional, so only a digit remap is needed. Requiring a number right after
# the word keeps prose from matching, whether it takes a postposition
# ("ਕਾਂਡ ਵਿੱਚ") or inflects ("ਕਾਂਡਾਂ").
_PA_DIGITS = "੦-੯"
_PA_DIGIT_MAP = str.maketrans("੦੧੨੩੪੫੬੭੮੯", "0123456789")
_PA_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?(?:ਕਾਂਡ|ਅਧਿਆਇ)\s*([0-9{_PA_DIGITS}]+)\b"
)

# Sinhala chapter headings: "පරිච්ඡේදය 1", "අධ්‍යාය ෨", "## පරිච්ඡේදය 2".
# Two words are used: පරිච්ඡේදය and the Sanskrit loan අධ්‍යාය. Grouped next to
# Tamil as the other Sri Lankan script. Modern Sinhala prints numbers with ASCII
# digits; the Lith digits (U+0DE6-U+0DEF) are included for historical texts,
# remapped like the other Indic blocks.
#
# The joiner in අධ්‍යාය is matched optionally, and that is deliberate: the word
# carries a ZERO WIDTH JOINER inside its ධ්‍ය conjunct, but
# sanitize_extracted_text() strips U+200D before detect_structure() ever runs, so
# the spelling that reaches this pattern has no joiner even though every real
# source file has one. "\u200d?" matches both, which keeps the pattern working
# for callers that reach _chapter_number() without sanitizing first.
#
# අධ්‍යාය shares its transliteration with Devanagari अध्याय, Gujarati અધ્યાય and
# Gurmukhi ਅਧਿਆਇ, but Sinhala occupies U+0D80-U+0DFF and none of those blocks
# overlap it, so the matchers cannot see each other's text. Requiring a number
# keeps prose that merely inflects a word ("පරිච්ඡේදයේ", "අධ්‍යායේ") from matching.
_SI_DIGITS = "෦-෯"
_SI_DIGIT_MAP = str.maketrans("෦෧෨෩෪෫෬෭෮෯", "0123456789")
_SI_CHAPTER = re.compile(
    rf"^\s*(?:#{{1,6}}\s+)?(?:පරිච්ඡේදය|අධ්\u200d?යාය)\s*([0-9{_SI_DIGITS}]+)\b"
)

# Russian (Cyrillic) chapter headings: "Глава 1", "ГЛАВА 12", "## Глава 2".
# Requiring whitespace then a number keeps prose forms from matching.
_RU_CHAPTER = re.compile(r"^\s*(?:#{1,6}\s+)?глава\s+([0-9]+)\b", re.IGNORECASE)

# Greek chapter headings: "Κεφάλαιο 1", "ΚΕΦΑΛΑΙΟ 12", "## Κεφάλαιο 2".
# Greek uses ordinary Arabic digits, so — like the Russian block above — no digit
# remap is needed. The fourth letter is written [άα] because all-caps Greek drops
# the accent ("ΚΕΦΑΛΑΙΟ" carries a plain Α, not Ά) and case folding alone does not
# bridge Ά↔Α. Requiring whitespace then a number keeps prose that merely uses the
# word (it also means "capital", as in "Το κεφάλαιο αυτό…") from matching.
_EL_CHAPTER = re.compile(r"^\s*(?:#{1,6}\s+)?κεφ[άα]λαιο\s+([0-9]+)\b", re.IGNORECASE)

# Hebrew chapter headings: "פרק 1", "פרק 12", "## פרק 2".
# פרק ("chapter") + an Arabic-digit number. Hebrew is unicameral, so neither case
# folding nor a digit remap is needed, and right-to-left display does not matter:
# the regex reads the logical order stored in the file, and
# sanitize_extracted_text() strips bidi wrappers before detect_structure() runs.
# Requiring whitespace then a number keeps prose from matching — the word also
# means "joint", and the prefixed and plural forms ("בפרק", "פרקים") are not
# followed by a number. Gematria numbering ("פרק א") is a separate letter-to-
# number mapping and is deliberately not handled.
_HE_CHAPTER = re.compile(r"^\s*(?:#{1,6}\s+)?פרק\s+([0-9]+)\b")

# Armenian chapter headings: "Գլուխ 1", "ԳԼՈՒԽ 12", "## Գլուխ 2".
# "Գլուխ" ("chapter") + a number, with ordinary Arabic digits so no remap is
# needed. Armenian is bicameral and — unlike Greek above — its case mapping
# round-trips exactly ("Գլուխ".upper() == "ԳԼՈՒԽ" letter for letter), so plain
# re.IGNORECASE is enough and no letter class is required. The word also means
# "head", so requiring *whitespace* then a number does the guarding: an
# inflected form elides the ու stem vowel ("գլխում") and so shares no prefix,
# and the plural keeps the word intact, which is why \s+ matters — it stops
# "Գլուխներ 5" ("chapters 5") from reading as chapter 5.
_HY_CHAPTER = re.compile(r"^\s*(?:#{1,6}\s+)?գլուխ\s+([0-9]+)\b", re.IGNORECASE)

# Georgian chapter headings: "თავი 1", "ᲗᲐᲕᲘ 12", "## თავი 2" (upstream #325).
# Mtavruli capitals (U+1C90-U+1CBF) pair with Mkhedruli under re.IGNORECASE.
# Requiring whitespace then a number keeps inflected ("თავში") and plural
# ("თავები 5") forms out.
_KA_CHAPTER = re.compile(r"^\s*(?:#{1,6}\s+)?თავი\s+([0-9]+)\b", re.IGNORECASE)

# Korean chapter headings: "제1장 총칙", "## 제4장 근로시간과 휴식", "제6장의2 …".
# 제 + Arabic numeral + a classifier (장 chapter / 편 part / 절 section / 관
# subsection), with an optional "의N" branch suffix that Korean statutes use for
# inserted chapters (제6장의2). Modern Korean numbers chapters with Arabic digits,
# so unlike the Chinese branch no numeral composition is needed. Optional Markdown
# "#" prefix so "## 제1장" is recognized in converted ebooks.
#
# The trailing group is the Korean analogue of _HEADING_TAIL: Korean has no letter
# case, so the existing "capitalized title word" test does not transfer.
# Requiring end-of-line, punctuation, or whitespace-then-content is what separates
# a heading from a prose cross-reference, because Korean particles attach directly
# to the noun ("제5장에서", "제2장의") with no intervening space.
_KO_CHAPTER = re.compile(
    r"^\s*(?:#{1,6}\s+)?제\s*([0-9]+)\s*[장편절관](?:\s*의\s*[0-9]+)?(?:\s*$|[.:\-]|\s+\S)"
)

# Persian chapter headings: "فصل ۱", "فصل اول", "بخش ۲: مفاهیم",
# "فصل بیست و یکم", "فصل سی و چهارمخداحافظ…" (PDF glue on long forms).
# Labels are فصل / بخش. Digits may be ASCII, Persian (U+06F0–U+06F9), or
# Arabic-Indic (U+0660–U+0669); int() parses all three. Word numerals use a
# small ordinal map (1–34) with longest-prefix matching so compounds
# ("بیست و یکم") and teens ("یازدهم") stay maintainable. Markdown "#" prefixes
# are handled by the second pass in `_chapter_number` (Issue #91).
#
# Trailing rules (Persian has no letter case for a Latin-style `_HEADING_TAIL`):
#   - digits: EOL / punctuation / spaced title (Korean-style);
#   - short word ordinals 1–10: require a separator (space, punct, ZWNJ, or EOL)
#     so "فصل اولویت‌ها" / "فصل اولیه" are not read as chapter 1;
#   - teens and compounds: also allow a glued title letter — PDF extractors
#     often drop the space, and a long ordinal is not a plausible word prefix.
_FA_DIGITS = "۰-۹٠-٩"  # Persian then Arabic-Indic
_FA_ONES = (
    "اول", "دوم", "سوم", "چهارم", "پنجم", "ششم", "هفتم", "هشتم", "نهم", "دهم",
)
# Ones used after "بیست و" / "سی و" (یکم, not اول).
_FA_COMPOUND_ONES = (
    "یکم", "دوم", "سوم", "چهارم", "پنجم", "ششم", "هفتم", "هشتم", "نهم",
)
_FA_TEENS = (
    "یازدهم", "دوازدهم", "سیزدهم", "چهاردهم", "پانزدهم",
    "شانزدهم", "هفدهم", "هجدهم", "نوزدهم",
)
# Arabic chapter headings: "الفصل 1", "الفصل ١", "الفصل الأول", "الباب الثالث",
# "باب ٢" (upstream #346). Arabic reuses the Persian matcher: both share the
# script and the chapter word فصل. Arabic adds the definite article ال and باب.
# Spelling variants (أ/إ/آ as ا, ى as ي) are folded by _AR_FOLD, codepoint for
# codepoint; no Persian ordinal key contains those letters, and Persian ی
# (U+06CC) differs from Arabic ي (U+064A). Ceiling: digits 1-99, ordinals 1-20;
# fully vocalized headings (harakat) are not handled.
_AR_ONES = (
    "الاول", "الثاني", "الثالث", "الرابع", "الخامس",
    "السادس", "السابع", "الثامن", "التاسع", "العاشر",
)
# 11-19 reuse the ones + عشر, except that 11 is الحادي, not الاول.
_AR_TEEN_ONES = ("الحادي",) + _AR_ONES[1:9]
_AR_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي"})

# 1-10 in either language are short enough to prefix an ordinary word, so
# these require a separator after them.
_FA_ONES_SET = frozenset(_FA_ONES + _AR_ONES)
# After a short (1–10) word ordinal: end, whitespace, punctuation, or ZWNJ.
_FA_SHORT_ORDINAL_TAIL = re.compile(r"^(?:$|\s|[.:\-—–：]|\u200c)")


def _fa_ordinal_map() -> dict[str, int]:
    """Persian ordinals 1–34 and Arabic ordinals 1–20, with spelling variants."""
    m: dict[str, int] = {}
    for i, w in enumerate(_FA_ONES, 1):
        m[w] = i
    for i, w in enumerate(_FA_TEENS, 11):
        m[w] = i
    m["هیجدهم"] = 18  # common alternate spelling of هجدهم
    # Fused "بیستم" only — "بیست ام" / "بیست‌ام" are not common spellings
    # (unlike "سی ام" / "سی‌ام" for 30), so they stay unmapped on purpose.
    m["بیستم"] = 20
    m["سی ام"] = 30
    m["سی‌ام"] = 30  # ZWNJ spelling common in Persian typography
    for i, w in enumerate(_FA_COMPOUND_ONES, 1):
        m[f"بیست و {w}"] = 20 + i
        m[f"سی و {w}"] = 30 + i
    # Arabic ordinals 1-20, in the folded spelling _AR_FOLD produces.
    for i, w in enumerate(_AR_ONES, 1):
        m[w] = i
    for i, w in enumerate(_AR_TEEN_ONES, 11):
        m[f"{w} عشر"] = i
    m["العشرون"] = 20
    m["العشرين"] = 20  # oblique form, equally common in headings
    # Sanitization removes ZWNJ before detection; preserve the same ordinal
    # mapping for that spelling without restoring invisible characters.
    for key, value in list(m.items()):
        m.setdefault(key.replace("\u200c", ""), value)
    return m


_FA_ORDINALS = _fa_ordinal_map()
_FA_STRIPPED_ORDINAL_KEYS = {
    key.replace("\u200c", "") for key in _FA_ORDINALS if "\u200c" in key
}
# Longest first so "چهاردهم" wins over "چهارم", "بیست و یکم" over nothing shorter.
_FA_ORDINAL_KEYS = sorted(_FA_ORDINALS, key=len, reverse=True)
_FA_LABEL_REST = re.compile(r"^\s*(?:ال)?(?:فصل|بخش|باب)\s+(.*)$")
_FA_DIGIT_HEAD = re.compile(rf"^([0-9{_FA_DIGITS}]+)(.*)$")
# Digit form: same idea as the Korean trailing guard (no Latin case to lean on).
_FA_DIGIT_TAIL = re.compile(r"^(?:\s*$|[.:\-—–：]|\s+\S)")


def _fa_chapter_number(s: str) -> int | None:
    """Return a Persian chapter number (1–99 digits / 1–34 words) or None."""
    m = _FA_LABEL_REST.match(s)
    if not m:
        return None
    rest = m.group(1)
    dm = _FA_DIGIT_HEAD.match(rest)
    if dm:
        n = int(dm.group(1))
        if 1 <= n <= 99 and _FA_DIGIT_TAIL.match(dm.group(2)) is not None:
            return n
        return None
    rest = rest.translate(_AR_FOLD)
    for key in _FA_ORDINAL_KEYS:
        if not rest.startswith(key):
            continue
        tail = rest[len(key):]
        # Stripped spellings can prefix ordinary words, just like short 1–10
        # ordinals. Other existing teens/compounds retain PDF-glued titles.
        if (key in _FA_ONES_SET or key in _FA_STRIPPED_ORDINAL_KEYS) and _FA_SHORT_ORDINAL_TAIL.match(tail) is None:
            return None
        return _FA_ORDINALS[key]
    return None


# Table-of-contents header lines across common languages. Anchored to a whole
# line (^\s*X\s*$) so an inline "the contents of this chapter" never matches.
_TOC_HEADERS = (
    "table of contents", "contents", "índice", "sumário",   # EN / ES / PT
    "sumario",                                              # PT (no accent — OCR / accent-stripped, like indice below)
    "table des matières",                                   # French
    "inhaltsverzeichnis",                                   # German
    "indice", "sommario",                                   # Italian (no accent — distinct from índice above)
    "inhoudsopgave",                                        # Dutch
)
_TOC_CJK_PATTERN = r"目[ \t\u3000]*(?:录|錄|次)"
# Still anchored to a whole line so an inline "the contents of this chapter"
# never matches, but the header may carry markup: an ATX/AsciiDoc marker
# ("## Contents", "== Contents"), emphasis wrappers ("**Contents**"), and a
# trailing colon. A bare "^\s*X\s*$" missed every Markdown document, because
# Markdown writes its ToC heading as "## Table of Contents" -- the same blind
# spot #91/#92 fixed for chapter headings, which left this sibling pattern
# behind. Adopted from upstream PR #126 (virgiliojr94/book-to-skill) and
# extended to the fullwidth colon and ideographic space, which the CJK
# alternative above needs.
_TOC_PATTERN = re.compile(
    r"^[ \t　]*"                                            # leading indent
    r"(?:[#=]{1,6}[ \t]*)?"                                     # "## " / "== "
    r"(?:\*\*|__|\*|_)?[ \t]*"                                  # opening emphasis
    r"(?:"
    + "|".join([*(re.escape(h) for h in _TOC_HEADERS), _TOC_CJK_PATTERN])
    + r")"
    r"[ \t]*(?:\*\*|__|\*|_)?"                                  # closing emphasis
    # The trailing class has to include \r: on Windows the extracted text keeps
    # CRLF, and `$` in MULTILINE matches before the \n, not before the \r. The
    # old `\s*$` covered that by accident; upstream PR #126's `[ \t]*$` does not,
    # so porting it verbatim would have silently stopped detecting every ToC on
    # this fork's primary platform.
    r"[ \t　\r]*[:：]?[ \t　\r]*$",                    # optional colon
    re.IGNORECASE | re.MULTILINE,
)

# ATX-style heading: "# Title", "## Section", AsciiDoc "= Title", "== Section".
# The required space after the marker distinguishes an AsciiDoc "== X" from a
# reStructuredText underline "=====" (no space) — the latter is intentionally
# ignored (RST underline headings are out of scope).
_ATX_HEADING = re.compile(r"^(#{1,6}|={1,6})\s+(.+?)\s*#*$")
# Setext/RST underline: a full line of "=" (level 1) or "-" (level 2), length
# >= 2. Marks the line directly above it as a heading title.
_SETEXT_UNDERLINE = re.compile(r"^(={2,}|-{2,})$")


# Opening or closing line of a fenced code block: three or more backticks or
# tildes. The captured marker lets the closer be matched to its opener.
_CODE_FENCE = re.compile(r"^(`{3,}|~{3,})")


def _closed_fence_line_numbers(lines: list[str]) -> set[int]:
    """Line indices inside a fenced code block that is actually CLOSED.

    A fence that never closes is treated as ordinary text rather than swallowing
    everything after it. Extraction routinely loses a closing fence, and a book
    about Markdown can simply contain a stray one — and the old live-toggling
    scan then dropped every heading from that point to the end of the document.
    Counting a handful of code lines as prose is a far cheaper mistake than
    losing most of a book's structure.

    Per CommonMark, a closer must use the same character, be at least as long
    as its opener, and have no trailing info string. A longer fence can then
    safely contain examples of shorter fences without exposing sample headings.
    """
    inside: set[int] = set()
    opener: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        match = _CODE_FENCE.match(stripped)
        if not match:
            continue
        marker = match.group(1)
        if opener is None:
            opener = (marker, index)
        elif (
            marker[0] == opener[0][0]
            and len(marker) >= len(opener[0])
            and not stripped[match.end():]
        ):
            # Include both fence marker lines themselves.
            inside.update(range(opener[1], index + 1))
            opener = None
    return inside


# A numbered heading is a chapter when the numbering is systematic AND the
# sections carry a chapter's worth of text. Both are required, because neither
# separates the two shapes alone: a three-step tutorial is also systematic and
# also ascends from 1, while a single long section is not a numbering scheme.
# Measured medians of body text per section: tutorial steps ~20 chars, doc
# sections ~500, paper sections ~2,000, real book chapters ~5,000. The floor
# sits an order of magnitude below the smallest real chapter seen and an order
# above the largest tutorial step.
_MIN_NUMBERED_TITLES = 3
_MIN_NUMBERED_BODY_CHARS = 200


_PERIOD_TAIL = re.compile(r"^\s*\.[)\"'”’\]]*(\s|$)")

_TAIL_WORD = re.compile(r"[^\s]*[0-9A-Za-z][^\s]*")

_TITLE_TAIL_MAX_WORDS = 8

_SENTENCE_END = re.compile(r"[.!?…:;\"'”’)\]]\s*$")

_FRONT_MATTER_HEADERS = (
    "preface",
    "foreword",
    "acknowledgements",
    "acknowledgments",
    "dedication",
    "copyright",
    "epigraph",
    "prologue",
)

_BACK_MATTER_HEADERS = (
    "bibliography",
    "references",
    "works cited",
    "further reading",
    "index",
    "glossary",
    "notes",
    "endnotes",
    "footnotes",
    "colophon",
    "about the author",
    "about the authors",
)

_NON_CHAPTER_HEADERS = frozenset((*_FRONT_MATTER_HEADERS, *_BACK_MATTER_HEADERS))

_NON_CHAPTER_PREFIX = re.compile(r"^(?:appendix|appendices)\b", re.IGNORECASE)

_PART_HEADER = re.compile(r"^part\s+(\d+|[ivxlcdm]+)\b", re.IGNORECASE)

def _is_non_chapter_section(title: str) -> bool:
    """Return whether *title* is conventional book framing, not a chapter."""
    normalized = title.strip()
    return (
        normalized.casefold() in _NON_CHAPTER_HEADERS
        or bool(_TOC_PATTERN.fullmatch(normalized))
        or bool(_NON_CHAPTER_PREFIX.match(normalized))
        or bool(_PART_HEADER.match(normalized))
    )

def _is_prose_period_tail(tail: str, prev_line: str | None) -> bool:
    """True when a period tail is a wrapped sentence, not a title.

    The context decides first: a line that stands on its own (nothing above it,
    or the line above ends a sentence) keeps its heading. When the paragraph
    continues into the line, the tail must read like a title — a bare
    "Chapter 6." and a clause of more than `_TITLE_TAIL_MAX_WORDS` words are the
    sentence that wrapped. (Issue #237)
    """
    if not _PERIOD_TAIL.match(tail):
        return False
    if not prev_line or _SENTENCE_END.search(prev_line):
        return False
    words = _TAIL_WORD.findall(tail)
    return not words or len(words) > _TITLE_TAIL_MAX_WORDS

def _numbered_titles_are_structural(
    entries: list[tuple[str, int, str]], heading_lines: list[int], lines: list[str]
) -> bool:
    """Decide whether digit-led titles at one depth are chapters or list items.

    Deliberately not based on the numbers themselves. An ascending run starting
    at 1 describes "Step 1 / Step 2 / Step 3" as accurately as it describes a
    paper's sections, and requiring the run to be unbroken would throw away a
    whole book when extraction drops one heading, a chapter list that starts at
    0, or a multi-source corpus where the numbering restarts.
    """
    if len(entries) < _MIN_NUMBERED_TITLES:
        return False
    ordered = sorted(heading_lines)
    bodies = []
    for _, index, _ in entries:
        after = [ln for ln in ordered if ln > index]
        end = after[0] if after else len(lines)
        bodies.append(sum(len(ln) for ln in lines[index + 1:end]))
    return statistics.median(bodies) >= _MIN_NUMBERED_BODY_CHARS


def _structural_chapter_headings(text: str) -> list[str]:
    """Return chapter-like structural headings in Markdown/AsciiDoc/RST sources.

    Recognizes ATX headings ("# Title", "== Section") and setext/RST underline
    headings (a title line directly above a row of "=" or "-"). Groups distinct
    (case-normalized) titles by depth and returns the count at the shallowest
    depth with >= 2 distinct titles — this selects the real chapter level in the
    common "# Book Title / ## Chapter" layout where the top level appears once.

    Guards against false positives: headings inside fenced code blocks are
    skipped; an ATX title starting with a bare digit ("## 5 Setup") or made only
    of punctuation ("=====" table borders) is rejected; a setext underline counts
    only when it sits directly under a non-blank title line at least as long as
    the underline (so thematic breaks, table borders, and front-matter "---" do
    not match).
    """
    lines = text.splitlines()
    # Map normalized titles to their original representation. Dict insertion
    # order makes the returned sample match the source order while preserving
    # the previous case-insensitive de-duplication behavior.
    levels: dict[int, dict[str, str]] = {}
    # Digit-led titles are held back and judged per depth at the end (see
    # _numbered_titles_are_structural): "## 1. Introduction" and "## 5 Setup"
    # are the same string shape, so the line alone cannot decide.
    numbered: dict[int, list[tuple[str, int, str]]] = {}
    heading_lines: list[int] = []
    fenced = _closed_fence_line_numbers(lines)
    prev = ""  # previous non-fence line (stripped); a setext title candidate
    for index, line in enumerate(lines):
        if index in fenced:
            prev = ""
            continue
        s = line.strip()
        # Setext/RST underline: "=" (level 1) or "-" (level 2) directly under a
        # title line at least as long as the underline.
        if (
            _SETEXT_UNDERLINE.match(s)
            and prev
            and not _SETEXT_UNDERLINE.match(prev)
            and len(s) >= len(prev)
            # A title made only of punctuation is never a chapter. Two thematic
            # breaks in a row ("***" over "---"), an ASCII box rule, a row of
            # dots, or a table border sitting above an underline all reach this
            # point. The ATX branch below already rejects them with the same
            # test; the setext branch had no equivalent, so the identical string
            # counted as a heading here and not there.
            and re.search(r"\w", prev)
        ):
            depth = 1 if s[0] == "=" else 2
            heading_lines.append(index)
            if not _is_non_chapter_section(prev):
                levels.setdefault(depth, {}).setdefault(prev.casefold(), prev)
            prev = ""
            continue
        # ATX heading ("# Title", "== Section").
        m = _ATX_HEADING.match(s)
        if m:
            title = m.group(2).strip().lower()
            depth = len(m.group(1))
            # Reject empty and all-punctuation ("=====" table-border) titles.
            if title and re.search(r"\w", title):
                heading_lines.append(index)
                if not _is_non_chapter_section(title):
                    if title[0].isdigit():
                        numbered.setdefault(depth, []).append((title, index, s))
                    else:
                        levels.setdefault(depth, {}).setdefault(title, s)
            # An ATX heading line is not a setext title for the next line.
            prev = ""
            continue
        prev = s
    for depth, entries in numbered.items():
        if _numbered_titles_are_structural(entries, heading_lines, lines):
            level = levels.setdefault(depth, {})
            for title, _, sample in entries:
                level.setdefault(title, sample)
    if not levels:
        return []
    for depth in sorted(levels):
        if len(levels[depth]) >= 2:
            return list(levels[depth].values())
    # No level has >= 2 distinct headings: a thin doc (e.g. one heading per
    # level). Count them all — this path runs only as a fallback when numeric
    # chapter detection already found zero, so it cannot inflate real books.
    return [
        title
        for depth in sorted(levels)
        for title in levels[depth].values()
    ]

def _structural_chapter_count(text: str) -> int:
    """Count chapter-like structural headings in Markdown/AsciiDoc/RST sources."""
    return len(_structural_chapter_headings(text))


def _cn_numeral_to_int(s: str) -> int | None:
    """Parse a Chinese (or ASCII-digit) chapter numeral into an int (1..999)."""
    if s.isdigit():
        n = int(s)
        return n if 1 <= n <= 999 else None
    section = current = 0
    for ch in s:
        if ch in _CN_NUM_VALUES:
            current = _CN_NUM_VALUES[ch]
        elif ch in _CN_NUM_UNITS:
            section += (current or 1) * _CN_NUM_UNITS[ch]
            current = 0
        else:
            return None
    total = section + current
    return total if 1 <= total <= 999 else None


def _int_to_roman(n: int) -> str:
    table = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
             (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
             (5, "V"), (4, "IV"), (1, "I")]
    out = []
    for val, sym in table:
        while n >= val:
            out.append(sym)
            n -= val
    return "".join(out)


def _roman_to_int(s: str) -> int | None:
    """Convert a Roman numeral to int, returning None if it isn't canonical."""
    s = s.upper()
    total = prev = 0
    for ch in reversed(s):
        v = _ROMAN_VALUES.get(ch)
        if v is None:
            return None
        total += -v if v < prev else v
        prev = max(prev, v)
    if total == 0 or total > 200:
        return None
    # Reject non-canonical forms ("IIII", "VV") by round-tripping.
    return total if _int_to_roman(total) == s else None


def _match_chapter_number(
    line: str, prev_line: str | None = None, heading_marked: bool = False
) -> int | None:
    """Return the chapter number if the line is a genuine chapter heading,
    with no Markdown/AsciiDoc heading prefix (the caller strips it first).

    `prev_line` is the line directly above (None when it is blank or inside a
    fenced block); it is consulted only for a bare period tail. `heading_marked`
    says the line carried an explicit "#"/"==" prefix before it was stripped —
    an explicit heading is trusted as it stands, so "## Chapter 4. References
    are indicated by the `&` symbol…" keeps counting, including a sentence-case
    title such as "## Chapter 1 title". The same lowercase tail on a bare line
    stays prose. (Issue #237)
    """
    # Normalize Kangxi-radical numerals (⼀⼆⼋⼗) to ideographs so Chinese
    # ebooks that encode chapter numbers in the U+2F00 block are detected.
    s = line.strip().translate(_KANGXI_NUMERAL_TRANS)

    if len(s) > 80:
        return None

    # Plain numbered chapter headings used by many technical books,
    # e.g. "1  Introduction" or "12  Advanced Topics".
    #
    # Require at least two spaces after the chapter number. This avoids
    # treating ordinary numbered list items such as "1. Item" as chapters.
    #
    # A unified-diff hunk line starts with exactly that shape
    # ("1  + use crate::trpl::StreamExt;", "12  - use std::io::prelude::*;").
    # Its first non-space character is the diff marker, which no chapter title
    # starts with, so the marker decides. Fenced blocks are skipped by the
    # caller; this covers code that arrives without fences. (Issue #237)
    plain = re.match(r"^([1-9]\d{0,2})\s{2,}(\S)", s)
    if plain and plain.group(2) not in "+-":
        return int(plain.group(1))

    m = _EXPLICIT_CHAPTER.match(s)
    if m and (
        _HEADING_TAIL.match(m.group("rest"))
        or (heading_marked and _MARKED_LOWER_TITLE.match(m.group("rest")))
    ):
        if not heading_marked and _is_prose_period_tail(m.group("rest"), prev_line):
            return None
        if m.group(1):
            return int(m.group(1))
        return _roman_to_int(m.group("roman").upper())

    rm = _ROMAN_HEAD.match(s) or _LC_MD_ROMAN.match(s)
    if rm:
        return _roman_to_int(rm.group(1))

    cm = _CN_CHAPTER.match(s) or _MD_CN_HEADING.match(s)
    if cm:
        return _cn_numeral_to_int(cm.group(1))

    tm = _TH_CHAPTER.match(s)
    if tm:
        return int(tm.group(1).translate(_TH_DIGIT_MAP))

    hm = _HI_CHAPTER.match(s)
    if hm:
        return int(hm.group(1).translate(_HI_DIGIT_MAP))

    bm = _BN_CHAPTER.match(s)
    if bm:
        return int(bm.group(1).translate(_BN_DIGIT_MAP))
    tam = _TA_CHAPTER.match(s)
    if tam:
        return int(tam.group(1).translate(_TA_DIGIT_MAP))
    tem = _TE_CHAPTER.match(s)
    if tem:
        return int(tem.group(1).translate(_TE_DIGIT_MAP))
    pam = _PA_CHAPTER.match(s)
    if pam:
        return int(pam.group(1).translate(_PA_DIGIT_MAP))
    sim = _SI_CHAPTER.match(s)
    if sim:
        return int(sim.group(1).translate(_SI_DIGIT_MAP))
    rum = _RU_CHAPTER.match(s)
    if rum:
        return int(rum.group(1))
    elm = _EL_CHAPTER.match(s)
    if elm:
        return int(elm.group(1))
    hem = _HE_CHAPTER.match(s)
    if hem:
        return int(hem.group(1))
    hym = _HY_CHAPTER.match(s)
    if hym:
        return int(hym.group(1))
    kam = _KA_CHAPTER.match(s)
    if kam:
        return int(kam.group(1))

    km = _KO_CHAPTER.match(s)
    if km:
        return int(km.group(1))

    fa = _fa_chapter_number(s)
    if fa is not None:
        return fa

    return None


def _chapter_number(line: str, prev_line: str | None = None) -> int | None:
    """Return the chapter number if the line is a genuine chapter heading.

    `prev_line` is the line directly above (None when it is blank or inside a
    fenced block); see `_match_chapter_number` for how it is used.

    Handles Arabic ("Chapter 5", "Capítulo 5: ..."), Roman-numeral
    ("I: Loomings", "## i. introduction", "II. The Carpet-Bag"),
    Chinese ("第三章 …", "## 一 · …", "## 第一讲"), Thai ("บทที่ 3",
    "## บทที่ ๑"), Hindi ("अध्याय 1", "अध्याय १", "## अध्याय 2"),
    Bengali ("অধ্যায় 1", "অধ্যায় ১", "## অধ্যায় 2"),
    Tamil ("அத்தியாயம் 1", "அத்தியாயம் ௧", "## அத்தியாயம் 2"),
    Telugu ("అధ్యాయము 1", "అధ్యాయం ౧", "## అధ్యాయం 2"),
    Kannada ("ಅಧ್ಯಾಯ 1", "ಅಧ್ಯಾಯ ೧", "## ಅಧ್ಯಾಯ 2"),
    Punjabi ("ਕਾਂਡ 1", "ਅਧਿਆਇ ੧", "## ਕਾਂਡ 2"),
    Sinhala ("පරිච්ඡේදය 1", "අධ්‍යාය ෨", "## පරිච්ඡේදය 2"),
    Russian ("Глава 1", "ГЛАВА 12", "## Глава 2"),
    Greek ("Κεφάλαιο 1", "ΚΕΦΑΛΑΙΟ 12", "## Κεφάλαιο 2"),
    Hebrew ("פרק 1", "פרק 12", "## פרק 2"),
    Armenian ("Գլուխ 1", "ԳԼՈՒԽ 12", "## Գլուխ 2"),
    Georgian ("თავი 1", "ᲗᲐᲕᲘ 12", "## თავი 2"),
    Korean ("제1장 총칙", "## 제4장 근로시간과 휴식"), and
    Persian ("فصل ۱", "فصل اول", "فصل بیست و یکم", "بخش ۲: مفاهیم",
    "## فصل ۱: مقدمه", PDF-glued "فصل سی و چهارمخداحافظ…"),
    Arabic ("الفصل ١", "الفصل الأول", "الباب الثالث", "باب ٢") heading styles — each
    optionally preceded by a Markdown/AsciiDoc heading marker
    ("## Chapter 1" is a chapter heading just like "Chapter 1").
    """
    match = _match_chapter_number(line, prev_line)
    if match is not None:
        return match
    # Second pass: a Markdown/AsciiDoc heading prefix ("## Chapter 1",
    # "== Section") hides the heading from the matchers above — the CJK
    # matchers tolerate the prefix inline but the Latin/Thai/Korean ones anchor
    # on the line start. Strip the prefix and retry so --mode technical
    # (Docling emits headings as Markdown) detects the same chapters as
    # plain-text extraction. (Issue #91)
    #
    # No previous line is passed and the line is marked as heading-marked: an
    # explicit "#"/"==" prefix is a structural claim, so a period tail there
    # ("## Chapter 6. Enums", "## Chapter 4. References are indicated by…") is
    # trusted as written.
    s = line.strip()
    md = _MD_HEADING_PREFIX.match(s)
    if md:
        return _match_chapter_number(s[md.end():], heading_marked=True)
    return None


def detect_structure(text: str) -> dict:
    """Detect chapter count and table of contents presence.

    Scans the whole text (not just the head) and counts DISTINCT chapter numbers
    from explicit "Chapter N"/"Capítulo N" headings, rejecting prose
    cross-references and numbered list items. Counting distinct numbers means a
    ToC entry and its body heading are not double-counted.

    Lines inside closed code fences are skipped, the same guard
    `_structural_chapter_count()` uses: a sample holding a diff
    ("1  + use crate::trpl::StreamExt;") otherwise matched the numeric scan and
    the count built from code lines won over the structural count. A period
    tail is judged against the line above it so a wrapped cross-reference
    ("...as we cover in / Chapter 6. Closures create types...") is not counted
    while a heading on its own line still is. (Issue #237)
    """
    lines = text.splitlines()
    fenced = _closed_fence_line_numbers(lines)

    headings = []
    numbers = set()
    part_headings = []
    part_numbers = set()
    prev = ""  # previous non-blank line; cleared by blanks and fences
    for index, line in enumerate(lines):
        if index in fenced:
            prev = ""
            continue
        s = line.strip()
        if not s:
            prev = ""
            continue
        title = _MD_HEADING_PREFIX.sub("", s)
        part = _PART_HEADER.match(title)
        if part:
            # The captured numeral, not split()[1]: "Part 1:Basics" has no space
            # after the colon.
            numeral = part.group(1)
            number = int(numeral) if numeral.isdigit() else _roman_to_int(numeral.upper())
            if number is not None:
                part_numbers.add(number)
                part_headings.append(s)
            prev = s
            continue
        num = _chapter_number(line, prev)
        if num is not None:
            title = _MD_HEADING_PREFIX.sub("", s)
            if _PART_HEADER.match(title):
                part_numbers.add(num)
                part_headings.append(s)
            else:
                numbers.add(num)
                headings.append(s)
        prev = s
    numeric_count = len(numbers)
    # Fall back to structural (Markdown/AsciiDoc) headings only when no numeric
    # "Chapter N" headings were found, so books with real chapters are unaffected.
    #
    # Which branch answered is reported alongside the count. The two disagree
    # often, and a wrong count is not visible in the output it produces: it
    # becomes the plan in Step 3 and the chapter files of the generated skill.
    # Every parser in this project already announces which method it used
    # ("Trying python-docx... OK"); this decision had the same shape and was
    # the only silent one.
    if numeric_count >= 2:
        chapters_detected = numeric_count
        chapters_method = "numeric"
        chapter_headings_sample = headings[:10]
    else:
        # A single stray number (e.g. a Roman numeral inside an example paper
        # reproduced in the book, or a lone "Part 1") is not enough to suppress
        # the structural (Markdown/AsciiDoc) heading count, so course-style
        # books with "### Unit N" headings still get counted via max().
        structural_headings = _structural_chapter_headings(text)
        structural_count = len(structural_headings)
        # Parts group chapters and must not win the numeric branch ahead of
        # the structural chapters inside them. Retain the old Part-only
        # fallback when the extraction contains no other chapter evidence.
        if not numeric_count and not structural_count:
            numeric_count = len(part_numbers)
            headings = part_headings
        chapters_detected = max(numeric_count, structural_count)
        chapters_method = (
            "structural" if structural_count > numeric_count
            else "numeric" if numeric_count
            else "none"
        )
        chapter_headings_sample = (
            structural_headings[:10]
            if chapters_method == "structural"
            else headings[:10]
        )

    # Look for ToC indicators in the first ~30k chars (multilingual; see _TOC_PATTERN)
    has_toc = bool(_TOC_PATTERN.search(text[:30000]))

    return {
        "chapters_detected": chapters_detected,
        "chapters_method": chapters_method,
        "chapter_headings_sample": chapter_headings_sample,
        "has_toc": has_toc,
    }


def parse_arguments(argv: list[str]) -> tuple[list[str], str, str]:
    """Parse argv into (input_paths, extraction_mode, install_mode)."""
    input_paths = []
    extraction_mode = "text"
    
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--mode":
            if i + 1 < len(args):
                extraction_mode = args[i+1].lower()
                i += 2
            else:
                i += 1
        elif arg == "--install-missing":
            if i + 1 < len(args) and not args[i+1].startswith("--"):
                i += 2
            else:
                i += 1
        elif arg == "--no-install-missing":
            i += 1
        elif arg == "--pdf-page-sidecar":
            i += 1
        elif arg.startswith("-"):
            print(f"WARNING: Unknown flag '{arg}' — ignoring it.", file=sys.stderr)
            i += 1
        else:
            input_paths.append(arg)
            i += 1
            
    install_mode = normalize_install_mode(argv)
    if extraction_mode not in ("technical", "text"):
        extraction_mode = "text"
        
    return input_paths, extraction_mode, install_mode


def resolve_input_files(paths: list[str]) -> list[Path]:
    """Resolve paths including files, directories, and glob patterns to Path objects.

    User-given order is preserved for explicit file arguments.  Expanded
    results (directories, globs) are sorted deterministically so repeated
    runs produce the same output.

    A leading "~" is expanded here rather than relying on the shell: a glob has
    to be quoted to reach us unexpanded ("~/books/*.epub"), and quoting stops
    the shell expanding the tilde too. `glob.glob` and `Path` both treat "~" as
    a literal directory name, so without this the pattern silently matches
    nothing.
    """
    resolved = []
    for raw_path in paths:
        # Normalise "~" once, at the entry point, so both the glob branch and
        # the file/directory branch below see a real path.
        path_str = os.path.expanduser(raw_path)
        # Check if it has glob wildcards
        if not Path(path_str).exists() and any(
            char in path_str for char in ("*", "?", "[")
        ):
            glob_matches = glob.glob(path_str, recursive=True)
            # Sort expanded glob results deterministically
            expanded = []
            for match in glob_matches:
                p = Path(match)
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                    expanded.append(p.resolve())
            expanded.sort(key=lambda x: str(x).lower())
            resolved.extend(expanded)
        else:
            p = Path(path_str)
            if p.is_dir():
                # Sort expanded directory results deterministically
                dir_files = []
                for root, _, files in os.walk(p):
                    for file in files:
                        file_path = Path(root) / file
                        if file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                            dir_files.append(file_path.resolve())
                dir_files.sort(key=lambda x: str(x).lower())
                resolved.extend(dir_files)
            else:
                # Keep even if it doesn't exist so the error check can report it
                resolved.append(p.resolve())

    # Deduplicate while preserving insertion order (user order for explicit files)
    seen = set()
    unique_paths = []
    for path in resolved:
        resolved_path = path.resolve() if path.exists() else path
        if resolved_path not in seen:
            seen.add(resolved_path)
            unique_paths.append(resolved_path)

    return unique_paths


def extract_single_file(input_path: Path, extraction_mode: str, install_mode: str) -> dict:
    """Extract text and metadata from a single file path."""
    input_str = str(input_path)
    
    if not input_path.exists():
        raise ExtractionError(f"File not found: {input_str}")
        
    ext = input_path.suffix.lower()
    document_format = ext.lstrip(".")
    
    # Sniff magic bytes if suffix is not supported.
    #
    # Every failure in this function has to surface as ExtractionError: the
    # batch loop in main() catches only that, and anything else aborts the whole
    # run — including the sources that would have extracted fine. An unreadable
    # or unopenable file is a per-source problem, so translate it here. (The
    # ZipFile branch below already does this for OSError.)
    if ext not in SUPPORTED_EXTENSIONS:
        try:
            with open(input_str, "rb") as f:
                header = f.read(8)
        except OSError as exc:
            raise ExtractionError(
                f"Could not read {input_path.name}: {exc.strerror or exc}"
            ) from exc
        if header[:4] == b"%PDF":
            ext = ".pdf"
            document_format = "pdf"
        elif header[:2] == b"PK":
            try:
                with zipfile.ZipFile(input_str) as zf:
                    names = set(zf.namelist())
                    if "mimetype" in names and zf.read("mimetype").startswith(b"application/epub"):
                        ext = ".epub"
                        document_format = "epub"
                    elif "word/document.xml" in names:
                        ext = ".docx"
                        document_format = "docx"
                    else:
                        raise ExtractionError(
                            f"Unsupported ZIP-based format '{input_path.name}'. Supported: {supported_formats_message()}"
                        )
            except (zipfile.BadZipFile, KeyError, OSError):
                raise ExtractionError(
                    f"Unsupported ZIP-based format '{input_path.name}'. Supported: {supported_formats_message()}"
                )
        else:
            raise ExtractionError(
                f"Unsupported format '{ext or '<none>'}'. Supported: {supported_formats_message()}"
            )
            
    prepare_dependencies(ext, extraction_mode, install_mode)
    
    if ext in CALIBRE_EBOOK_EXTENSIONS and not shutil.which("ebook-convert"):
        raise ExtractionError(
            "MOBI/AZW/AZW3 extraction requires Calibre's ebook-convert command. "
            "Install Calibre and ensure ebook-convert is on PATH, then rerun this command."
        )
        
    text = ""
    method = ""
    fallback_reason = None
    requested_mode = extraction_mode
    pages = 0
    pages_label = "sections"
    images_dropped = None
    
    if ext == ".epub":
        print(f"Extracting EPUB: {input_str}")
        if extraction_mode == "technical":
            fallback_reason = "format_not_supported_in_technical_mode"
            print(
                "WARNING: Technical mode is not supported for EPUB; "
                "using the EPUB text extraction chain. "
                "Layout-aware extraction was not used.",
                file=sys.stderr,
            )
        text = extract_with_ebooklib(input_str)
        if text and text.strip():
            method = "ebooklib"
        else:
            print("ebooklib not available")
            print("Trying stdlib zipfile parser...", end=" ", flush=True)
            text = extract_with_zipfile(input_str)
            if text and text.strip():
                print("OK")
                method = "zipfile"
            else:
                print("FAILED")
                raise ExtractionError(
                    "Could not extract text from EPUB.\n"
                    "Install ebooklib + beautifulsoup4 for best results:\n"
                    "  pip3 install ebooklib beautifulsoup4"
                )
        pages = count_epub_chapters(input_str)
        pages_label = "spine_items"
        images_dropped = report_dropped_images(
            input_path.name, count_epub_images(input_str)
        )
    elif ext == ".pdf":
        print(f"Extracting PDF: {input_str}")
        if looks_image_only(input_str):
            raise ExtractionError(
                f"{input_path.name} looks like a scanned (image-only) PDF: its first pages "
                "contain no extractable text, only images.\n"
                "Run OCR on it first, then retry:\n"
                "  ocrmypdf input.pdf output.pdf"
            )
        if extraction_mode == "technical":
            print("Mode: technical — using Docling (layout-aware)...")
            try:
                text = extract_with_docling(input_str)
            except Exception as exc:
                fallback_reason = "docling_failed"
                print(
                    f"WARNING: Docling failed ({type(exc).__name__}: {exc}); "
                    "using the PDF text fallback chain.",
                    file=sys.stderr,
                )
                text = None
            if text and text.strip():
                method = "docling"
                print("OK")
            else:
                if fallback_reason is None:
                    if text is None:
                        fallback_reason = "docling_unavailable"
                        detail = "Docling is unavailable"
                    else:
                        fallback_reason = "docling_empty"
                        detail = "Docling produced no text"
                    print(
                        f"WARNING: {detail}; using the PDF text fallback chain.",
                        file=sys.stderr,
                    )
                extraction_mode = "text"
                
        if extraction_mode == "text" or not text:
            print("Mode: text — using pdftotext...")
            print("Trying pdftotext...", end=" ", flush=True)
            text = extract_with_pdftotext(input_str)

            if text and text.strip():
                method = "pdftotext"
                print("OK")
            else:
                print("not available")
                print("Trying pypdf...", end=" ", flush=True)
                text = extract_with_pypdf(input_str)
                if text and text.strip():
                    method = "pypdf"
                    print("OK")
                else:
                    print("not available")
                    print("Trying pdfminer.six...", end=" ", flush=True)
                    text = extract_with_pdfminer(input_str)
                    if text and text.strip():
                        method = "pdfminer"
                        print("OK")
                    else:
                        print("FAILED")
                        raise ExtractionError(
                            "Could not extract text from PDF.\n"
                            "Install one of: poppler-utils (pdftotext), pypdf, or pdfminer.six\n"
                            "  apt install poppler-utils (with appropriate privileges)\n"
                            "  pip3 install pypdf\n"
                            "  pip3 install pdfminer.six"
                        )

                        
        pages = count_pages(input_str)
        pages_label = "pages"
        images_dropped = report_dropped_images(
            input_path.name, count_pdf_images(input_str)
        )
    elif ext in TEXT_EXTENSIONS:
        print(f"Extracting text document: {input_str}")
        text = read_text_file(input_str)
        if text is None or not text.strip():
            raise ExtractionError(f"Could not read text document: {input_path.name}")
        method = "plain-text"
        pages = 0
        pages_label = "sections"
    elif ext in HTML_EXTENSIONS:
        print(f"Extracting HTML: {input_str}")
        text = extract_html_file(input_str)
        if text is None or not text.strip():
            raise ExtractionError(f"Could not extract text from HTML: {input_path.name}")
        method = "html-parser"
        pages = 0
        pages_label = "sections"
    elif ext == ".docx":
        print(f"Extracting DOCX: {input_str}")
        text, method = extract_docx(input_str)
        pages = 0
        pages_label = "sections"
    elif ext == ".rtf":
        print(f"Extracting RTF: {input_str}")
        text, method = extract_rtf(input_str)
        pages = 0
        pages_label = "sections"
    elif ext in CALIBRE_EBOOK_EXTENSIONS:
        print(f"Extracting ebook with Calibre: {input_str}")
        text = extract_with_ebook_convert(input_str)
        if text is None or not text.strip():
            raise ExtractionError(
                f"Could not extract text from {ext}. Install Calibre and ensure ebook-convert is on PATH."
            )
        method = "ebook-convert"
        pages = 0
        pages_label = "sections"

    text, removed_invisible = sanitize_extracted_text(text)
    if removed_invisible:
        print(
            f"  [security] removed {removed_invisible} invisible Unicode "
            f"code point(s) from {input_path.name}",
            file=sys.stderr,
        )
    if not text.strip():
        raise ExtractionError(
            f"Extracted text from {input_path.name} contained no visible content "
            "after Unicode sanitization."
        )

    tokens = estimate_tokens(text)
    structure = detect_structure(text)
    print(
        f"  chapters: {structure['chapters_detected']} "
        f"({structure['chapters_method']})"
    )
    try:
        file_size_mb = os.path.getsize(input_str) / (1024 * 1024)
    except OSError as exc:
        raise ExtractionError(
            f"Could not read file size for {input_path.name}: {exc}"
        ) from exc

    return {
        "source_file": str(input_path.resolve()),
        "filename": input_path.name,
        "format": document_format,
        "extraction_method": method,
        "extraction_mode": requested_mode,
        "fallback_reason": fallback_reason,
        "file_size_mb": round(file_size_mb, 2),
        pages_label: pages,
        "pages_label": pages_label,
        "pages": pages,
        "chars": len(text),
        "words": len(text.split()),
        "estimated_tokens": tokens,
        "images_dropped": images_dropped,
        "text": text,
        **structure,
    }


def prepare_output_dir(path: Path) -> None:
    """Create the work directory, guarding against two shared-tmp risks:
    a pre-planted symlink at a predictable path, and reusing a directory
    another user already owns (either could expose or tamper with the
    extracted document text, which may be sensitive).
    """
    if path.is_symlink():
        raise ExtractionError(
            f"Refusing to use {path}: it is a symbolic link, not a real "
            "directory. Remove it or set BOOK_SKILL_WORKDIR to a private path."
        )
    if path.exists():
        if not path.is_dir():
            raise ExtractionError(f"Refusing to use {path}: it exists and is not a directory.")
        if hasattr(os, "getuid"):
            owner_uid = path.stat().st_uid
            if owner_uid != os.getuid():
                raise ExtractionError(
                    f"Refusing to use {path}: it is owned by a different user "
                    f"(uid {owner_uid}). Set BOOK_SKILL_WORKDIR to a private directory."
                )
            os.chmod(path, 0o700)
    else:
        path.mkdir(parents=True, mode=0o700)


_WORKDIR_LOCK_NAME = ".extract.lock"


def _windows_pid_is_alive(
    pid: int, *, kernel32=None, get_last_error=None
) -> bool | None:
    """Query a Windows process without signaling or terminating it."""
    import ctypes
    from ctypes import wintypes

    process_query_limited_information = 0x1000
    error_access_denied = 5
    error_invalid_parameter = 87
    still_active = 259

    if kernel32 is None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if get_last_error is None:
        get_last_error = ctypes.get_last_error
    open_process = kernel32.OpenProcess
    open_process.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    open_process.restype = wintypes.HANDLE
    get_exit_code = kernel32.GetExitCodeProcess
    get_exit_code.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    get_exit_code.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL

    handle = open_process(process_query_limited_information, False, pid)
    if not handle:
        error = get_last_error()
        if error == error_access_denied:
            return True
        if error == error_invalid_parameter:
            return False
        return None

    try:
        exit_code = wintypes.DWORD()
        if not get_exit_code(handle, ctypes.byref(exit_code)):
            return None
        return exit_code.value == still_active
    finally:
        close_handle(handle)


def _pid_is_alive(pid: int) -> bool | None:
    """Return process liveness, or None when the platform cannot decide."""
    if os.name == "nt":
        return _windows_pid_is_alive(pid)
    try:
        os.kill(pid, 0)          # POSIX signal 0 is a non-destructive liveness probe
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, AttributeError):
        return None
    return True


def _lock_holder_pid(lock: Path):
    """PID currently holding the workdir, or None if free, stale, or unreadable."""
    try:
        pid = int(lock.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None
    if pid == os.getpid():
        return None
    alive = _pid_is_alive(pid)
    return None if alive is False else pid


_LOCK_SETTLE_SECONDS = 2.0
_RECLAIM_GUARD_TIMEOUT_SECONDS = 10.0


@contextlib.contextmanager
def _reclaim_guard(lock: Path):
    """Serialize lock creation and stale-lock deletion across processes.

    Uses an OS file lock on a sibling file that is never deleted. The OS drops
    the lock when its holder exits, so a crashed run cannot leave the guard
    stuck the way it can leave a stale workdir lock.
    """
    guard = lock.with_name(lock.name + ".guard")
    fd = os.open(guard, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if os.name == "nt":
            import msvcrt

            deadline = time.monotonic() + _RECLAIM_GUARD_TIMEOUT_SECONDS
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ExtractionError(
                            f"Could not take the workdir lock guard {guard}: another "
                            "run holds it. Set BOOK_SKILL_WORKDIR to a private path."
                        ) from None
                    time.sleep(0.01)
            try:
                yield
            finally:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def _lock_is_unwritten(lock: Path) -> bool:
    """True for a lock file that exists but holds no PID yet (claim in progress)."""
    try:
        return not lock.read_text(encoding="utf-8").strip()
    except OSError:
        return False


def claim_workdir(workdir: Path = None) -> Path:
    """Take exclusive ownership of the extraction workdir.

    Every run defaults to the same directory, so two concurrent extractions
    overwrite each other's ``full_text.txt`` in silence: the second writer wins,
    and the first run then reports its own ``metadata.json`` against text it did
    not produce. That is worse than failing, because nothing in the output says
    the text is wrong. Refuse to start instead, and name the way out.

    Stale locks (holder process gone) are reclaimed automatically, so a crashed
    run does not wedge the next one.

    Adopted from upstream PR #126 (virgiliojr94/book-to-skill). This fork already
    made the default workdir per-user on Windows, which removes the multi-user
    collision but not this one: the same user running two extractions still
    shares one directory.
    """
    workdir = OUTPUT_DIR if workdir is None else workdir
    prepare_output_dir(workdir)
    lock = workdir / _WORKDIR_LOCK_NAME

    # Check-then-write alone lets two runs started together both see "free" and
    # the second write win in silence. Creating the lock exclusively makes the
    # claim itself the arbiter.
    #
    # Reclaiming a stale lock is a read followed by a delete, and the verdict can
    # be out of date by the time of the delete: another run may have reclaimed the
    # same stale lock and written its own PID in between. Deleting that lock lets
    # both runs own the workdir (reproduced on Windows: the winner has already
    # closed its handle, so nothing blocks the delete). So every create and every
    # delete happens under the reclaim guard, an OS lock that dies with its
    # process, and a delete re-reads the lock under it first. A lock created under
    # the guard is written before the guard is released, so readers under the
    # guard never see a half-made claim. An empty lock can still come from a run
    # that crashed mid-write or from an older version; while it is fresh it is a
    # claim in progress, not a stale one: wait for it instead of deleting it.
    deadline = time.monotonic() + _LOCK_SETTLE_SECONDS
    final_pass = False
    while True:
        holder = _lock_holder_pid(lock)
        if holder is not None:
            raise ExtractionError(
                f"Extraction workdir {workdir} is already in use by PID {holder}. "
                "Concurrent runs would overwrite each other's full_text.txt. "
                "Give this run its own directory: set BOOK_SKILL_WORKDIR to a "
                "private path, or wait for the other run to finish."
            )
        with _reclaim_guard(lock):
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                fd = None
            else:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(str(os.getpid()))
                return workdir
        if time.monotonic() < deadline and _lock_is_unwritten(lock):
            time.sleep(0.05)
            continue
        # Stale or our own lock: clear it and retry. A live holder is left in
        # place and reported by the next pass.
        if _lock_holder_pid(lock) is None:
            with _reclaim_guard(lock):
                still_stale = _lock_holder_pid(lock) is None and not (
                    time.monotonic() < deadline and _lock_is_unwritten(lock)
                )
                if still_stale:
                    try:
                        lock.unlink(missing_ok=True)
                    except PermissionError:
                        # Still open in another process (Windows): not stale.
                        pass
        if time.monotonic() >= deadline:
            if final_pass:
                raise ExtractionError(
                    f"Could not claim extraction workdir {workdir}: another run "
                    "keeps taking its lock. Set BOOK_SKILL_WORKDIR to a private path."
                )
            final_pass = True
        else:
            time.sleep(0.05)


def release_workdir(workdir: Path = None) -> None:
    """Drop our claim. Safe to call when the lock is absent or not ours."""
    workdir = OUTPUT_DIR if workdir is None else workdir
    lock = workdir / _WORKDIR_LOCK_NAME
    try:
        if int(lock.read_text(encoding="utf-8").strip()) == os.getpid():
            lock.unlink()
    except (OSError, ValueError):
        pass


def _sha256_file(path: str) -> str:
    """Streaming sha256 -- constant memory for multi-GB sources."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_pdf_page_sidecar(sources: list[dict], output_dir: Path) -> Path | None:
    """Write opt-in physical-page evidence without changing legacy outputs.

    pypdf's page text is a separate text-layer view, not a character-offset map
    into ``full_text.txt``. When the main extractor differs, mark that explicitly.
    A source whose hash changes between extraction and this pass gets no page
    evidence, so citations cannot silently refer to a different PDF revision.
    (Upstream #307, with the #331 per-page page-count mismatch.)
    """
    entries = []
    for source in sources:
        if source["format"] != "pdf":
            continue
        entry = {
            "source_file": source["source_file"],
            "source_sha256": source["sha256"],
            "full_text_extraction_method": source["extraction_method"],
            "page_text_extraction_method": "pypdf",
            "status": "unavailable",
            "pages": [],
        }
        try:
            if _sha256_file(source["source_file"]) != source["sha256"]:
                entry["reason"] = "source_changed_since_extraction"
            else:
                records = extract_pypdf_page_records(source["source_file"])
                if _sha256_file(source["source_file"]) != source["sha256"]:
                    entry["reason"] = "source_changed_during_page_extraction"
                elif records is None:
                    entry["reason"] = "pypdf_unavailable_or_failed"
                else:
                    entry["status"] = "ok"
                    page_count_mismatch = bool(
                        source["pages"] and len(records) != source["pages"]
                    )
                    if page_count_mismatch:
                        entry["low_confidence_reasons"] = ["page_count_mismatch"]
                    for record in records:
                        record["source_sha256"] = source["sha256"]
                        if page_count_mismatch:
                            record["low_confidence_reasons"].append("page_count_mismatch")
                        if source["extraction_method"] != "pypdf":
                            record["low_confidence_reasons"].append(
                                "different_extractor_from_full_text"
                            )
                        record["requires_manual_review"] = bool(
                            record["low_confidence_reasons"]
                        )
                    entry["pages"] = records
        except OSError as exc:
            entry["reason"] = f"source_unreadable: {type(exc).__name__}"
        entries.append(entry)

    payload = {"schema_version": 1, "sources": entries}
    destination = output_dir / "pdf_pages.json"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=output_dir,
            prefix=".pdf_pages-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.replace(temporary, destination)
    except OSError as exc:
        print(f"  [warn] could not write PDF page sidecar: {exc}", file=sys.stderr)
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        return None
    return destination


def print_intro() -> None:
    """Two lines of attribution at the start of every run.

    Printed here rather than only in SKILL.md so it shows however the agent
    invokes extraction. States who maintains the project and does not request
    support — that request belongs at the end, after the work is delivered.
    """
    sys.stderr.write(
        "book-to-skill · turns a document into a structured agent skill\n"
        "free and MIT-licensed · maintained in personal time · "
        "github.com/virgiliojr94/book-to-skill\n\n"
    )


def print_support_note() -> None:
    """One closing line about funding, printed only after a successful run.

    Deliberately at the end and deliberately conditional: the reader has just
    received something that worked, and the sentence says what the money is
    for rather than asking for it. Never printed when extraction failed —
    nobody should be asked to fund what just wasted their time.

    Written to stdout, with the rest of the closing report: stderr is
    unbuffered and stdout is not when the run is piped (which is how an agent
    captures it), so mixing the two puts the closing line at the top.
    """
    print(
        "\n   book-to-skill is free, and maintained in personal time."
        "\n   If it saves you work, you can fund its upkeep: "
        "github.com/sponsors/virgiliojr94"
    )


def print_usage() -> None:
    """Print standalone CLI usage."""
    print(
        "Usage: book-to-skill <path-to-document-folder-or-glob>... "
        "[--mode technical|text] [--install-missing ask|yes|no] "
        "[--pdf-page-sidecar]",
        file=sys.stderr,
    )
    print(
        "       book-to-skill --check    # report which extractors are installed",
        file=sys.stderr,
    )
    print(f"Supported formats: {supported_formats_message()}", file=sys.stderr)


def main():
    print_intro()

    if any(arg in {"-h", "--help"} for arg in sys.argv[1:]):
        print_usage()
        sys.exit(0)

    if "--check" in sys.argv[1:]:
        sys.exit(run_dependency_check())

    if len(sys.argv) < 2:
        print_usage()
        sys.exit(1)
        
    raw_input_paths, extraction_mode, install_mode = parse_arguments(sys.argv)
    
    if not raw_input_paths:
        print("ERROR: No input document, folder, or glob pattern specified.", file=sys.stderr)
        sys.exit(1)
        
    input_files = resolve_input_files(raw_input_paths)
    
    if not input_files:
        print(f"ERROR: No supported files found matching: {', '.join(raw_input_paths)}", file=sys.stderr)
        sys.exit(1)
        
    try:
        claim_workdir(OUTPUT_DIR)
    except ExtractionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    extracted_sources = []
    combined_texts = []
    errors = []
    page_sidecar_requested = "--pdf-page-sidecar" in sys.argv[1:]
    
    for file_path in input_files:
        # Fork: the source hash exists only for the opt-in sidecar (upstream
        # takes it from the #224 re-run guard, which this fork has not
        # adopted). It is taken before extraction, so a file that changes
        # while it is being extracted gets no page evidence either.
        source_sha256 = None
        if page_sidecar_requested and file_path.suffix.lower() == ".pdf":
            try:
                source_sha256 = _sha256_file(str(file_path))
            except OSError:
                source_sha256 = None
        try:
            res = extract_single_file(file_path, extraction_mode, install_mode)
        except ExtractionError as exc:
            print(f"WARNING: Skipping {file_path.name}: {exc}", file=sys.stderr)
            errors.append((file_path, str(exc)))
            continue
        res["sha256"] = source_sha256
        extracted_sources.append(res)
        
        # Format the text with a clear boundary
        separator = f"\n\n{'=' * 80}\nSOURCE: {res['filename']} (Path: {res['source_file']})\n{'=' * 80}\n\n"
        combined_texts.append(separator + res["text"])
    
    if not extracted_sources:
        print(f"\nERROR: All {len(errors)} source(s) failed extraction:", file=sys.stderr)
        for path, err in errors:
            print(f"  - {path.name}: {err}", file=sys.stderr)
        sys.exit(1)

    # A caller can explicitly reuse a workdir. Remove old page evidence before
    # replacing the corpus so a later run cannot expose pages from another PDF.
    # If removal fails, leave the previous corpus and metadata untouched.
    # (Upstream #327.)
    try:
        (OUTPUT_DIR / "pdf_pages.json").unlink(missing_ok=True)
    except OSError as exc:
        print(f"ERROR: Could not remove previous PDF page sidecar: {exc}", file=sys.stderr)
        sys.exit(1)
        
    # Combine texts
    consolidated_text = "".join(combined_texts).strip()
    
    # Write combined text
    with OUTPUT_TEXT.open("w", encoding="utf-8", newline="\n") as corpus:
        corpus.write(consolidated_text)
    
    # Consolidate metadata
    total_file_size_mb = sum(src["file_size_mb"] for src in extracted_sources)
    total_pages = sum(src["pages"] for src in extracted_sources)
    total_chars = len(consolidated_text)
    total_words = len(consolidated_text.split())
    total_tokens = estimate_tokens(consolidated_text)
    total_images_dropped = sum(
        src["images_dropped"] or 0 for src in extracted_sources
    )
    
    # Detect structure from source content only. The generated SOURCE banners in
    # full_text.txt use rows of "=", which can otherwise become phantom setext
    # headings and make the result depend on the source-path length.
    structure_text = "\n\n".join(src["text"] for src in extracted_sources)
    consolidated_structure = detect_structure(structure_text)
    structural_sources = [
        src for src in extracted_sources
        if src["chapters_method"] == "structural" and src["chapters_detected"] >= 2
    ]
    if (
        len(extracted_sources) > 1
        and structural_sources
        and all(src["chapters_method"] != "numeric" for src in extracted_sources)
    ):
        # Each source has already selected its own chapter depth. Re-scanning
        # the joined corpus selects the H1 source titles instead when there are
        # multiple books with H2 chapters (issue #272). A lone heading in a
        # source may only be its title, so it is not added to the chapter count.
        consolidated_structure["chapters_detected"] = sum(
            src["chapters_detected"] for src in structural_sources
        )
        consolidated_structure["chapter_headings_sample"] = [
            heading
            for src in structural_sources
            for heading in src["chapter_headings_sample"]
        ][:10]
        consolidated_structure["chapters_method"] = "structural"
    # has_toc is a per-source property, so it has to be combined per source
    # rather than re-derived from the corpus. detect_structure only scans the
    # first ~30k chars, because a table of contents sits in a book's front
    # matter -- but on a consolidated corpus that window covers only the FIRST
    # source, so a ToC in any later book was invisible and the answer flipped on
    # input order alone. Each per-source result already scanned its own front
    # matter, so OR them.
    consolidated_structure["has_toc"] = any(
        src["has_toc"] for src in extracted_sources
    )
    
    metadata = {
        "source_file": "Consolidated from multiple sources" if len(extracted_sources) > 1 else extracted_sources[0]["source_file"],
        "filename": "multi-source" if len(extracted_sources) > 1 else extracted_sources[0]["filename"],
        "format": "mixed" if len(extracted_sources) > 1 else extracted_sources[0]["format"],
        "extraction_method": "multi-method" if len(extracted_sources) > 1 else extracted_sources[0]["extraction_method"],
        "extraction_mode": extraction_mode,
        "file_size_mb": round(total_file_size_mb, 2),
        "pages": total_pages,
        "chars": total_chars,
        "words": total_words,
        "estimated_tokens": total_tokens,
        "estimated_tokens_human": f"~{total_tokens // 1000}K",
        "images_dropped": total_images_dropped,
        # The cleanup step deletes the directory this run actually used. Deriving
        # it again from the environment can name a *different* directory -- a
        # concurrent run's, or the old one if BOOK_SKILL_WORKDIR changed since --
        # and rmtree does not ask twice. Record it here so cleanup reads it back.
        "workdir": str(OUTPUT_DIR),
        "output_text": str(OUTPUT_TEXT),
        "total_sources": len(extracted_sources),
        "sources": [
            {
                "source_file": src["source_file"],
                "filename": src["filename"],
                "format": src["format"],
                "extraction_method": src["extraction_method"],
                "extraction_mode": src["extraction_mode"],
                "fallback_reason": src["fallback_reason"],
                "file_size_mb": src["file_size_mb"],
                "pages": src["pages"],
                "pages_label": src["pages_label"],
                "chars": src["chars"],
                "words": src["words"],
                "estimated_tokens": src["estimated_tokens"],
                "images_dropped": src["images_dropped"],
                "chapters_detected": src["chapters_detected"],
                "chapters_method": src["chapters_method"],
                "chapter_headings_sample": src["chapter_headings_sample"],
                "has_toc": src["has_toc"]
            }
            for src in extracted_sources
        ],
        **consolidated_structure,
    }
    
    # encoding="utf-8" is required, not cosmetic: the payload is dumped with
    # ensure_ascii=False, so any non-ASCII chapter heading, filename or path
    # reaches the encoder verbatim. Without it, write_text() falls back to the
    # locale encoding and raises UnicodeEncodeError on a Windows cp1252 host or
    # under LC_ALL=C — after every source has already been extracted.
    OUTPUT_META.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    page_sidecar = None
    if page_sidecar_requested:
        page_sidecar = write_pdf_page_sidecar(extracted_sources, OUTPUT_DIR)
    
    page_line = f"   Total Pages: {total_pages}"
    print("\nExtraction complete:")
    print(f"   Sources : {len(extracted_sources)} processed")
    print(f"   Size    : {total_file_size_mb:.2f} MB")
    print(page_line)
    print(f"   Words   : {total_words:,}")
    print(f"   Tokens  : ~{total_tokens // 1000}K")
    print(
        f"   Chapters: {consolidated_structure['chapters_detected']} detected overall "
        f"({consolidated_structure['chapters_method']})"
    )
    if consolidated_structure["chapters_method"] == "structural" and (
        consolidated_structure["chapters_detected"] <= 1 and total_words > 5000
    ):
        # Numeric "Chapter N" headings found nothing and the structural fallback
        # came back with one section for a document of real length. That pairing
        # is a detection failure far more often than it is a one-chapter book,
        # and it is invisible in the output it produces.
        print(
            "   WARN    : only one section found in a document this long — chapter "
            "detection likely failed; check the headings before generating."
        )
    print(f"   ToC     : {'yes' if consolidated_structure['has_toc'] else 'not detected'}")
    if not consolidated_structure["has_toc"]:
        print(
            "   WARN    : No table of contents detected — chapter mapping in Step 3 "
            "will rely on heading scan only, which may miss or duplicate sections."
        )
    print(f"\n   Text -> {OUTPUT_TEXT}")
    print(f"   Meta -> {OUTPUT_META}")
    if page_sidecar is not None:
        print(f"   PDF pages -> {page_sidecar}")
    if errors:
        print(f"\n   WARNING: {len(errors)} source(s) skipped due to errors:")
        for path, err in errors:
            print(f"     - {path.name}: {err}")
    else:
        print_support_note()

    # The lock only has to outlive the writes above. Releasing here rather than
    # in a finally block is deliberate: a crashed run leaves a stale lock, and
    # `claim_workdir` reclaims those by probing the holder PID.
    release_workdir(OUTPUT_DIR)
